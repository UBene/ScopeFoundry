from .mdi import MdiPresentation
from .presentation_host import PresentationHost


class DockedPresentation(PresentationHost):
    """Temporary composition-only Docked scaffold using MDI behavior."""

    def __init__(self, app):
        mdi = MdiPresentation(app)
        PresentationHost.__init__(self, app, mdi.shell)
        mdi.shell.host = self
        self._mdi = mdi
        self.panels = mdi.panels

    def status_bar_view_action_names(self) -> tuple:
        return self._mdi.status_bar_view_action_names()

    def initialize_ui(self) -> None:
        self._mdi.initialize_ui()

    def setup_ui(self) -> None:
        self._mdi.setup_ui()

    def teardown_ui(self) -> None:
        self._mdi.teardown_ui()

    def teardown_resources(self) -> None:
        self._mdi.teardown_resources()

    def add_panel(self, panel_id: str, title: str, widget, color=None):
        panel = self._mdi.add_panel(panel_id, title, widget, color)
        self.panels = self._mdi.panels
        return panel

    def remove_panel(self, panel_id: str) -> None:
        self._mdi.remove_panel(panel_id)
        self.panels = self._mdi.panels

    def show_panel(self, panel_id: str) -> None:
        self._mdi.show_panel(panel_id)

    def capture_state(self) -> dict:
        return self._mdi.capture_state()

    def restore_state(
        self,
        state: dict,
        adjust_main_window_size: bool = True,
    ) -> None:
        self._mdi.restore_state(state, adjust_main_window_size)

    def install_menu_actions(self) -> None:
        self._mdi.install_menu_actions()

    def remove_menu_actions(self) -> None:
        self._mdi.remove_menu_actions()

    def setup_quickaccess(self) -> None:
        self._mdi.setup_quickaccess()

    def refresh_quickaccess(self) -> None:
        self._mdi.refresh_quickaccess()

