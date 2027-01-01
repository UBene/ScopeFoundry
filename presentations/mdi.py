import re
import sys
from pathlib import Path
from typing import Optional

from functools import partial
from qtpy import QtCore, QtGui, QtWidgets


from ..dynamical_widgets import (
    SearchField,
    new_favorites_widget,
    new_tree_widget,
    new_widget,
)
from ..base_app.console_widget import new_console_widget
from ..helper_funcs import (
    confirm_on_close,
    get_scopefoundry_version,
    load_qt_ui_file,
    open_file,
    ignore_on_close,
)
from .presentation_shell import (
    PresentationShell,
    RichTextStatusBarButton,
    ScreenConstraintFilter,
)


from .presentation_host import PresentationHost


class MdiPresentationShell(PresentationShell):
    """Qt implementation of the legacy MDI application-wide shell."""

    def __init__(self, app, host=None):
        self.app = app
        self.host = host
        self.main_window = None

    def status_bar_view_action_names(self) -> tuple:
        if self.host is not None:
            return self.host.status_bar_view_action_names()
        return ()

    def setup_ui(self) -> None:
        pass

    def teardown_ui(self) -> None:
        if self.host is not None:
            self.host.teardown_ui()

    def setup_main_window(self) -> None:
        if self.main_window is not None:
            return
        ui_filename = getattr(self.app, "ui_filename", None)
        if ui_filename is None:
            ui_filename = self.app.this_path / "base_app" / "base_microscope_app_mdi.ui"
        self.main_window = load_qt_ui_file(ui_filename)

    def initialize_ui(self) -> None:
        app = self.app
        from ..base_app.menu_registry import MenuRegistry

        self.setup_console()
        app._setup_logging_ui()
        app.favorites_widget = new_favorites_widget(app)

        from ..base_app.recommendations_ui import RecommendationsUI
        from ..base_app.profile_ui import ProfileUI
        from ..base_app.state_history_ui import StateHistoryUI

        app.recommendations_ui = RecommendationsUI(app)
        app.profile_ui = ProfileUI(app, app.profile_manager)
        history_dir = app.profile_manager.store.profiles_dir / "history"
        app.state_history_ui = StateHistoryUI(
            app,
            history_dir,
            manager=app.state_history,
        )
        app.profile_ui.history = app.state_history_ui
        app._install_deferred_setting_ui_actions()

        app._loaded_measure_uis = {}
        app._pending_win_states = {}
        self.setup_main_window()
        self.setup_ui()

        main_window = self.dialog_parent()
        main_window.screen_constraint_filter = ScreenConstraintFilter(main_window)
        main_window.installEventFilter(main_window.screen_constraint_filter)
        self.show()
        self.activate()

        if getattr(app, "_confirm_close", True):
            confirm_on_close(
                widget=main_window,
                title=f"Close {app.name}",
                message=f"Shut down or restart {app.name}?",
                func_on_close=app._prepare_for_close,
                func_on_restart=app.restart,
            )
        app._setup_status_bar_logging()

        with open(app.this_path / "base_app" / "base_microscope_app.qss", "r") as file:
            app.qtapp.setStyleSheet(app.qtapp.styleSheet() + file.read())

        app.recommendations_ui.application.refresh_lightweight()
        app.recommendations_ui.start_update_probe()
        self.setup_buttons()
        self.setup_tree_column()
        app._connect_component_ui_signals()
        app.menu_registry = MenuRegistry(app)
        app._setup_ui_menu_bar()
        app._register_operation_shortcuts()
        app._post_setup_ui_quickaccess()
        self.setup_logo()
        self.hide_initial_auxiliary_panels()

    def compatible_main_window(self):
        return self.main_window

    def dialog_parent(self):
        return self.main_window

    def named_widget(self, name: str):
        return getattr(self.main_window, name, None)

    def show(self) -> None:
        if self.main_window is not None:
            self.main_window.show()

    def activate(self) -> None:
        if self.main_window is not None:
            self.main_window.activateWindow()

    def teardown_resources(self) -> None:
        """Detach Qt event filters and delete presentation-owned widgets."""
        main_window = getattr(self, "main_window", None)
        if main_window is not None:
            for filter_name in (
                "closeEventEater",
                "screen_constraint_filter",
                "_proportional_subwin_filter",
            ):
                event_filter = getattr(main_window, filter_name, None)
                if event_filter is not None:
                    try:
                        main_window.removeEventFilter(event_filter)
                    except RuntimeError:
                        pass
                    try:
                        delattr(main_window, filter_name)
                    except AttributeError:
                        pass

            mdi_area = getattr(main_window, "mdiArea", None)
            proportional_filter = getattr(self.app, "_proportional_subwin_filter", None)
            if mdi_area is not None and proportional_filter is not None:
                try:
                    mdi_area.removeEventFilter(proportional_filter)
                except RuntimeError:
                    pass

            for panel_id in list(getattr(self.host, "panels", {})):
                try:
                    if self.host is not None:
                        self.host.remove_panel(panel_id)
                except RuntimeError:
                    getattr(self.host, "panels", {}).pop(panel_id, None)

            try:
                main_window.hide()
                main_window.close()
                main_window.deleteLater()
            except RuntimeError:
                pass

    def set_icon(self, icon) -> None:
        if self.main_window is not None:
            self.main_window.setWindowIcon(icon)

    def set_title(self, title: str) -> None:
        if self.main_window is not None:
            self.main_window.setWindowTitle(title)

    def clear_status_bar(self) -> None:
        statusbar = getattr(self.main_window, "statusbar", None)
        if statusbar is not None:
            statusbar.clearMessage()
        self.clear_status_bar_message()

    def clear_status_bar_message(self) -> None:
        button = getattr(self, "_status_bar_message_button", None)
        if button is not None:
            button.set_rich_text("")
        menu = getattr(self, "_status_bar_history_menu", None)
        if menu is not None:
            menu.close()

    def set_status_bar_message(self, rich_text: str) -> QtWidgets.QPushButton:
        button = getattr(self, "_status_bar_message_button", None)
        if button is None:
            button = RichTextStatusBarButton()
            button.setObjectName("status_bar_message_button")
            button.setFlat(True)
            button.setStyleSheet("QPushButton { text-align: left; padding-left: 4px; }")
            button.setSizePolicy(
                QtWidgets.QSizePolicy.Policy.Ignored,
                QtWidgets.QSizePolicy.Policy.Preferred,
            )
            button.setMinimumWidth(0)
            button.clicked.connect(
                lambda _checked=False: self.show_status_bar_history()
            )
            self._status_bar_message_button = button
            self.app._status_bar_message_label = button
            self.add_status_bar_widget(button)
        button.setMaximumWidth(max(0, int(self.status_bar_width())))
        button.set_rich_text(rich_text)
        document = QtGui.QTextDocument()
        document.setHtml(rich_text)
        button.setToolTip(document.toPlainText())
        return button

    def show_status_bar_history(self) -> None:
        button = getattr(self, "_status_bar_message_button", None)
        if button is None:
            return
        menu = getattr(self, "_status_bar_history_menu", None)
        if menu is None:
            menu = QtWidgets.QMenu(button)
            menu.setTitle("Recent log entries")
            self._status_bar_history_menu = menu
        self._populate_status_bar_history(menu)
        if not menu.actions():
            return
        menu.popup(button.mapToGlobal(QtCore.QPoint(0, -menu.sizeHint().height())))

    @staticmethod
    def _status_bar_action_definition(message: str):
        match = re.search(r"-->\s*(.+?)\s*$", message)
        return match.group(1).strip() if match else None

    def _populate_status_bar_history(self, menu) -> None:
        menu.clear()
        handler = getattr(self.app, "_status_bar_handler", None)
        if handler is not None:
            for entry in handler.history:
                count = f" (x{entry['count']})" if entry["count"] > 1 else ""
                action_definition = self._status_bar_action_definition(entry["message"])
                action_callable = None
                if action_definition is not None:
                    action_callable = getattr(
                        self.app,
                        "status_actions",
                        {},
                    ).get(action_definition)
                action_match = re.search(
                    r"\s*-->\s*.+?\s*$",
                    entry["message"],
                )
                base_message = (
                    entry["message"][: action_match.start()].rstrip()
                    if action_match is not None
                    else entry["message"]
                )
                entry_text = (
                    f"{entry['timestamp']} | {entry['level']} | "
                    f"{entry['logger']}: {base_message}{count}"
                )
                if action_callable is not None:
                    display_action = (
                        action_definition[:1].upper() + action_definition[1:]
                    )
                    entry_text = f"{display_action}: {base_message}{count}"
                entry_item = menu.addAction(entry_text)
                if action_callable is not None:
                    entry_item.setIcon(
                        QtWidgets.QApplication.style().standardIcon(
                            QtWidgets.QStyle.StandardPixmap.SP_ArrowForward
                        )
                    )
                    entry_item.setToolTip(f"Run action: {action_definition}")
                    entry_item.triggered.connect(
                        lambda _checked=False, callback=action_callable, popup=menu: (
                            callback(),
                            popup.close(),
                        )
                    )
        menu.addSeparator()
        full_log_action = menu.addAction("FULL LOG")
        full_log_action.setIcon(
            QtWidgets.QApplication.style().standardIcon(
                QtWidgets.QStyle.StandardPixmap.SP_ArrowForward
            )
        )
        full_log_action.triggered.connect(lambda _checked=False: self.open_full_log())
        reset_action = menu.addAction("RESET")
        reset_action.setIcon(
            QtWidgets.QApplication.style().standardIcon(
                QtWidgets.QStyle.StandardPixmap.SP_ArrowForward
            )
        )
        reset_action.triggered.connect(
            lambda _checked=False: self.reset_status_bar_history()
        )

    def open_full_log(self) -> None:
        handler = getattr(self.app, "log_file_handler", None)
        if handler is None:
            self.app.log.warning("Full log file is unavailable --> Enable File Logging")
            return
        handler.flush()
        path = getattr(handler, "path", None)
        if not path:
            self.app.log.warning("Full log file is unavailable --> Enable File Logging")
            return
        log_path = Path(path).resolve()
        if not log_path.is_file():
            self.app.log.warning(
                "Full log file does not exist: %s --> Enable File Logging",
                log_path,
            )
            return
        open_file(str(log_path))

    def reset_status_bar_history(self) -> None:
        handler = getattr(self.app, "_status_bar_handler", None)
        if handler is not None:
            handler.reset()
        self.clear_status_bar_message()

    def add_status_bar_widget(self, widget) -> None:
        statusbar = getattr(self.main_window, "statusbar", None)
        if statusbar is not None:
            statusbar.addWidget(widget, 1)
            if (
                getattr(statusbar, "_presentation_status_bar_resize_filter", None)
                is None
            ):
                app = self.app

                class _StatusBarResizeFilter(QtCore.QObject):
                    def eventFilter(self, obj, event):
                        if event.type() == QtCore.QEvent.Type.Resize:
                            label = getattr(
                                app,
                                "_status_bar_message_label",
                                None,
                            )
                            if label is not None:
                                label.setMaximumWidth(max(0, obj.width()))
                        return False

                resize_filter = _StatusBarResizeFilter(statusbar)
                statusbar._presentation_status_bar_resize_filter = resize_filter
                statusbar.installEventFilter(resize_filter)

    def set_status_bar_style(self, style: str) -> None:
        statusbar = getattr(self.main_window, "statusbar", None)
        if statusbar is not None:
            statusbar.setStyleSheet(style)

    def status_bar_width(self) -> int:
        return 0 if self.main_window is None else self.main_window.width()

    def add_status_bar_control(self, widget) -> None:
        statusbar = getattr(self.main_window, "statusbar", None)
        container = (
            getattr(
                statusbar,
                "_presentation_status_bar_buttons",
                None,
            )
            if statusbar is not None
            else None
        )
        if container is None:
            return
        layout = container.layout()
        if layout is not None and layout.indexOf(widget) == -1:
            layout.addWidget(widget)

    def hide_initial_auxiliary_panels(self) -> None:
        for panel_name in ("console_subwin",):
            panel = getattr(self.app, panel_name, None)
            if panel is not None:
                panel.hide()

    def setup_status_bar_buttons(self) -> None:
        statusbar = getattr(self.main_window, "statusbar", None)
        if statusbar is None:
            return

        existing = getattr(statusbar, "_presentation_status_bar_buttons", None)
        if existing is not None:
            existing.deleteLater()

        registry = getattr(self.app, "menu_registry", None)
        if registry is None:
            return

        favorites = self.named_widget("quickaccess_scrollArea")
        tree = self.named_widget("lq_trees_widget")

        favorites_action = registry.add_action(
            "window",
            "show_favorites",
            "Show Favorites",
            callback=self.toggle_favorites,
            checkable=True,
            checked=favorites is not None and favorites.isVisible(),
        )
        favorites_action.setIcon(QtGui.QIcon(str(self.app.icons_path / "favorite.png")))
        tree_action = registry.add_action(
            "window",
            "show_tree",
            "Show Tree",
            callback=self.toggle_tree,
            checkable=True,
            checked=tree is not None and tree.isVisible(),
        )
        tree_pixmap = QtGui.QPixmap(32, 32)
        tree_pixmap.fill(QtCore.Qt.GlobalColor.transparent)
        painter = QtGui.QPainter(tree_pixmap)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(QtGui.QColor("#7A4A24"))
        painter.drawRoundedRect(13, 20, 6, 9, 2, 2)
        painter.setBrush(QtGui.QColor("#3F7D44"))
        painter.drawEllipse(6, 7, 20, 18)
        painter.drawEllipse(10, 2, 12, 12)
        painter.end()
        tree_action.setIcon(QtGui.QIcon(tree_pixmap))

        container = QtWidgets.QWidget(statusbar)
        container.setObjectName("presentation_status_bar_buttons")
        layout = QtWidgets.QHBoxLayout(container)
        layout.setContentsMargins(2, 0, 2, 0)
        layout.setSpacing(2)

        def add_action_button(name: str) -> None:
            action = registry.actions.get(name)
            if action is None:
                return
            button = QtWidgets.QToolButton(container)
            button.setObjectName(f"status_bar_{name}")
            button.setAutoRaise(True)
            button.setDefaultAction(action)
            button.setToolTip(action.text().replace("&", ""))
            if name == "show_favorites":
                button.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly)
                button.setFixedSize(22, 22)
            elif name == "show_tree":
                button.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly)
                button.setFixedSize(22, 22)
            elif name == "toggle_view_mode":
                button.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly)
                button.setFixedSize(22, 22)
            elif name in ("show_settings", "reload_codes"):
                button.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly)
                button.setFixedSize(22, 22)
            layout.addWidget(button)

        add_action_button("show_favorites")
        add_action_button("show_tree")
        for name in getattr(self, "status_bar_view_action_names", lambda: ())():
            add_action_button(name)

        if "show_settings" in registry.actions:
            registry.actions["show_settings"].setIcon(
                QtGui.QIcon(str(self.app.settings_icon_path))
            )
            add_action_button("show_settings")

        reload_action = registry.add_action(
            None,
            "reload_codes",
            "Reload Codes",
            callback=lambda _checked=False: self.app.reload_codes(),
        )
        reload_action.setIcon(
            QtWidgets.QApplication.style().standardIcon(
                QtWidgets.QStyle.StandardPixmap.SP_BrowserReload
            )
        )
        add_action_button("reload_codes")

        statusbar._presentation_status_bar_buttons = container
        statusbar.insertWidget(0, container, 0)
        statusbar.setContentsMargins(0, 0, 0, 0)

    def toggle_favorites(self, checked=None) -> None:
        widget = self.named_widget("quickaccess_scrollArea")
        if widget is None:
            return
        visible = not widget.isVisible() if checked is None else bool(checked)
        widget.setVisible(visible)
        action = getattr(self.app, "menu_registry", None)
        action = action.actions.get("show_favorites") if action is not None else None
        if action is not None:
            action.setChecked(visible)

    def toggle_tree(self, checked=None) -> None:
        widget = self.named_widget("lq_trees_widget")
        if widget is None:
            return
        visible = not widget.isVisible() if checked is None else bool(checked)
        widget.setVisible(visible)
        action = getattr(self.app, "menu_registry", None)
        action = action.actions.get("show_tree") if action is not None else None
        if action is not None:
            action.setChecked(visible)

    def add_to_tree_column(self, widget) -> None:
        tree_layout = getattr(self.main_window, "tree_layout", None)
        if tree_layout is not None:
            tree_layout.addWidget(widget)

    def add_tree_layout(self, layout) -> None:
        tree_layout = getattr(self.main_window, "tree_layout", None)
        if tree_layout is not None:
            tree_layout.addLayout(layout)

    def setup_buttons(self) -> None:
        app = self.app
        console_button = self.named_widget("console_pushButton")
        if console_button is not None:
            console_button.clicked.connect(app._show_console)
        autosave_button = self.named_widget("settings_autosave_pushButton")
        if autosave_button is not None:
            autosave_button.clicked.connect(app.settings_auto_save_ini)
        load_last_button = self.named_widget("settings_load_last_pushButton")
        if load_last_button is not None:
            load_last_button.clicked.connect(app.settings_load_last)
        save_button = self.named_widget("settings_save_pushButton")
        if save_button is not None:
            save_button.clicked.connect(app.settings_save_dialog)
        load_button = self.named_widget("settings_load_pushButton")
        if load_button is not None:
            load_button.clicked.connect(app.settings_load_dialog)

    def setup_logo(self) -> None:
        app = self.app
        logo_icon = QtGui.QIcon(app.logo_path)
        app.qtapp.setWindowIcon(logo_icon)
        self.set_icon(logo_icon)
        self.set_title(app.name)

    def setup_tree_column(self) -> None:
        app = self.app
        app.mm_tree = new_tree_widget(
            app.measurements.values(),
            ["Measurements", "Value"],
        )
        app.hw_tree = new_tree_widget(
            app.hardware.values(),
            ["Hardware", "Value"],
        )
        app.hardware_tree_presenter = app.hw_tree.component_presenter
        app.measurement_tree_presenter = app.mm_tree.component_presenter
        app_widget = new_widget(
            obj=app,
            title="app",
            style="form",
            include=("save_dir", "sample"),
        )
        app_widget.setAcceptDrops(True)
        app_widget.dragEnterEvent = app.on_drag_on_app_widget
        app_widget.dropEvent = app.on_drop_on_app_widget
        app_widget.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Minimum,
            QtWidgets.QSizePolicy.Policy.Maximum,
        )
        recommendation_btn = QtWidgets.QPushButton()
        recommendation_btn.setObjectName("recommendation_indicator")
        recommendation_btn.setText("")
        recommendation_btn.setToolTip("Open application recommendations")
        recommendation_btn.clicked.connect(
            lambda _checked=False: app.show_app_settings("recommendations")
        )
        recommendation_btn.hide()
        app.recommendation_btn = recommendation_btn
        if hasattr(app, "recommendations_ui"):
            app.recommendations_ui.set_recommendation_button(recommendation_btn)
        app._app_widget_buttons_layout = QtWidgets.QHBoxLayout()
        app._app_widget_buttons_layout.addWidget(recommendation_btn)
        app_widget.layout().addLayout(app._app_widget_buttons_layout)
        app_widget.setObjectName("app_settings")
        app_widget.setTitle("to inspect drop a .h5 or .ini, to load also press ctrl")

        app.tree_search_field = SearchField(
            app.hw_tree,
            app.mm_tree,
            placeholder="search path, e.g. hw/power…",
        )
        self.add_to_tree_column(app.tree_search_field)
        app.show_hidden_checkbox = QtWidgets.QCheckBox("show hidden")
        app.show_hidden_checkbox.setToolTip(
            "List hardware and measurements whose 'hidden' setting is checked"
        )
        app.show_hidden_checkbox.toggled.connect(app.hw_tree.set_show_hidden)
        app.show_hidden_checkbox.toggled.connect(app.mm_tree.set_show_hidden)
        search_layout = QtWidgets.QHBoxLayout()
        search_layout.setContentsMargins(0, 0, 0, 0)
        search_layout.addWidget(app.tree_search_field, 1)
        search_layout.addWidget(app.show_hidden_checkbox)
        self.add_tree_layout(search_layout)

        splitter = QtWidgets.QSplitter(QtCore.Qt.Orientation.Vertical)
        splitter.addWidget(app.hw_tree)
        splitter.addWidget(app.mm_tree)
        splitter.addWidget(app_widget)
        self.add_to_tree_column(splitter)

    def setup_console(self, kernel=None):
        app = self.app
        if app._ui_only_call_unavailable("Creating a console widget"):
            return None
        if not getattr(app, "enable_console", False):
            return None
        try:
            app.console_widget = new_console_widget(app, kernel)
        except Exception as err:
            print(f"failed to setup console widget {err}")
            app.console_widget = QtWidgets.QWidget()
        app.console_widget.setWindowIcon(
            QtGui.QIcon(str(app.icons_path / "console_logo.png"))
        )
        return app.console_widget

    def setup_dark_mode(self, dark_mode=None) -> None:
        app = self.app
        if hasattr(app.qtapp.styleHints(), "setColorScheme") and dark_mode is None:
            choices = QtCore.Qt.ColorScheme
            initial = QtCore.Qt.ColorScheme.Unknown.value
            app.settings.New(
                name="dark_mode",
                dtype=int,
                choices=choices,
                initial=initial,
                description=f"<i>{QtCore.Qt.ColorScheme.Unknown.name}</i> let the operating system decide",
            ).add_listener(app.set_color_scheme, argtype=int)
        elif dark_mode:
            import warnings

            warnings.warn(
                "dark mode selection only available with Qt6.8+: pip install PyQt6 or pip install --upgrade PyQt6. trying to use qdarkmode",
                RuntimeWarning,
            )
            try:
                import qdarktheme

                app.qtapp.setStyleSheet(
                    app.qtapp.styleSheet() + qdarktheme.load_stylesheet("dark")
                )
            except Exception:
                warnings.warn(
                    "trying to use qdarkmode failed. pip install pyqtdarkmode",
                    RuntimeWarning,
                )
        else:
            import warnings

            warnings.warn(
                "dark mode selection only available with Qt6.8+: pip install PyQt6 or pip install --upgrade PyQt6",
                RuntimeWarning,
            )

    @staticmethod
    def available_screen_geometry(widget) -> QtCore.QRect:
        screen = widget.screen() if hasattr(widget, "screen") else None
        if screen is None:
            qtapp = QtWidgets.QApplication.instance()
            screen = qtapp.primaryScreen() if qtapp is not None else None
        if screen is None:
            return QtCore.QRect(0, 0, 1920, 1080)
        return screen.availableGeometry()

    @staticmethod
    def constrained_geometry(widget, geometry):
        x, y, width, height = (int(value) for value in geometry)
        available = PresentationShell.available_screen_geometry(widget)
        width = max(1, min(width, available.width()))
        height = max(1, min(height, available.height()))
        x = min(
            max(x, available.left()),
            max(available.left(), available.right() - width + 1),
        )
        y = min(
            max(y, available.top()),
            max(available.top(), available.bottom() - height + 1),
        )
        return x, y, width, height

    @staticmethod
    def constrain_fullscreen_to_screen(widget) -> None:
        available = PresentationShell.available_screen_geometry(widget)
        if widget.geometry() != available:
            widget.setGeometry(available)

    def settings_select_file(self) -> str:
        app = self.app
        if app._ui_only_call_unavailable("Selecting a Settings file"):
            return ""
        fname, _ = QtWidgets.QFileDialog.getOpenFileName(
            self.dialog_parent(),
            "Open Settings file",
            "",
            "Settings File (*.ini *.h5)",
        )
        return fname

    def settings_load_dialog(self) -> str:
        app = self.app
        if app._ui_only_call_unavailable("Showing the Settings load dialog"):
            return ""
        fname = self.settings_select_file()
        if not fname:
            return ""
        app.settings_load_file(fname)
        return fname

    def window_positions_load_dialog(self) -> None:
        app = self.app
        if app._ui_only_call_unavailable("Selecting a window-position file"):
            return
        fname, _ = QtWidgets.QFileDialog.getOpenFileName(
            self.dialog_parent(),
            "Open Window Position file",
            "",
            "position File (*.json)",
        )
        if fname:
            app.load_window_positions_json(fname, adjust_main_window_size=True)

    def window_positions_save_dialog(self) -> None:
        app = self.app
        if app._ui_only_call_unavailable("Saving a window-position file"):
            return
        fname, _ = QtWidgets.QFileDialog.getSaveFileName(
            self.dialog_parent(),
            "Save Window Position file",
            "",
            "position File (*.json)",
        )
        if fname:
            app.save_window_positions_json(fname)

    def load_measurement_data_dialog(self) -> None:
        app = self.app
        if app._ui_only_call_unavailable("Selecting measurement data"):
            return
        fname, _ = QtWidgets.QFileDialog.getOpenFileName(
            self.dialog_parent(),
            "Open Measurement Data file",
            "",
            "Measurement Data File (*.h5)",
        )
        if fname:
            app.load_measurement_data(fname)

    def on_about(self) -> None:
        app = self.app
        if app._ui_only_call_unavailable("Showing About ScopeFoundry"):
            return
        with open(app.this_path / "README.md") as readme_file:
            markdown = readme_file.read().replace(
                "ScopeFoundry",
                f"ScopeFoundry ({get_scopefoundry_version()})",
                1,
            )
        readme = QtWidgets.QTextEdit()
        readme.setMarkdown(markdown)
        dialog = QtWidgets.QDialog()
        layout = QtWidgets.QVBoxLayout()
        layout.addWidget(readme)
        dialog.setLayout(layout)
        dialog.exec_()

    def show_app_settings(self, tab=None) -> None:
        app = self.app
        if app._ui_only_call_unavailable("Showing Application Preferences"):
            return
        if hasattr(app, "recommendations_ui"):
            app.recommendations_ui.application.refresh_lightweight()
            app.recommendations_ui.update_preferences_indicator()
            app.recommendations_ui.start_update_probe()
        if not hasattr(app, "_app_settings_widget"):
            app_widget = new_widget(app)
            app_widget.setAcceptDrops(True)
            app_widget.dragEnterEvent = app.on_drag_on_app_widget
            app_widget.dropEvent = app.on_drop_on_app_widget
            app_widget.setObjectName("app_settings")

            save_btn = QtWidgets.QPushButton("save ...")
            save_btn.clicked.connect(app.settings_save_dialog)
            load_btn = QtWidgets.QPushButton("load ...")
            load_btn.clicked.connect(app.settings_load_dialog)
            hlayout = QtWidgets.QHBoxLayout()
            hlayout.addWidget(save_btn)
            hlayout.addWidget(load_btn)

            widget = app._app_settings_widget = QtWidgets.QWidget()
            widget.setSizePolicy(
                QtWidgets.QSizePolicy.Policy.MinimumExpanding,
                QtWidgets.QSizePolicy.Policy.MinimumExpanding,
            )
            widget.setWindowTitle("Preferences")
            widget.setWindowIcon(QtGui.QIcon(str(app.settings_icon_path)))
            layout = QtWidgets.QVBoxLayout(widget)

            preferences_layout = QtWidgets.QHBoxLayout()
            preferences_layout.setContentsMargins(0, 0, 0, 0)
            app._app_preferences_list = QtWidgets.QListWidget()
            preference_list = app._app_preferences_list
            preference_list.setSelectionMode(
                QtWidgets.QAbstractItemView.SelectionMode.SingleSelection
            )
            preference_list.setMaximumWidth(220)
            preference_list.setMinimumWidth(180)

            app._app_preferences_stack = QtWidgets.QStackedWidget()
            preference_stack = app._app_preferences_stack
            preference_list.currentRowChanged.connect(preference_stack.setCurrentIndex)

            app_tab = QtWidgets.QWidget()
            app_layout = QtWidgets.QVBoxLayout(app_tab)
            app_layout.addWidget(app_widget)
            app_layout.addLayout(hlayout)
            app_layout.addStretch(1)
            preference_list.addItem("App settings")
            preference_stack.addWidget(app_tab)

            logging_tab = QtWidgets.QWidget()
            logging_layout = QtWidgets.QVBoxLayout(logging_tab)
            performance_warning = QtWidgets.QLabel("Logging might hamper performance.")
            performance_warning.setWordWrap(True)
            logging_layout.addWidget(performance_warning)

            consol_logging_group = QtWidgets.QGroupBox("Consol logging")
            consol_logging_layout = QtWidgets.QFormLayout(consol_logging_group)
            consol_enabled = QtWidgets.QCheckBox()
            consol_enabled.setChecked(
                app.configuration_handler.get_config_value(
                    "consol_logging_enabled", False
                )
            )
            consol_enabled.toggled.connect(app.set_consol_logging_enabled)
            consol_logging_layout.addRow("Enabled", consol_enabled)
            consol_level = QtWidgets.QComboBox()
            consol_level.addItems(("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"))
            consol_level.setCurrentText(
                app.configuration_handler.get_config_value(
                    "consol_logging_level", "DEBUG"
                )
            )
            consol_level.currentTextChanged.connect(app.set_consol_logging_level)
            consol_logging_layout.addRow("Minimum level", consol_level)
            logging_layout.addWidget(consol_logging_group)

            file_logging_group = QtWidgets.QGroupBox("File logging")
            file_logging_layout = QtWidgets.QFormLayout(file_logging_group)
            file_enabled = QtWidgets.QCheckBox()
            file_enabled.setChecked(
                app.configuration_handler.get_config_value("file_logging_enabled", True)
            )
            file_enabled.toggled.connect(app.set_file_logging_enabled)
            file_logging_layout.addRow("Enabled", file_enabled)
            file_level = QtWidgets.QComboBox()
            file_level.addItems(("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"))
            file_level.setCurrentText(
                app.configuration_handler.get_config_value("file_logging_level", "INFO")
            )
            file_level.currentTextChanged.connect(app.set_file_logging_level)
            file_logging_layout.addRow("Minimum level", file_level)
            logging_layout.addWidget(file_logging_group)

            status_logging_group = QtWidgets.QGroupBox("Status-bar logging")
            status_logging_layout = QtWidgets.QFormLayout(status_logging_group)
            enabled = QtWidgets.QCheckBox()
            enabled.setChecked(
                app.configuration_handler.get_config_value(
                    "status_bar_logging_enabled", True
                )
            )
            enabled.toggled.connect(app.set_status_bar_logging_enabled)
            status_logging_layout.addRow("Enabled", enabled)

            level = QtWidgets.QComboBox()
            level.addItems(("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"))
            level.setCurrentText(
                app.configuration_handler.get_config_value(
                    "status_bar_logging_level", "INFO"
                )
            )
            level.currentTextChanged.connect(app.set_status_bar_logging_level)
            status_logging_layout.addRow("Minimum level", level)
            logging_layout.addWidget(status_logging_group)
            logging_layout.addStretch(1)
            preference_list.addItem("Logging")
            preference_stack.addWidget(logging_tab)

            preference_list.addItem("Project")
            preference_stack.addWidget(
                app.recommendations_ui.new_project_preferences_widget()
            )

            file_loading_tab = QtWidgets.QWidget()
            file_loading_layout = QtWidgets.QVBoxLayout(file_loading_tab)
            file_loading_layout.addWidget(app.configuration_handler.new_widget())
            file_loading_layout.addWidget(
                app.configuration_handler.new_setting_mappings_widget()
            )
            preference_list.addItem("File loading")
            preference_stack.addWidget(file_loading_tab)

            components_tab = QtWidgets.QWidget()
            components_layout = QtWidgets.QVBoxLayout(components_tab)
            from ..base_app.component_picker import ComponentPicker

            component_picker = ComponentPicker(app.dynamic_components)
            components_layout.addWidget(component_picker)
            preference_list.addItem("Add or remove components")
            preference_stack.addWidget(components_tab)

            preference_list.addItem("Profiles")
            preference_stack.addWidget(app.profile_ui.new_preferences_widget())

            preference_list.addItem("Recommendations")
            preference_stack.addWidget(
                app.recommendations_ui.new_recommendations_preferences_widget()
            )
            preferences_layout.addWidget(preference_list)
            preferences_layout.addWidget(preference_stack, 1)
            layout.addLayout(preferences_layout)
            preference_list.setCurrentRow(0)

        tab_rows = {
            "project": 2,
            "file-loading": 3,
            "components": 4,
            "profiles": 5,
            "recommendations": 6,
            "logging": 1,
        }
        if tab in tab_rows:
            app._app_preferences_list.setCurrentRow(tab_rows[tab])
        if tab == "recommendations":
            app.recommendations_ui.refresh_recommendations_preferences()
        widget = app._app_settings_widget
        if widget.isMinimized():
            widget.showNormal()
        else:
            widget.show()
        widget.raise_()
        widget.activateWindow()


class MdiPresentation(PresentationHost):
    def __init__(self, app):
        shell = MdiPresentationShell(app)
        PresentationHost.__init__(self, app, shell)
        shell.host = self

    def initialize_ui(self) -> None:
        self.shell.initialize_ui()

    def teardown_resources(self) -> None:
        self.shell.teardown_resources()

    def status_bar_view_action_names(self) -> tuple:
        return ("toggle_view_mode",)

    @staticmethod
    def _qrect_tuple(rect):
        return (rect.x(), rect.y(), rect.width(), rect.height())

    @staticmethod
    def _restore_panel_state(panel, state) -> None:
        panel.showNormal()
        if state.get("fullscreen", False):
            panel.showFullScreen()
            QtWidgets.QApplication.processEvents()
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
        console_subwin = getattr(app, "console_subwin", None)
        state = {
            "presentation": "mdi",
            "main": main_state,
            "view_mode": ("tab" if self.captures_tabbed_view() else "subwindow"),
        }
        if console_subwin is not None:
            state["console"] = self._panel_state(console_subwin, panel_order)
        for panel_id, panel in self.panels.items():
            if panel_id == "console":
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
            elif panel_id == "console":
                console_subwin = getattr(app, "console_subwin", None)
                if console_subwin is not None:
                    self._restore_panel_state(console_subwin, panel_state)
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

        app_panels = {
            **{
                panel_id: panel
                for panel_id, panel in self.panels.items()
                if panel_id.startswith("mm/")
            },
        }
        console_subwin = getattr(app, "console_subwin", None)
        if console_subwin is not None:
            app_panels["console"] = console_subwin
        z_ordered = sorted(
            (
                (name, app_panel)
                for name, app_panel in app_panels.items()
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
        subwin._presentation_drag_snapping = True
        subwin.showNormal()
        subwin.setGeometry(*rects[side])
        subwin.raise_()
        QtCore.QTimer.singleShot(
            0,
            lambda: setattr(subwin, "_presentation_drag_snapping", False),
        )

    def _pointer_snap_side(self, subwin) -> Optional[str]:
        mdi_area = self.main_window.mdiArea
        if (
            mdi_area.viewMode() != QtWidgets.QMdiArea.ViewMode.SubWindowView
            or subwin.isMaximized()
            or subwin.isMinimized()
            or subwin.isFullScreen()
        ):
            return None

        area = mdi_area.viewport()
        area_rect = QtCore.QRect(
            area.mapToGlobal(QtCore.QPoint(0, 0)),
            area.size(),
        )
        cursor = QtGui.QCursor.pos()
        if not area_rect.contains(cursor):
            return None

        edge = 24
        if cursor.x() <= area_rect.left() + edge:
            return "left"
        if cursor.x() >= area_rect.right() - edge:
            return "right"
        if cursor.y() <= area_rect.top() + edge:
            return "top"
        if cursor.y() >= area_rect.bottom() - edge:
            return "bottom"
        return None

    def _add_snap_actions(self, subwin) -> None:
        buttons = []
        for text, tip, side in [
            ("\u25c0", "Snap left half", "left"),
            ("\u25b2", "Snap top half", "top"),
            ("\u25bc", "Snap bottom half", "bottom"),
            ("\u25b6", "Snap right half", "right"),
        ]:
            button = QtWidgets.QToolButton(subwin)
            button.setText(text)
            button.setToolTip(tip)
            button.setAutoRaise(True)
            button.setObjectName(f"presentation_snap_{side}")
            button.setFixedSize(18, 18)
            button.setStyleSheet(
                "QToolButton {"
                " color: rgba(128, 128, 128, 160);"
                " border: none;"
                " padding: 0px;"
                "}"
                "QToolButton:hover {"
                " color: palette(window-text);"
                "}"
            )
            button.clicked.connect(partial(self.snap_subwindow, subwin, side))
            buttons.append(button)

        subwin._presentation_snap_buttons = buttons
        subwin._presentation_drag_snapping = False

        def reposition():
            if QtCore.QCoreApplication.closingDown():
                return
            size = 18
            if sys.platform == "darwin":
                x = subwin.width() - 8 - size * len(buttons)
            else:
                x = 72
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

        class _SnapDragFilter(QtCore.QObject):
            def __init__(drag_filter, window):
                super().__init__(window)

            def eventFilter(drag_filter, obj, event):
                if event.type() != QtCore.QEvent.Type.Move:
                    return False
                if subwin._presentation_drag_snapping:
                    subwin._presentation_drag_snapping = False
                    return False

                side = self._pointer_snap_side(subwin)
                if side is None:
                    return False

                self.snap_subwindow(subwin, side)
                return False

        subwin._presentation_drag_filter = _SnapDragFilter(subwin)
        subwin.installEventFilter(subwin._presentation_drag_filter)

        presentation = self
        mdi_area = self.main_window.mdiArea
        subwin._presentation_was_maximized = subwin.isMaximized()

        class _MaximizeToTabFilter(QtCore.QObject):
            def __init__(maximize_filter, window):
                super().__init__(window)

            def eventFilter(maximize_filter, obj, event):
                if event.type() == QtCore.QEvent.Type.WindowStateChange:
                    is_maximized = subwin.isMaximized()
                    was_maximized = subwin._presentation_was_maximized
                    subwin._presentation_was_maximized = is_maximized
                    if (
                        is_maximized
                        and not was_maximized
                        and mdi_area.viewMode()
                        == QtWidgets.QMdiArea.ViewMode.SubWindowView
                    ):
                        QtCore.QTimer.singleShot(0, presentation.set_tab_mode)
                return False

        subwin._presentation_maximize_to_tab_filter = _MaximizeToTabFilter(subwin)
        subwin.installEventFilter(subwin._presentation_maximize_to_tab_filter)
        reposition()

    def setup_ui(self) -> None:
        app = self.app
        self.main_window.mdiArea.setVisible(True)
        self.main_window.mdiArea.setMinimumSize(QtCore.QSize(0, 0))
        self.main_window.quickaccess_scrollArea.setVisible(True)
        splitter = self.main_window.col_splitter
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(8)
        splitter.setCollapsible(0, False)
        splitter.setCollapsible(1, False)
        splitter.setCollapsible(2, False)
        self.main_window.col_splitter.setStretchFactor(0, 0)
        self.main_window.col_splitter.setStretchFactor(1, 0)
        self.main_window.col_splitter.setStretchFactor(2, 1)
        self.main_window.mdiArea.setTabsClosable(False)
        self.main_window.mdiArea.setTabsMovable(True)
        if getattr(app, "console_widget", None) is not None:
            app.console_subwin = self.add_panel(
                "console",
                "Console",
                app.console_widget,
            )
            app.console_subwin.hide()

    def teardown_ui(self) -> None:
        self.remove_menu_actions()

    def install_menu_actions(self) -> None:
        registry = self.app.menu_registry
        window = registry.ensure_menu("window", "View")
        tabbed = (
            self.main_window.mdiArea.viewMode()
            == QtWidgets.QMdiArea.ViewMode.TabbedView
        )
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
            checked=tabbed,
        )
        registry.add_action(
            "window",
            "subwindow_mode",
            "Sub&window Mode",
            callback=lambda _checked=False: self.set_subwindow_mode(),
            shortcut="Alt+W",
            checkable=True,
            checked=not tabbed,
        )
        toggle_action = registry.add_action(
            None,
            "toggle_view_mode",
            "Toggle Tab/Subwindow Mode",
            callback=lambda _checked=False: self.toggle_view_mode(),
            checkable=True,
            checked=tabbed,
        )
        tab_pixmap = QtGui.QPixmap(32, 32)
        tab_pixmap.fill(QtCore.Qt.GlobalColor.transparent)
        painter = QtGui.QPainter(tab_pixmap)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.setPen(QtGui.QPen(QtGui.QColor("#6A6A6A"), 1.5))
        painter.setBrush(QtGui.QColor("#F2F2F2"))
        painter.drawRoundedRect(3, 7, 26, 21, 3, 3)
        painter.setBrush(QtGui.QColor("#FFFFFF"))
        painter.drawRoundedRect(7, 3, 18, 10, 3, 3)
        painter.drawLine(7, 13, 25, 13)
        painter.end()
        toggle_action.setIcon(QtGui.QIcon(tab_pixmap))
        toggle_action.setText("Tab Mode" if tabbed else "Subwindow Mode")
        toggle_action.setToolTip(
            "Switch to Subwindow Mode" if tabbed else "Switch to Tab Mode"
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
            "toggle_view_mode",
            "cascade",
            "tile",
        ):
            registry.remove_action(name)

    def set_tab_mode(self) -> None:
        self.main_window.mdiArea.setViewMode(QtWidgets.QMdiArea.ViewMode.TabbedView)
        mdi_area = self.main_window.mdiArea
        filters = getattr(
            self,
            "_presentation_tab_double_click_filters",
            [],
        )
        installed_ids = getattr(
            self,
            "_presentation_tab_double_click_tab_ids",
            set(),
        )
        self._presentation_tab_double_click_filters = filters
        self._presentation_tab_double_click_tab_ids = installed_ids

        def install_tab_double_click_filter() -> None:
            if QtCore.QCoreApplication.closingDown():
                return
            try:
                tab_bars = mdi_area.findChildren(QtWidgets.QTabBar)
            except RuntimeError:
                return
            for tab_bar in tab_bars:
                tab_bar_id = id(tab_bar)
                if tab_bar_id in installed_ids:
                    continue
                presentation = self

                class _TabDoubleClickFilter(QtCore.QObject):
                    def eventFilter(filter_obj, obj, event):
                        if (
                            mdi_area.viewMode()
                            == QtWidgets.QMdiArea.ViewMode.TabbedView
                            and event.type()
                            == QtCore.QEvent.Type.MouseButtonDblClick
                            and event.button()
                            == QtCore.Qt.MouseButton.LeftButton
                        ):
                            if not getattr(
                                presentation,
                                "_presentation_tab_double_click_pending",
                                False,
                            ):
                                presentation._presentation_tab_double_click_pending = True

                                def switch_to_subwindow() -> None:
                                    presentation._presentation_tab_double_click_pending = False
                                    presentation.set_subwindow_mode()

                                QtCore.QTimer.singleShot(
                                    0,
                                    switch_to_subwindow,
                                )
                            return True
                        return False

                tab_filter = _TabDoubleClickFilter(tab_bar)
                tab_bar.installEventFilter(tab_filter)
                filters.append((tab_bar, tab_filter))
                installed_ids.add(tab_bar_id)

        install_tab_double_click_filter()
        QtCore.QTimer.singleShot(0, install_tab_double_click_filter)
        QtCore.QTimer.singleShot(50, install_tab_double_click_filter)

        if not hasattr(mdi_area, "_presentation_tab_filter_lifecycle"):
            mdi_area.subWindowActivated.connect(
                lambda _subwin: QtCore.QTimer.singleShot(
                    0,
                    install_tab_double_click_filter,
                )
            )
            mdi_area._presentation_tab_filter_lifecycle = True
        registry = getattr(self.app, "menu_registry", None)
        if registry is not None:
            tab_action = registry.actions.get("tab_mode")
            subwindow_action = registry.actions.get("subwindow_mode")
            toggle_action = registry.actions.get("toggle_view_mode")
            if tab_action is not None:
                tab_action.setChecked(True)
            if subwindow_action is not None:
                subwindow_action.setChecked(False)
            if toggle_action is not None:
                toggle_action.setChecked(True)
                toggle_action.setText("Tab Mode")
                toggle_action.setToolTip("Switch to Subwindow Mode")

    def set_subwindow_mode(self) -> None:
        self.main_window.mdiArea.setViewMode(QtWidgets.QMdiArea.ViewMode.SubWindowView)
        registry = getattr(self.app, "menu_registry", None)
        if registry is not None:
            tab_action = registry.actions.get("tab_mode")
            subwindow_action = registry.actions.get("subwindow_mode")
            toggle_action = registry.actions.get("toggle_view_mode")
            if tab_action is not None:
                tab_action.setChecked(False)
            if subwindow_action is not None:
                subwindow_action.setChecked(True)
            if toggle_action is not None:
                toggle_action.setChecked(False)
                toggle_action.setText("Subwindow Mode")
                toggle_action.setToolTip("Switch to Tab Mode")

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
                app.quickbar.setMinimumWidth(0)
                app.quickbar.setMaximumWidth(16777215)
                app.quickbar.setSizePolicy(
                    QtWidgets.QSizePolicy.Policy.Ignored,
                    QtWidgets.QSizePolicy.Policy.Preferred,
                )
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
            QtWidgets.QSizePolicy.Policy.Ignored,
            QtWidgets.QSizePolicy.Policy.Preferred,
        )
        if scroll_area.widget() is not None:
            scroll_area.widget().setSizePolicy(
                QtWidgets.QSizePolicy.Policy.Ignored,
                QtWidgets.QSizePolicy.Policy.Preferred,
            )

        def update_quickaccess_width():
            viewport_width = scroll_area.viewport().width()
            if scroll_area.widget() is not None:
                scroll_area.widget().setFixedWidth(viewport_width)
                scroll_area.widget().setMinimumWidth(0)
                scroll_area.widget().setMaximumWidth(16777215)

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
                if mdi_area.viewMode() != QtWidgets.QMdiArea.ViewMode.SubWindowView:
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
