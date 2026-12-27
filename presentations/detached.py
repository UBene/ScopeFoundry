from qtpy import QtCore

from .presentation_host import PresentationHost
from .presentation_shell import PresentationShell


class DetachedPresentation(PresentationShell, PresentationHost):
    def __init__(self, app):
        PresentationShell.__init__(self, app)
        PresentationHost.__init__(self, app)

    def status_bar_view_action_names(self) -> tuple:
        return ("load_all_measurement_uis",)

    def capture_state(self) -> dict:
        app = self.app
        return {
            "presentation": "detached",
            "main": {
                "geometry": (
                    self.main_window.geometry().x(),
                    self.main_window.geometry().y(),
                    self.main_window.geometry().width(),
                    self.main_window.geometry().height(),
                ),
                "maximized": self.main_window.isMaximized(),
                "minimized": self.main_window.isMinimized(),
                "fullscreen": self.main_window.isFullScreen(),
            },
        }

    def restore_state(self, state: dict, adjust_main_window_size: bool = True) -> None:
        if not adjust_main_window_size:
            return
        main_state = state.get("main", {})
        geometry = main_state.get("geometry")
        if geometry is not None:
            self.main_window.setGeometry(*geometry)
        if main_state.get("fullscreen", False):
            self.main_window.showFullScreen()
        elif main_state.get("maximized", False):
            self.main_window.showMaximized()
        elif main_state.get("minimized", False):
            self.main_window.showMinimized()
    def setup_ui(self) -> None:
        app = self.app
        mdi_area = getattr(self.main_window, "mdiArea", None)
        if mdi_area is not None:
            mdi_area.setVisible(False)
            mdi_area.setMinimumSize(QtCore.QSize(0, 0))
        quickaccess = getattr(self.main_window, "quickaccess_scrollArea", None)
        if quickaccess is not None:
            quickaccess.setVisible(False)
        app.console_subwin = self.add_panel("console", "Console", app.console_widget)
        app.console_subwin.hide()

    def teardown_ui(self) -> None:
        self.remove_menu_actions()

    def install_menu_actions(self) -> None:
        registry = self.app.menu_registry
        registry.ensure_menu("window", "View")
        registry.add_action(
            "window",
            "load_all_measurement_uis",
            "Load All Measurement UIs",
            callback=lambda _checked=False: self.app._load_all_measure_uis(),
        )

    def remove_menu_actions(self) -> None:
        self.app.menu_registry.remove_action("load_all_measurement_uis")
    def add_panel(self, panel_id: str, title: str, widget, color=None):
        widget.setWindowTitle(title)
        widget.show()
        self.panels[panel_id] = widget
        return widget

    def remove_panel(self, panel_id: str) -> None:
        widget = self.panels.pop(panel_id, None)
        if widget is not None:
            widget.close()
            widget.deleteLater()

    def show_panel(self, panel_id: str) -> None:
        widget = self.panels.get(panel_id)
        if widget is None:
            return
        widget.show()
        widget.raise_()
        widget.activateWindow()
        self.active_panel_id = panel_id
