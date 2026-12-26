from . import VBATypeName
from typing import Union, Optional, Protocol

# Separates values reported by one query; must not occur in the reported texts themselves
VALUE_SEPARATOR = '|;|'

def to_vba_literal(arg: Union[str, int, float, bool]) -> str:
    if isinstance(arg, str):
        escaped = arg.replace('"', '""')
        return f'"{escaped}"'
    return str(arg)

def construct_function(function_name: str, *args: Union[str, int, float, bool]) -> str:
    args_str = ", ".join(to_vba_literal(arg) for arg in args)
    return f'{function_name}({args_str})'

def construct_method(
        object_name: str, function_name: str, *args: Union[str, int, float, bool]) -> str:
    args_str = ", ".join(to_vba_literal(arg) for arg in args)
    return f'{object_name}.{function_name}({args_str})'

def get_num_vars(*args: Union[str, int, float, bool, VBATypeName]):
    num_vars = 0
    for arg in args:
        if isinstance(arg, VBATypeName):
            num_vars += 1
    return num_vars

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

def generate_report_line(
        return_type: Optional[VBATypeName], *args: Union[str, int, float, bool, VBATypeName]):
    if get_num_vars(*args) == 0 and return_type is None:
        return ''
    report = 'ReportInformation('
    if return_type is not None:
        report += 'r'
        if get_num_vars(*args) > 0:
            report += f' & "{VALUE_SEPARATOR}" & '
    var_cntr = 0
    arg_cntr = 0
    for arg in args:
        if isinstance(arg, VBATypeName):
            if var_cntr != 0:
                report += f' & "{VALUE_SEPARATOR}" & '
            report += f'var{arg_cntr}'
            var_cntr += 1
        arg_cntr += 1
    report += ' & "")'
    return report

class IVBARuntime(Protocol):
    def run_vba(self, vba_code: str) -> bool: ...

    def invoke_function(self, function_name: str, *args: Union[str, int, float, bool]):
        self.run_vba(construct_function(function_name, *args))

    def invoke_method(
            self, object_name: str, function_name: str, *args: Union[str, int, float, bool]):
        self.run_vba(construct_method(object_name, function_name, *args))

    def report_vba(self, vba_code: str) -> bool: ...

    def report_function(self, function_name: str, *args: Union[str, int, float, bool]):
        self.report_vba(construct_function(function_name, *args))

    def report_method(
            self, object_name: str, function_name: str, *args: Union[str, int, float, bool]):
        self.report_vba(construct_method(object_name, function_name, *args))

    # For methods returning an array, which can't be converted to a string directly
    def report_method_list(
            self, object_name: str, function_name: str, *args: Union[str, int, float, bool]):
        self.run_vba(
            'Dim r As Variant\nDim v As Variant\nDim s As String\n'
            f'r = {construct_method(object_name, function_name, *args)}\n'
            'For Each v In r\n'
            'If s <> "" Then s = s & ";"\n'
            's = s & v\n'
            'Next v\n'
            'ReportInformation(s)')

    def report_function_t(
            self, function_name: str, return_type: Optional[VBATypeName],
            *args: Union[str, int, float, bool, VBATypeName]):
        variables = generate_variables_lines(return_type, *args)
        statement = generate_statement_line(None, function_name, return_type, *args)
        report = generate_report_line(return_type, *args)
        self.run_vba(f'{variables}{statement}\n{report}')

    def report_method_t(
            self, object_name: str, function_name: str, return_type: Optional[VBATypeName],
            *args: Union[str, int, float, bool, VBATypeName]):
        variables = generate_variables_lines(return_type, *args)
        statement = generate_statement_line(object_name, function_name, return_type, *args)
        report = generate_report_line(return_type, *args)
        self.run_vba(f'{variables}{statement}\n{report}')
