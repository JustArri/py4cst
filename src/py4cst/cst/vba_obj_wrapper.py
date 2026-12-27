from . import IVBAProvider, VBATypeName
from .history_list_generator import RESULT_NAME
from typing import Optional, Union

class VBAObjWrapper:
    def __init__(self, vbap: IVBAProvider, native_obj_name: str) -> None:
        self.history_list = vbap.get_history_list_generator()
        self.vbap = vbap
        self.native_obj_name = native_obj_name
        self.save_history = True

    def set_save_history(self, flag: bool = True):
        self.save_history = flag

    def record_method(self, name: str, *args: Union[str, int, float, bool]) -> None:
        if self.save_history:
            self.history_list.invoke_method(self.native_obj_name, name, *args)
        else:
            self.vbap.invoke_method(self.native_obj_name, name, *args)

    def record_method_int(self, name: str, *args: Union[str, int, float, bool]) -> int:
        """Changes the model like record_method and returns the result of the command."""
        if not self.save_history:
            return self.query_method_int(name, *args)
        self.history_list.invoke_method_with_result(self.native_obj_name, name, *args)
        return int(self.vbap.query_function('RestoreGlobalDataValue', RESULT_NAME))

    def cache_method(self, name: str, *args: Union[str, int, float, bool]) -> None:
        if self.save_history:
            self.history_list.cache_method(self.native_obj_name, name, *args)
        else:
            self.vbap.invoke_method(self.native_obj_name, name, *args)

    def flush_cache(self, item_name: Optional[str]) -> None:
        if self.save_history:
            self.history_list.flush_cache(item_name)

    def invoke_method(self, name: str, *args: Union[str, int, float, bool]) -> None:
        self.vbap.invoke_method(self.native_obj_name, name, *args)

    def query_method_str(self, name: str, *args: Union[str, int, float, bool]) -> str:
        return self.vbap.query_method(self.native_obj_name, name, *args)

    def query_method_int(self, name: str, *args: Union[str, int, float, bool]) -> int:
        return int(self.query_method_str(name, *args))

    def query_method_float(self, name: str, *args: Union[str, int, float, bool]) -> float:
        return float(self.query_method_str(name, *args))

    def query_method_bool(self, name: str, *args: Union[str, int, float, bool]) -> bool:
        # Some commands answer 0 or 1
        return self.query_method_str(name, *args) not in ('False', '0')

    def query_method_float_list(
            self, name: str, *args: Union[str, int, float, bool]) -> list[float]:
        return [float(x) for x in self.vbap.query_method_list(self.native_obj_name, name, *args)]

    def query_method_t(
            self, name: str, return_type: Optional[VBATypeName],
            *args: Union[str, int, float, bool, VBATypeName]) -> tuple:
        return self.vbap.query_method_t(self.native_obj_name, name, return_type, *args)
