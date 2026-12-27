import html
from pathlib import Path

from qtpy import QtCore, QtGui, QtWidgets

from ..helper_funcs import open_file
from ..helper_funcs import load_qt_ui_file
from ..base_app.console_widget import new_console_widget
from ..helper_funcs import get_scopefoundry_version
from ..helper_funcs import confirm_on_close
from ..dynamical_widgets import new_favorites_widget
from ..dynamical_widgets import (
    new_tree_widget,
    new_widget,
    SearchField,
)


class RichTextStatusBarButton(QtWidgets.QPushButton):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._rich_text = ""

    def set_rich_text(self, rich_text: str) -> None:
        self._rich_text = rich_text
        document = QtGui.QTextDocument()
        document.setHtml(rich_text)
        self.setText(document.toPlainText())
        self.update()

    def paintEvent(self, event) -> None:
        if not self._rich_text:
            super().paintEvent(event)
            return

        option = QtWidgets.QStyleOptionButton()
        self.initStyleOption(option)
        option.text = ""

        painter = QtWidgets.QStylePainter(self)
        painter.drawControl(QtWidgets.QStyle.ControlElement.CE_PushButton, option)

        document = QtGui.QTextDocument()
        document.setHtml(self._rich_text)
        rect = self.contentsRect().adjusted(4, 0, -4, 0)
        document.setTextWidth(max(1, rect.width()))
        painter.save()
        document_height = document.size().height()
        vertical_offset = max(0, (rect.height() - document_height) / 2)
        painter.translate(rect.left(), rect.top() + vertical_offset)
        document.drawContents(painter)
        painter.restore()


class ScreenConstraintFilter(QtCore.QObject):
    def eventFilter(self, obj, event):
        if (
            event.type()
            in (
                QtCore.QEvent.Type.Resize,
                QtCore.QEvent.Type.Move,
                QtCore.QEvent.Type.Show,
                QtCore.QEvent.Type.WindowStateChange,
            )
            and obj.isFullScreen()
        ):
            PresentationShell.constrain_fullscreen_to_screen(obj)
        return False


class PresentationShell:
    """Qt implementation of the application-wide Presentation Shell."""

    def __init__(self, app):
        self.app = app
        self.main_window = None

    def setup_main_window(self) -> None:
        if self.main_window is not None:
            return
        ui_filename = getattr(self.app, "ui_filename", None)
        if ui_filename is None:
            ui_filename = (
                Path(__file__).resolve().parent.parent
                / "base_app"
                / "base_microscope_app_mdi.ui"
            )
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
        app.setup_ui()
        app._register_operation_shortcuts()
        app._post_setup_ui_quickaccess()
        self.setup_logo()
        app._add_docs_to_help_menu()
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
            button.setStyleSheet(
                "QPushButton { text-align: left; padding-left: 4px; }"
            )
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

    def _populate_status_bar_history(self, menu) -> None:
        menu.clear()
        handler = getattr(self.app, "_status_bar_handler", None)
        if handler is not None:
            for entry in handler.history:
                count = f" (x{entry['count']})" if entry["count"] > 1 else ""
                text = (
                    f"{html.escape(entry['timestamp'])} | "
                    f"<b>{html.escape(entry['level'])}</b> | "
                    f"{html.escape(entry['logger'])}: "
                    f"{html.escape(entry['message'])}{html.escape(count)}"
                )
                row = QtWidgets.QWidget(menu)
                layout = QtWidgets.QHBoxLayout(row)
                layout.setContentsMargins(8, 4, 8, 4)
                label = QtWidgets.QLabel(text, row)
                label.setTextFormat(QtCore.Qt.TextFormat.RichText)
                label.setTextInteractionFlags(
                    QtCore.Qt.TextInteractionFlag.TextSelectableByMouse
                )
                label.setWordWrap(True)
                label.setMinimumWidth(360)
                label.setMaximumWidth(900)
                layout.addWidget(label)
                row_action = QtWidgets.QWidgetAction(menu)
                row_action.setDefaultWidget(row)
                menu.addAction(row_action)
        menu.addSeparator()
        full_log_action = menu.addAction("FULL LOG")
        full_log_action.triggered.connect(
            lambda _checked=False: self.open_full_log()
        )
        reset_action = menu.addAction("RESET")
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
            if getattr(statusbar, "_presentation_status_bar_resize_filter", None) is None:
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
        container = getattr(
            statusbar,
            "_presentation_status_bar_buttons",
            None,
        ) if statusbar is not None else None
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
        favorites_action.setIcon(
            QtGui.QIcon(str(self.app.icons_path / "favorite.png"))
        )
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
                button.setToolButtonStyle(
                    QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly
                )
                button.setFixedSize(22, 22)
            elif name == "show_tree":
                button.setToolButtonStyle(
                    QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly
                )
                button.setFixedSize(22, 22)
            elif name == "toggle_view_mode":
                button.setToolButtonStyle(
                    QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly
                )
                button.setFixedSize(22, 22)
            elif name in ("show_settings", "reload_codes"):
                button.setToolButtonStyle(
                    QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly
                )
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
            console_button.clicked.connect(app.console_widget.show)
            console_button.clicked.connect(app.console_widget.activateWindow)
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
        app.add_component_button = QtWidgets.QPushButton("Add or remove components...")
        app.add_component_button.clicked.connect(
            lambda _checked=False: app.show_app_settings("components")
        )
        self.add_to_tree_column(app.add_component_button)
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
        if not app.enable_console:
            app.console_widget = QtWidgets.QWidget()
            app.console_widget.setWindowIcon(
                QtGui.QIcon(str(app.icons_path / "console_logo.png"))
            )
            return app.console_widget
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
            performance_warning = QtWidgets.QLabel(
                "Logging might hamper performance."
            )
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
                app.configuration_handler.get_config_value(
                    "file_logging_enabled", True
                )
            )
            file_enabled.toggled.connect(app.set_file_logging_enabled)
            file_logging_layout.addRow("Enabled", file_enabled)
            file_level = QtWidgets.QComboBox()
            file_level.addItems(("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"))
            file_level.setCurrentText(
                app.configuration_handler.get_config_value(
                    "file_logging_level", "INFO"
                )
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
        app._app_settings_widget.show()
