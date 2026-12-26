from typing import Optional

from functools import partial

from qtpy import QtCore, QtWidgets

from ScopeFoundry.helper_funcs import ignore_on_close

from .presentation_host import PresentationHost
from .presentation_shell import PresentationShell


class MdiPresentation(PresentationShell, PresentationHost):
    def __init__(self, app):
        PresentationShell.__init__(self, app)
        PresentationHost.__init__(self, app)
    @staticmethod
    def _qrect_tuple(rect):
        return (rect.x(), rect.y(), rect.width(), rect.height())

    @staticmethod
    def _restore_panel_state(panel, state) -> None:
        panel.showNormal()
        if state.get("fullscreen", False):
            panel.showFullScreen()
        elif state.get("maximized", False):
            panel.showMaximized()
        elif state.get("minimized", False):
            panel.showMinimized()
        else:
            geometry = state.get("geometry")
            if geometry is not None:
                panel.setGeometry(*geometry)

    def capture_state(self) -> dict:
        app = self.app
        panel_order = self.capture_panel_order()
        main_state = {
            "geometry": self._qrect_tuple(self.main_window.geometry()),
            "maximized": self.main_window.isMaximized(),
            "minimized": self.main_window.isMinimized(),
            "fullscreen": self.main_window.isFullScreen(),
            "col_splitter_sizes": self.main_window.col_splitter.sizes(),
        }
        state = {
            "presentation": "mdi",
            "main": main_state,
            "view_mode": (
                "tab"
                if self.captures_tabbed_view()
                else "subwindow"
            ),
            "log": self._panel_state(app.logging_subwin, panel_order),
            "console": self._panel_state(app.console_subwin, panel_order),
        }
        for panel_id, panel in self.panels.items():
            if panel_id in ("log", "console"):
                continue
            if panel is not None:
                state[panel_id] = self._panel_state(panel, panel_order)
        return state

    def _panel_state(self, panel, panel_order) -> dict:
        state = {
            "geometry": self._qrect_tuple(panel.geometry()),
            "maximized": panel.isMaximized(),
            "minimized": panel.isMinimized(),
            "fullscreen": panel.isFullScreen(),
        }
        for panel_id, candidate in self.panels.items():
            if candidate is panel and panel_id in panel_order:
                state["z"] = panel_order.index(panel_id)
                break
        return state

    def restore_state(self, state: dict, adjust_main_window_size: bool = True) -> None:
        app = self.app
        app._suppress_subwin_scaling = True
        for panel_id, panel_state in state.items():
            if panel_id in ("presentation", "view_mode"):
                continue
            if panel_id == "main":
                if adjust_main_window_size:
                    self._restore_panel_state(self.main_window, panel_state)
                    if "col_splitter_sizes" in panel_state:
                        self.main_window.col_splitter.setSizes(
                            panel_state["col_splitter_sizes"]
                        )
            elif panel_id == "log":
                self._restore_panel_state(app.logging_subwin, panel_state)
            elif panel_id == "console":
                self._restore_panel_state(app.console_subwin, panel_state)
            elif panel_id.startswith("mm/"):
                measurement_name = panel_id.split("/", 1)[-1]
                measurement = app.measurements.get(measurement_name)
                if measurement is None:
                    continue
                if measurement.subwin is None:
                    app._pending_win_states[measurement_name] = panel_state
                    continue
                self._restore_panel_state(measurement.subwin, panel_state)
                if measurement.settings["hidden"]:
                    measurement.subwin.hide()

        if state.get("view_mode") == "tab":
            self.set_tab_mode()
        else:
            self.set_subwindow_mode()

        z_ordered = sorted(
            (
                (name, app_panel)
                for name, app_panel in {
                    "log": app.logging_subwin,
                    "console": app.console_subwin,
                    **{
                        panel_id: panel
                        for panel_id, panel in self.panels.items()
                        if panel_id.startswith("mm/")
                    },
                }.items()
                if name in state and "z" in state[name]
            ),
            key=lambda item: state[item[0]]["z"],
        )
        for _name, panel in z_ordered:
            panel.raise_()
        if z_ordered:
            self.main_window.mdiArea.setActiveSubWindow(z_ordered[-1][1])
        app._suppress_subwin_scaling = False
    def captures_tabbed_view(self) -> bool:
        return (
            self.main_window.mdiArea.viewMode()
            == QtWidgets.QMdiArea.ViewMode.TabbedView
        )

    def capture_panel_order(self) -> list:
        stacking = self.main_window.mdiArea.subWindowList(
            QtWidgets.QMdiArea.WindowOrder.StackingOrder
        )
        ordered = []
        for subwin in stacking:
            for panel_id, panel in self.panels.items():
                if panel is subwin:
                    ordered.append(panel_id)
                    break
        return ordered

    def set_active_panel(self, panel_id: str) -> None:
        subwin = self.panels.get(panel_id)
        if subwin is not None:
            self.main_window.mdiArea.setActiveSubWindow(subwin)
            subwin.raise_()

    def refresh_quickaccess(self) -> None:
        app = self.app
        if app.quickbar is not None:
            self.main_window.quickaccess_scrollArea.setVisible(True)
            layout = self.main_window.quickaccess_layout
            if layout.indexOf(app.quickbar) == -1:
                layout.addWidget(app.quickbar)

    def add_subwindow(self, widget, title, color=None):
        mdi_area = self.main_window.mdiArea
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(widget)
        scroll.setMinimumSize(0, 0)
        subwin = mdi_area.addSubWindow(
            scroll,
            QtCore.Qt.WindowType.CustomizeWindowHint
            | QtCore.Qt.WindowType.WindowTitleHint
            | QtCore.Qt.WindowType.WindowMinMaxButtonsHint,
        )
        subwin.setMinimumSize(0, 0)
        ignore_on_close(subwin)
        subwin.setWindowTitle(title)
        subwin.setWindowIcon(widget.windowIcon())
        subwin.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.MinimumExpanding,
            QtWidgets.QSizePolicy.Policy.MinimumExpanding,
        )
        subwin.show()
        self._add_snap_actions(subwin)
        return subwin

    def snap_subwindow(self, subwin, side: str) -> None:
        area = self.main_window.mdiArea.viewport().rect()
        width = area.width()
        height = area.height()
        rects = {
            "left": (0, 0, width // 2, height),
            "right": (width // 2, 0, width - width // 2, height),
            "top": (0, 0, width, height // 2),
            "bottom": (0, height // 2, width, height - height // 2),
        }
        subwin.showNormal()
        subwin.setGeometry(*rects[side])
        subwin.raise_()

    def _add_snap_actions(self, subwin) -> None:
        buttons = []
        for text, tip, side in [
            ("\u2b12", "Snap top half", "top"),
            ("\u2b13", "Snap bottom half", "bottom"),
            ("\u25e7", "Snap left half", "left"),
            ("\u25e8", "Snap right half", "right"),
        ]:
            button = QtWidgets.QToolButton(subwin)
            button.setText(text)
            button.setToolTip(tip)
            button.setAutoRaise(True)
            button.clicked.connect(partial(self.snap_subwindow, subwin, side))
            buttons.append(button)

        subwin._presentation_snap_buttons = buttons

        def reposition():
            if QtCore.QCoreApplication.closingDown():
                return
            size = 24
            x = subwin.width() - 8 - size * len(buttons)
            visible = not subwin.isMaximized()
            for button in buttons:
                button.setGeometry(
                    x,
                    4,
                    size,
                    size,
                )
                x += size
                button.setVisible(visible)
                button.raise_()

        class _SnapPositionFilter(QtCore.QObject):
            def eventFilter(self, obj, event):
                if event.type() in (
                    QtCore.QEvent.Type.Resize,
                    QtCore.QEvent.Type.Show,
                    QtCore.QEvent.Type.WindowStateChange,
                ):
                    reposition()
                return False

        subwin._presentation_snap_filter = _SnapPositionFilter(subwin)
        subwin.installEventFilter(subwin._presentation_snap_filter)
        reposition()

    def setup_ui(self) -> None:
        app = self.app
        self.main_window.mdiArea.setVisible(True)
        self.main_window.mdiArea.setMinimumSize(QtCore.QSize(0, 0))
        self.main_window.quickaccess_scrollArea.setVisible(True)
        self.main_window.col_splitter.setStretchFactor(0, 0)
        self.main_window.col_splitter.setStretchFactor(1, 1)
        self.main_window.mdiArea.setTabsClosable(False)
        self.main_window.mdiArea.setTabsMovable(True)
        app.logging_subwin = self.add_panel("log", "Log", app.logging_widget)
        app.console_subwin = self.add_panel("console", "Console", app.console_widget)

    def teardown_ui(self) -> None:
        self.remove_menu_actions()

    def install_menu_actions(self) -> None:
        registry = self.app.menu_registry
        window = registry.ensure_menu("window", "View")
        registry.add_submenu_separator("file", "legacy")
        registry.add_submenu_action(
            "file",
            "legacy",
            "save_window_positions",
            "Save Window Positions ...",
            callback=self.app.window_positions_save_dialog,
        )
        registry.add_submenu_action(
            "file",
            "legacy",
            "load_window_positions",
            "Load Window Positions ...",
            callback=self.app.window_positions_load_dialog,
        )
        registry.add_separator("window")
        registry.add_action(
            "window",
            "tab_mode",
            "&Tab Mode",
            callback=lambda _checked=False: self.set_tab_mode(),
            shortcut="Alt+T",
            checkable=True,
        )
        registry.add_action(
            "window",
            "subwindow_mode",
            "Sub&window Mode",
            callback=lambda _checked=False: self.set_subwindow_mode(),
            shortcut="Alt+W",
            checkable=True,
        )
        registry.add_action(
            "window",
            "cascade",
            "Cascade",
            callback=lambda _checked=False: self.cascade_layout(),
        )
        registry.add_action(
            "window",
            "tile",
            "Tile",
            callback=lambda _checked=False: self.tile_layout(),
        )

    def remove_menu_actions(self) -> None:
        registry = self.app.menu_registry
        for name in (
            "save_window_positions",
            "load_window_positions",
            "tab_mode",
            "subwindow_mode",
            "cascade",
            "tile",
        ):
            registry.remove_action(name)

    def set_tab_mode(self) -> None:
        self.main_window.mdiArea.setViewMode(
            QtWidgets.QMdiArea.ViewMode.TabbedView
        )

    def set_subwindow_mode(self) -> None:
        self.main_window.mdiArea.setViewMode(
            QtWidgets.QMdiArea.ViewMode.SubWindowView
        )

    def toggle_view_mode(self) -> None:
        if (
            self.main_window.mdiArea.viewMode()
            == QtWidgets.QMdiArea.ViewMode.TabbedView
        ):
            self.set_subwindow_mode()
        else:
            self.set_tab_mode()

    def tile_layout(self) -> None:
        self.set_subwindow_mode()
        self.main_window.mdiArea.tileSubWindows()

    def cascade_layout(self) -> None:
        self.set_subwindow_mode()
        self.main_window.mdiArea.cascadeSubWindows()

    def setup_quickaccess(self) -> None:
        app = self.app
        scroll_area = self.main_window.quickaccess_scrollArea
        if isinstance(app.quickbar, QtWidgets.QWidget):
            self.main_window.quickaccess_scrollArea.setVisible(True)
            layout = self.main_window.quickaccess_layout
            if layout.indexOf(app.quickbar) == -1:
                layout.addWidget(app.quickbar)
        else:
            scroll_area.setVisible(False)
        self.main_window.quickaccess_layout.addWidget(app.favorites_widget.scroll_area)
        if app.favorites_widget.has_items():
            scroll_area.setVisible(True)
        scroll_area.setHorizontalScrollBarPolicy(
            QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        scroll_area.setSizeAdjustPolicy(
            QtWidgets.QAbstractScrollArea.SizeAdjustPolicy.AdjustIgnored
        )
        scroll_area.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Maximum,
            QtWidgets.QSizePolicy.Policy.Preferred,
        )
        if scroll_area.widget() is not None:
            scroll_area.widget().setSizePolicy(
                QtWidgets.QSizePolicy.Policy.Maximum,
                QtWidgets.QSizePolicy.Policy.Preferred,
            )

        def update_quickaccess_width():
            viewport_width = scroll_area.viewport().width()
            if scroll_area.widget() is not None:
                scroll_area.widget().setFixedWidth(viewport_width)

        original_resize = scroll_area.resizeEvent

        def quickaccess_resize_event(event):
            original_resize(event)
            update_quickaccess_width()

        scroll_area.resizeEvent = quickaccess_resize_event
        self.main_window.col_splitter.splitterMoved.connect(update_quickaccess_width)
        update_quickaccess_width()

        mdi_area = self.main_window.mdiArea
        app._suppress_subwin_scaling = False

        class _ProportionalSubwinFilter(QtCore.QObject):
            def eventFilter(self, obj, event):
                if event.type() != QtCore.QEvent.Type.Resize:
                    return False
                old, new = event.oldSize(), event.size()
                if (
                    app._suppress_subwin_scaling
                    or old.width() <= 0
                    or old.height() <= 0
                ):
                    return False
                if (
                    mdi_area.viewMode()
                    != QtWidgets.QMdiArea.ViewMode.SubWindowView
                ):
                    return False
                fx = new.width() / old.width()
                fy = new.height() / old.height()
                for subwin in mdi_area.subWindowList():
                    if (
                        subwin.isMaximized()
                        or subwin.isMinimized()
                        or subwin.isFullScreen()
                    ):
                        continue
                    geometry = subwin.geometry()
                    subwin.setGeometry(
                        round(geometry.x() * fx),
                        round(geometry.y() * fy),
                        max(round(geometry.width() * fx), 1),
                        max(round(geometry.height() * fy), 1),
                    )
                return False

        app._proportional_subwin_filter = _ProportionalSubwinFilter(mdi_area)
        mdi_area.installEventFilter(app._proportional_subwin_filter)

    def add_panel(self, panel_id: str, title: str, widget, color=None):
        subwin = self.add_subwindow(widget, title, color)
        self.panels[panel_id] = subwin
        if panel_id.startswith("mm/"):
            measurement_name = panel_id.split("/", 1)[-1]
            panel_state = self.app._pending_win_states.pop(measurement_name, None)
            if panel_state is not None:
                self._restore_panel_state(subwin, panel_state)
                measurement = self.app.measurements.get(measurement_name)
                if measurement is not None and measurement.settings["hidden"]:
                    subwin.hide()
        return subwin

    def remove_panel(self, panel_id: str) -> None:
        subwin = self.panels.pop(panel_id, None)
        if subwin is None:
            return
        self.main_window.mdiArea.removeSubWindow(subwin)
        subwin.deleteLater()

    def show_panel(self, panel_id: str) -> None:
        subwin = self.panels.get(panel_id)
        if subwin is None:
            return
        if (
            self.main_window.mdiArea.viewMode()
            == QtWidgets.QMdiArea.ViewMode.TabbedView
        ):
            subwin.showMaximized()
        else:
            subwin.showNormal()
        subwin.raise_()
        self.active_panel_id = panel_id

    def get_active_panel_id(self) -> Optional[str]:
        active = self.main_window.mdiArea.activeSubWindow()
        for panel_id, subwin in self.panels.items():
            if subwin is active:
                return panel_id
        return super().get_active_panel_id()
