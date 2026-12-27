from .. import installation_util
from . import Project, IQuietModeController
from typing import Optional, Union
from enum import Enum
import os.path
import weakref

def _try_set_quiet_mode(design_env, enabled: bool) -> None:
    try:
        design_env.set_quiet_mode(enabled)
    except Exception:
        pass  # CST was closed in the meantime

class Interface(IQuietModeController):
    class StartMode(Enum):
        New = 'New'
        ExistingOrNew = 'ExistingOrNew'
        Existing = 'Existing'

        @staticmethod
        def to_cst(value):
            from cst.interface import DesignEnvironment # type: ignore
            return getattr(DesignEnvironment.StartMode, value.value)

        @staticmethod
        def from_cst(value):
            return Interface.StartMode(value.name)

    def __init__(
            self, version_or_install_dir: Optional[Union[int,str]] = None,
            start_mode: StartMode = StartMode.ExistingOrNew) -> None:
        installation_util.load_win_cst_python_lib(version_or_install_dir)
        from cst.interface import running_design_environments # type: ignore
        self.stored_quiet_mode = False
        running = running_design_environments()
        self.__init_cst_interface(start_mode)
        # A CST started here is quiet, but the user may continue in its window after the script
        quiet_at_exit = self.design_env.pid() in running and self.is_in_quiet_mode()
        # Runs before Python drops the connection, which is too late for __del__
        self._quiet_mode_restorer = weakref.finalize(
            self, _try_set_quiet_mode, self.design_env, quiet_at_exit)
        self.set_quiet_mode(True)

    def __init_cst_interface(self, start_mode: StartMode) -> None:
        from cst.interface import DesignEnvironment # type: ignore
        self.design_env = DesignEnvironment(mode=Interface.StartMode.to_cst(start_mode))

    def store_quiet_mode(self) -> None:
        self.stored_quiet_mode = self.is_in_quiet_mode()

    def restore_quiet_mode(self) -> None:
        self.set_quiet_mode(self.stored_quiet_mode)

    def store_and_disable_quiet_mode(self) -> None:
        self.store_quiet_mode()
        self.set_quiet_mode(False)

    def store_and_enable_quiet_mode(self) -> None:
        self.store_quiet_mode()
        self.set_quiet_mode(True)

    def set_quiet_mode(self, enabled: bool = True) -> None:
        self.design_env.set_quiet_mode(enabled)

    def is_in_quiet_mode(self) -> bool:
        return self.design_env.in_quiet_mode()

    def get_open_projects(self) -> list[str]:
        return self.design_env.list_open_projects()

    def open_project(self, path: str) -> Project:
        return Project(self.design_env.open_project(os.path.abspath(path)), self)

    def get_active_project(self) -> Project:
        return Project(self.design_env.active_project(), self)

    def new_project(self, kind: Project.Kind) -> Project:
        return Project(self.design_env.new_project(Project.Kind.to_cst(kind)), self)

    def new_cable_studio_project(self) -> Project:
        return Project(self.design_env.new_cs(), self)

    def new_design_studio_project(self) -> Project:
        return Project(self.design_env.new_ds(), self)

    def new_em_studio_project(self) -> Project:
        return Project(self.design_env.new_ems(), self)

    def new_filter_designer_3d_project(self) -> Project:
        return Project(self.design_env.new_fd3d(), self)

    def new_mphysics_studio_project(self) -> Project:
        return Project(self.design_env.new_mps(), self)

    def new_microwave_studio_project(self) -> Project:
        return Project(self.design_env.new_mws(), self)

    def new_pcb_studio_project(self) -> Project:
        return Project(self.design_env.new_pcbs(), self)

    def new_particle_studio_project(self) -> Project:
        return Project(self.design_env.new_ps(), self)

    def close(self) -> None:
        self._quiet_mode_restorer.detach()
        self.design_env.close()

    @staticmethod
    def get_version() -> str:
        from cst.interface import DesignEnvironment # type: ignore
        return DesignEnvironment.version()
