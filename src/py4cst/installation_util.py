import glob
import json
import os
import re
import sys
import warnings
from typing import Optional, Union

def get_win_install_parent_path() -> str:
    return os.path.join('C:', os.sep, 'Program Files (x86)')

def get_win_install_parent_paths() -> tuple[str, ...]:
    # CST Studio Suite 2024 installs to 'Program Files (x86)', 2027 to 'Program Files'
    return (get_win_install_parent_path(), os.path.join('C:', os.sep, 'Program Files'))

def get_win_install_path(cst_version: int) -> str:
    paths = [
        os.path.join(parent_path, f'CST Studio Suite {cst_version}')
        for parent_path in get_win_install_parent_paths()]
    for path in paths:
        if os.path.isdir(path):
            return path
    return paths[0]

def find_win_installed_versions() -> tuple[int, ...]:
    res = set()
    for dir_path in get_win_install_parent_paths():
        if not os.path.isdir(dir_path):
            continue
        for file_path in os.listdir(dir_path):
            if os.path.isdir(os.path.join(dir_path, file_path)):
                match = re.fullmatch(r'CST Studio Suite (\d+)', file_path)
                if match is not None:
                    res.add(int(match.group(1)))
    return tuple(sorted(res))

def get_win_latest_installed_version() -> Optional[int]:
    versions = find_win_installed_versions()
    return None if len(versions) == 0 else max(versions)

def supports_running_python(cst_install_dir: str) -> bool:
    # CST ships its Python modules only for some Python versions, e.g. CST 2027 for 3.10-3.14
    module_name = f'_cst_interface.cp{sys.version_info[0]}{sys.version_info[1]}-*.pyd'
    return len(glob.glob(
        os.path.join(glob.escape(cst_install_dir), 'AMD64', module_name))) > 0

def get_win_default_version() -> Optional[int]:
    # The newest version that supports the running Python. If there is none, the newest one.
    versions = [
        version for version in find_win_installed_versions()
        if supports_running_python(get_win_install_path(version))]
    return get_win_latest_installed_version() if len(versions) == 0 else max(versions)

def get_project_version(project_file_path: str) -> Optional[int]:
    # The CST version that saved the project last, None if it can't be determined
    path = os.path.join(os.path.splitext(project_file_path)[0], 'Model', 'Model.prj')
    try:
        with open(path, encoding='utf-8', errors='replace') as file:
            match = re.search(r'Version (\d{4})\.', json.load(file)['ProjectVersion'])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return None if match is None else int(match.group(1))

def get_win_version_for_results(project_file_path: str) -> Optional[int]:
    # CST reads only results saved by the same or the previous version, so the oldest
    # version that isn't older than the project is the best choice
    project_version = get_project_version(project_file_path)
    versions = [] if project_version is None else [
        version for version in find_win_installed_versions()
        if version >= project_version and supports_running_python(get_win_install_path(version))]
    return get_win_default_version() if len(versions) == 0 else min(versions)

def get_loaded_cst_python_lib_path() -> Optional[str]:
    file_path = getattr(sys.modules.get('cst'), '__file__', None)
    return None if file_path is None else os.path.dirname(os.path.dirname(file_path))

def add_win_installation_to_path_by_version(version: int):
    add_win_installation_to_path(get_win_install_path(version))

def add_win_installation_to_path(cst_install_dir: int):
    path = os.path.join(cst_install_dir, 'AMD64', 'python_cst_libraries')
    if os.path.isdir(path):
        loaded_path = get_loaded_cst_python_lib_path()
        if loaded_path is not None and \
                os.path.normcase(os.path.abspath(loaded_path)) != os.path.normcase(os.path.abspath(path)):
            warnings.warn(
                f'The CST Python lib from \'{loaded_path}\' is already loaded and stays in use '+
                f'instead of \'{path}\'. Use a separate Python process for each CST version.',
                stacklevel=2)
            return
        sys.path.append(path)
    else:
        raise RuntimeError(
            'Failed to add the CST Python lib folder to path. '+
            f'Directory \'{path}\' doesn\'t exist.')

def load_win_cst_python_lib(version_or_install_dir: Optional[Union[int,str]] = None) -> None:
    if version_or_install_dir is None:
        version_or_install_dir = get_win_default_version()
        if version_or_install_dir is None:
            raise RuntimeError(
                'No CST Studio Suite installation directory found at standard paths. '+
                'Please provide the installation directory manually.')
    if isinstance(version_or_install_dir, int):
        add_win_installation_to_path_by_version(version_or_install_dir)
    else:
        add_win_installation_to_path(version_or_install_dir)
