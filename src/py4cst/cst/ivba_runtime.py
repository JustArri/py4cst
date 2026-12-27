from . import VBATypeName
from typing import List, Union, Optional, Protocol

# Separates values read by one query; must not occur in the texts themselves
VALUE_SEPARATOR = '|;|'

def to_vba_literal(arg: Union[str, int, float, bool]) -> str:
    if isinstance(arg, str):
        escaped = arg.replace('"', '""')
        return f'"{escaped}"'
    return str(arg)

def to_vba_text(value) -> str:
    """Converts a value returned by CST to the text VBA would make of it."""
    if value is None:
        return ''
    if isinstance(value, float) and value.is_integer() and abs(value) < 1e15:
        return str(int(value))
    return str(value)

def construct_function(function_name: str, *args: Union[str, int, float, bool]) -> str:
    args_str = ", ".join(to_vba_literal(arg) for arg in args)
    return f'{function_name}({args_str})'

def construct_method(
        object_name: str, function_name: str, *args: Union[str, int, float, bool]) -> str:
    args_str = ", ".join(to_vba_literal(arg) for arg in args)
    return f'{object_name}.{function_name}({args_str})'

def generate_variables_lines(
        return_type: Optional[VBATypeName], *args: Union[str, int, float, bool, VBATypeName]):
    variables = ''
    if return_type is not None:
        variables += f'Dim r As {return_type.value}\n'
    arg_cntr = 0
    for arg in args:
        if isinstance(arg, VBATypeName):
            variables += f'Dim var{arg_cntr} As {arg.value}\n'
        arg_cntr += 1
    return variables

def generate_statement_line(
        object_name: Optional[str], function_name: str, return_type: Optional[VBATypeName],
        *args: Union[str, int, float, bool, VBATypeName]):
    statement = ''
    if return_type is not None:
        statement += 'r = '
    if object_name is not None:
        statement += f'{object_name}.'
    statement += f'{function_name}('
    arg_cntr = 0
    for arg in args:
        if arg_cntr != 0:
            statement += ','
        if isinstance(arg, VBATypeName):
            statement += f'var{arg_cntr}'
        else:
            statement += to_vba_literal(arg)
        arg_cntr += 1
    statement += ')'
    return statement

def generate_result_expression(
        return_type: Optional[VBATypeName], *args: Union[str, int, float, bool, VBATypeName]):
    names = [] if return_type is None else ['r']
    names.extend(f'var{i}' for i, arg in enumerate(args) if isinstance(arg, VBATypeName))
    return f' & "{VALUE_SEPARATOR}" & '.join(names) or '""'

class DirectCallNotSupported(Exception):
    pass

class IVBARuntime(Protocol):
    def run_vba(self, vba_code: str) -> bool: ...

    def invoke_function(self, function_name: str, *args: Union[str, int, float, bool]):
        self.run_vba(construct_function(function_name, *args))

    def invoke_method(
            self, object_name: str, function_name: str, *args: Union[str, int, float, bool]):
        self.run_vba(construct_method(object_name, function_name, *args))

    # Runs the statements and returns the value of the expression as a text
    def read_vba(self, expression: str, statements: str = '') -> str: ...

    # Raises DirectCallNotSupported if CST can only run the command as VBA code. Nothing was
    # executed in that case, so the command can be repeated in VBA.
    def call_directly(self, object_name: Optional[str], function_name: str, *args): ...

    def read_value(
            self, object_name: Optional[str], function_name: str,
            *args: Union[str, int, float, bool]) -> str:
        try:
            return to_vba_text(self.call_directly(object_name, function_name, *args))
        except DirectCallNotSupported:
            pass
        if object_name is None:
            return self.read_vba(construct_function(function_name, *args))
        return self.read_vba(construct_method(object_name, function_name, *args))

    # For commands returning an array, which can't be converted to a text directly
    def read_list(
            self, object_name: str, function_name: str,
            *args: Union[str, int, float, bool]) -> List[str]:
        try:
            values = self.call_directly(object_name, function_name, *args)
            return [] if values is None else [to_vba_text(value) for value in values]
        except DirectCallNotSupported:
            pass
        text = self.read_vba(
            's',
            'Dim r As Variant\nDim v As Variant\nDim s As String\n'
            f'r = {construct_method(object_name, function_name, *args)}\n'
            'For Each v In r\n'
            'If s <> "" Then s = s & ";"\n'
            's = s & v\n'
            'Next v')
        return text.split(';') if text else []

    # VBATypeName objects in args stand for output arguments
    def read_values(
            self, object_name: Optional[str], function_name: str,
            return_type: Optional[VBATypeName],
            *args: Union[str, int, float, bool, VBATypeName]) -> List[str]:
        try:
            from cst.interface import Dim # type: ignore
            outputs = [(Dim(), arg) for arg in args if isinstance(arg, VBATypeName)]
            dims = iter(outputs)
            result = self.call_directly(
                object_name, function_name,
                *(next(dims)[0] if isinstance(arg, VBATypeName) else arg for arg in args))
            values = [] if return_type is None else [(result, return_type)]
            values.extend((dim.value, type_name) for dim, type_name in outputs)
            # CST leaves outputs unset on failure, VBA variables start with 0
            return [
                '0' if value is None and type_name not in (VBATypeName.String, VBATypeName.Variant)
                else to_vba_text(value) for value, type_name in values]
        except (DirectCallNotSupported, ImportError):
            pass
        text = self.read_vba(
            generate_result_expression(return_type, *args),
            generate_variables_lines(return_type, *args)
            + generate_statement_line(object_name, function_name, return_type, *args))
        return text.split(VALUE_SEPARATOR)
