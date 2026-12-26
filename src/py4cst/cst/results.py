from .. import installation_util
from . import ResultModule
from typing import Optional, Union
import os.path

class Results:
    def __init__(
            self, project_file_path: str,
            version_or_install_dir: Optional[Union[int,str]] = None,
            allow_interactive: bool = True) -> None:
        project_file_path = os.path.abspath(project_file_path)
        # A CST Python lib that is already loaded can't be replaced by another version
        if version_or_install_dir is not None or \
                installation_util.get_loaded_cst_python_lib_path() is None:
            if version_or_install_dir is None:
                version_or_install_dir = installation_util.get_win_version_for_results(
                    project_file_path)
            installation_util.load_win_cst_python_lib(version_or_install_dir)
        import cst.results # type: ignore
        self.proj_file = cst.results.ProjectFile(project_file_path, allow_interactive)

    def get_3d(self) -> ResultModule:
        return ResultModule(self.proj_file.get_3d())

    def get_schematic(self) -> ResultModule:
        return ResultModule(self.proj_file.get_schematic())
