from . import IHistoryListProvider
from .ivba_runtime import to_vba_literal
from typing import Optional, Union, Protocol
import os
import uuid

class HistoryItem:
    def __init__(
            self, object_name: Optional[str], method_name: str,
            *method_args: Union[str, int, float, bool]) -> None:
        self.object_name = object_name
        self.method_name = method_name
        self.method_args = list(method_args)

    def to_vba_code(self) -> str:
        obj_name = '' if self.object_name is None else f'{self.object_name}.'
        args_str = ", ".join(to_vba_literal(arg) for arg in self.method_args)
        return f'{obj_name}{self.method_name}({args_str})'

class HistoryListGenerator:
    def __init__(self, history_list_provider: IHistoryListProvider) -> None:
        self.names = {}
        # CST replaces the previous history entry if the next one has the same title. Counters
        # restart with every generator, so an ID keeps titles of different generators apart.
        self.title_suffix = f' [{uuid.uuid4().hex[:6]}]'
        self.history: list[HistoryItem] = []
        self.history_list_provider = history_list_provider

    def invoke_method(self, object_name, method_name, *args) -> None:
        self.generate_item(HistoryItem(object_name, method_name, *args))

    def cache_method(self, object_name, method_name, *args) -> None:
        self.history.append(HistoryItem(object_name, method_name, *args))

    def flush_cache(self, item_name: Optional[str]):
        if not self.history:
            return
        item_name = '' if item_name is None else item_name
        name_id = self.names.get(item_name, 0)
        self.names[item_name] = name_id + 1
        item_name += f':{name_id}{self.title_suffix}'
        code = ''
        for item in self.history:
            code += item.to_vba_code() + os.linesep
        # Clear first: commands rejected by CST must not be sent again with the next item
        self.history.clear()
        self.history_list_provider.add_to_history(item_name, code)

    def generate_item(self, item: HistoryItem):
        name = '' if item.object_name is None else f'{item.object_name}.'
        name += item.method_name
        name_id = self.names.get(name, 0)
        self.names[name] = name_id + 1
        name += f':{name_id}{self.title_suffix}'
        self.history_list_provider.add_to_history(name, item.to_vba_code())

class IHistoryListGeneratorProvider(Protocol):
    def get_history_list_generator(self) -> HistoryListGenerator: ...
