from . import IHistoryListProvider, IVBARuntime
from .ivba_runtime import DirectCallNotSupported, to_vba_literal
from typing import Optional
import os
import tempfile

# CST can keep the state of an object separately for direct calls and VBA code: after
# FloquetPort.Port("Zmax") or Curve.StartCurveNameIteration in VBA, direct calls know nothing
# about it. Only objects checked not to depend on such a state may be called directly.
DIRECT_OBJECTS = frozenset((
    'Boundary', 'Component', 'DiscreteFacePort', 'DiscretePort', 'FarfieldPlot', 'Material',
    'Mesh', 'Monitor', 'Pick', 'Port', 'Solid', 'Units', 'WCS', 'Wire'))
# Functions stepping through a list, where VBA code may have taken the previous step
VBA_FUNCTIONS = frozenset((
    'GetSelectedTreeItem', 'GetNextSelectedTreeItem', 'GetFirstTableResult', 'GetNextTableResult'))

class Modeler(IHistoryListProvider, IVBARuntime):
    def __init__(self, native_obj) -> None:
        self.native_obj = native_obj

    def abort_solver(self) -> None:
        self.native_obj.abort_solver()

    def run_vba(self, vba_code: str) -> bool:
        return self.native_obj._execute_vba_code(f'sub main\n{vba_code}\nend sub')

    def read_vba(self, expression: str, statements: str = '') -> str:
        # The message log would be the only other way, but CST returns only the whole log at once
        file, path = tempfile.mkstemp(prefix='py4cst_', suffix='.txt')
        os.close(file)
        try:
            self.run_vba(
                f'{statements}\n'
                'Dim py4cst_text As String\nDim py4cst_file As Integer\n'
                f'py4cst_text = {expression} & ""\n'
                'py4cst_file = FreeFile\n'
                f'Open {to_vba_literal(path)} For Output As #py4cst_file\n'
                'Print #py4cst_file, py4cst_text;\n'
                'Close #py4cst_file')
            with open(path, 'rb') as result:
                return result.read().decode('mbcs' if os.name == 'nt' else 'utf-8', 'replace')
        finally:
            os.remove(path)

    def call_directly(self, object_name: Optional[str], function_name: str, *args):
        if function_name in VBA_FUNCTIONS if object_name is None else object_name not in DIRECT_OBJECTS:
            raise DirectCallNotSupported(function_name)
        # Newer CST versions offer all VBA objects in Python, CST 2024 mostly just the functions
        try:
            owner = self.native_obj if object_name is None else getattr(self.native_obj, object_name)
            command = getattr(owner, function_name)
        except AttributeError as error:
            raise DirectCallNotSupported(function_name) from error
        try:
            return command(*args)
        except RuntimeError as error:
            # CST refuses to run some commands outside of the history, unless they are VBA code
            if 'allow_history_commands' in str(error):
                raise DirectCallNotSupported(function_name) from error
            raise

    def add_to_history(self, header: str, vba_code: str) -> None:
        self.native_obj.add_to_history(header, vba_code)

    def full_history_rebuild(self) -> None:
        self.native_obj.full_history_rebuild()

    def get_active_solver_name(self) -> str:
        return self.native_obj.get_active_solver_name()

    def get_solver_run_info(self) -> dict:
        return self.native_obj.get_solver_run_info()

    def get_tree_items(self) -> list:
        return self.native_obj.get_tree_items()

    def is_solver_running(self) -> bool:
        return self.native_obj.is_solver_running()

    def pause_solver(self) -> None:
        self.native_obj.pause_solver()

    def resume_solver(self) -> None:
        self.native_obj.resume_solver()

    # blocking
    def run_solver(self) -> None:
        self.native_obj.run_solver()

    # non-blocking, use in combination with is_solver_running()
    def start_solver(self) -> None:
        self.native_obj.start_solver()
