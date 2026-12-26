import glob
import os
import re
import sys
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

def add_win_installation_to_path_by_version(version: int):
    add_win_installation_to_path(get_win_install_path(version))

def add_win_installation_to_path(cst_install_dir: int):
    path = os.path.join(cst_install_dir, 'AMD64', 'python_cst_libraries')
    if os.path.isdir(path):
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
