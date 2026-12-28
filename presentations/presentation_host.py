from abc import ABC, abstractmethod
from typing import Optional


class PresentationHost(ABC):
    """Implementation-neutral runtime interface for an Application Presentation."""

    def __init__(self, app, shell=None):
        self.app = app
        self.shell = shell
        self.panels = {}
        self.active_panel_id = None

    def __getattr__(self, name):
        shell = self.__dict__.get("shell")
        if shell is not None:
            return getattr(shell, name)
        raise AttributeError(name)

    def get_panel(self, panel_id: str):
        return self.panels.get(panel_id)

    def panel_exists(self, panel_id: str) -> bool:
        return panel_id in self.panels

    def hide_panel(self, panel_id: str) -> None:
        panel = self.get_panel(panel_id)
        if panel is not None:
            panel.hide()

    def set_panel_title(self, panel_id: str, title: str) -> None:
        panel = self.get_panel(panel_id)
        if panel is not None:
            panel.setWindowTitle(title)

    @abstractmethod
    def setup_ui(self) -> None:
        pass

    @abstractmethod
    def teardown_ui(self) -> None:
        pass

    @abstractmethod
    def add_panel(self, panel_id: str, title: str, widget, color=None):
        pass

    @abstractmethod
    def remove_panel(self, panel_id: str) -> None:
        pass

    @abstractmethod
    def show_panel(self, panel_id: str) -> None:
        pass

    def get_active_panel_id(self) -> Optional[str]:
        return self.active_panel_id

    @abstractmethod
    def capture_state(self) -> dict:
        pass

    @abstractmethod
    def restore_state(
        self,
        state: dict,
        adjust_main_window_size: bool = True,
    ) -> None:
        pass

    @abstractmethod
    def install_menu_actions(self) -> None:
        pass

    @abstractmethod
    def remove_menu_actions(self) -> None:
        pass

    def setup_quickaccess(self) -> None:
        return None

    def refresh_quickaccess(self) -> None:
        return None

    def status_bar_view_action_names(self) -> tuple:
        return ()
