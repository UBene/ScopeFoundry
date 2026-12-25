from qtpy import QtCore

from .presentation_host import PresentationHost


class DetachedPresentation(PresentationHost):
    def capture_state(self) -> dict:
        app = self.app
        return {
            "presentation": "detached",
            "main": {
                "geometry": (
                    app.ui.geometry().x(),
                    app.ui.geometry().y(),
                    app.ui.geometry().width(),
                    app.ui.geometry().height(),
                ),
                "maximized": app.ui.isMaximized(),
                "minimized": app.ui.isMinimized(),
                "fullscreen": app.ui.isFullScreen(),
            },
        }

    def restore_state(self, state: dict, adjust_main_window_size: bool = True) -> None:
        if not adjust_main_window_size:
            return
        main_state = state.get("main", {})
        geometry = main_state.get("geometry")
        if geometry is not None:
            self.app.ui.setGeometry(*geometry)
        if main_state.get("fullscreen", False):
            self.app.ui.showFullScreen()
        elif main_state.get("maximized", False):
            self.app.ui.showMaximized()
        elif main_state.get("minimized", False):
            self.app.ui.showMinimized()
    def setup_ui(self) -> None:
        app = self.app
        mdi_area = getattr(app.ui, "mdiArea", None)
        if mdi_area is not None:
            mdi_area.setVisible(False)
            mdi_area.setMinimumSize(QtCore.QSize(0, 0))
        quickaccess = getattr(app.ui, "quickaccess_scrollArea", None)
        if quickaccess is not None:
            quickaccess.setVisible(False)
        app.logging_subwin = self.add_panel("log", "Log", app.logging_widget)
        app.console_subwin = self.add_panel("console", "Console", app.console_widget)

    def teardown_ui(self) -> None:
        self.remove_menu_actions()

    def install_menu_actions(self) -> None:
        registry = self.app.menu_registry
        registry.ensure_menu("window", "Window")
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
