import tempfile
import json
import logging
import os
import subprocess
import sys
import textwrap
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from qtpy import QtCore, QtGui, QtWidgets
from pyqtgraph.graphicsItems.GradientEditorItem import GradientEditorItem

from ... import BaseApp, BaseMicroscopeApp, HardwareComponent, Measurement
from ... import ini_io
from ...base_app.console_widget import shutdown_console_widget
from ...base_app.state_history import StateHistoryManager
from ...helper_funcs import ConfirmCloseEventEater
from ...presentations import (
    DetachedPresentation,
    MdiPresentation,
    MdiPresentationShell,
    Presentation,
)
from ...tests.unittests.unittest_helpers import close_app_widgets


class ProbeStop(Exception):
    pass


class CoreOnlyProbeApp(BaseMicroscopeApp):
    def initialize_ui(self):
        self.core_widget_attributes = {
            name
            for name, value in vars(self).items()
            if isinstance(value, QtWidgets.QWidget)
        }
        self.core_components = (
            tuple(self.hardware),
            tuple(self.measurements),
        )
        raise ProbeStop


class FigureMeasurement(Measurement):
    name = "figure_measurement"

    def setup(self):
        self.settings.New("value", float, initial=1.0)

    def setup_figure(self):
        self.ui = QtWidgets.QWidget()
        self.figure_phase = self.app._initialization_phase


class FigureHardware(HardwareComponent):
    name = "figure_hardware"

    def setup(self):
        self.settings.New("value", float, initial=1.0)


class SecondFigureMeasurement(FigureMeasurement):
    name = "second_figure_measurement"


class FileUiMeasurement(Measurement):
    name = "file_ui_measurement"
    ui_filename = "does_not_need_to_exist_in_no_ui_mode.ui"


class LifecycleApp(BaseMicroscopeApp):
    phase_events = []

    def initialize_core(self, *args, **kwargs):
        self.phase_events.append("core")
        super().initialize_core(*args, **kwargs)

    def initialize_ui(self):
        self.phase_events.append("ui")
        super().initialize_ui()

    def initialize_components(self):
        self.phase_events.append("components")
        super().initialize_components()

    def setup_ui(self):
        self.setup_ui_saw_components = (
            tuple(self.hardware),
            tuple(self.measurements),
        )

    def setup(self):
        self.measurement = self.add_measurement(FigureMeasurement(self))
        self.phase3_quickbar = QtWidgets.QLabel("phase 3 quickbar")
        self.add_quickbar(self.phase3_quickbar)
        self.add_favorites(("mm/figure_measurement/value",))


class NoUiApp(BaseMicroscopeApp):
    def _setup_qtapp(self, argv):
        self.qt_arguments = list(argv)
        super()._setup_qtapp(argv)

    def initialize_core(self, *args, **kwargs):
        self.component_events = []
        super().initialize_core(*args, **kwargs)
        self.measurement_added.connect(
            lambda component: self.component_events.append(("added", component.name))
        )
        self.measurement_removed.connect(
            lambda component: self.component_events.append(("removed", component.name))
        )

    def setup_ui(self):
        raise AssertionError("setup_ui must not run in no-UI mode")

    def setup(self):
        self.measurement = self.add_measurement(FileUiMeasurement(self))


class MicroscopeInitializationTest(unittest.TestCase):
    def setUp(self):
        self.working_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.working_dir.cleanup)
        LifecycleApp.phase_events = []

    def _build_app(self, app_class=LifecycleApp, **kwargs):
        implementation_file = Path(self.working_dir.name) / "lifecycle_app.py"
        implementation_file.with_suffix(".scopefoundry").write_text(
            json.dumps({"dynamic_components": []}),
            encoding="utf-8",
        )
        argv = []
        if kwargs.pop("no_ui", False):
            argv.append("--no_ui")
        if kwargs.pop("enable_console_argument", False):
            argv.append("--enable_console")
        presentation = kwargs.pop("presentation", None)
        if presentation is not None:
            argv.extend(("--presentation", presentation))
        options = {
            "headless": True,
            "working_dir": self.working_dir.name,
        }
        options.update(kwargs)
        with patch(
            "ScopeFoundry.base_app.base_microscope_app.get_child_file",
            return_value=implementation_file,
        ):
            app = app_class(
                argv,
                **options,
            )
        self.addCleanup(close_app_widgets, app)
        return app

    def test_microscope_app_is_independent_from_base_app(self):
        self.assertTrue(issubclass(BaseMicroscopeApp, QtCore.QObject))
        self.assertFalse(issubclass(BaseMicroscopeApp, BaseApp))

    def test_ui_attribute_is_deprecated_compatibility_alias(self):
        app = self._build_app()

        with self.assertWarnsRegex(
            DeprecationWarning,
            "BaseMicroscopeApp\\.ui is deprecated",
        ):
            main_window = app.ui

        self.assertIs(main_window, app._presentation.main_window)

        with self.assertWarnsRegex(
            DeprecationWarning,
            "Setting BaseMicroscopeApp\\.ui is deprecated",
        ):
            app.ui = main_window

    def test_constructor_runs_phases_in_order(self):
        app = self._build_app()

        self.assertEqual(app.phase_events, ["core", "ui", "components"])
        self.assertEqual(app._initialization_phase, "ready")
        self.assertIsNotNone(app.ui)

    def test_exec_closes_application_after_event_loop_exits(self):
        app = self._build_app()
        qtapp = Mock()
        qtapp.exec_.return_value = 23

        with (
            patch.object(app, "qtapp", qtapp),
            patch.object(app, "close") as close,
        ):
            self.assertEqual(app.exec_(), 23)

        close.assert_called_once_with()

    def test_close_runs_on_close_only_once(self):
        app = self._build_app(NoUiApp, no_ui=True)

        with patch.object(app, "on_close") as on_close:
            app.close()
            app.close()

        on_close.assert_called_once_with()

    def test_restart_does_not_save_snapshot_and_quits_current_application(self):
        app = self._build_app()

        with (
            patch.object(app.state_history, "save_snapshot") as save_snapshot,
            patch.object(QtWidgets.QApplication, "quit") as quit,
        ):
            self.assertTrue(app.restart())

        save_snapshot.assert_not_called()
        quit.assert_called_once_with()

    def test_restart_request_is_once_only(self):
        app = self._build_app()

        with (
            patch.object(app.state_history, "save_snapshot"),
            patch.object(QtWidgets.QApplication, "quit") as quit,
        ):
            self.assertTrue(app.restart())
            self.assertFalse(app.restart())

        quit.assert_called_once_with()

    def test_restart_execve_uses_project_folder_and_module_name(self):
        project_folder = Path(self.working_dir.name) / "project"
        implementation_folder = project_folder / "implementation"
        (project_folder / ".scopefoundry").mkdir(parents=True)
        (project_folder / ".scopefoundry" / "tools.ini").write_text(
            "[ScopeFoundry]\n",
            encoding="utf-8",
        )
        implementation_folder.mkdir(parents=True)
        app = self._build_app(working_dir=str(implementation_folder))
        app.implementation_path = implementation_folder
        app.implementation_file = implementation_folder / "demo_app.py"
        app.configuration_handler.set_project_folder(project_folder)
        app._restart_requested = True
        qtapp = Mock()
        qtapp.exec_.return_value = 0

        with (
            patch.object(app, "qtapp", qtapp),
            patch.object(app, "close") as close,
            patch("ScopeFoundry.base_app.base_microscope_app.os.chdir") as chdir,
            patch(
                "ScopeFoundry.base_app.base_microscope_app.os.execve",
                side_effect=OSError("replace failed"),
            ) as execve,
            patch.object(
                sys,
                "orig_argv",
                [sys.executable, str(app.implementation_file)],
                create=True,
            ),
        ):
            exit_code = app.exec_()

        close.assert_called_once_with()
        chdir.assert_called_once_with(project_folder.resolve())
        self.assertEqual(exit_code, 75)
        argv = execve.call_args.args[1]
        self.assertEqual(argv[:3], [sys.executable, "-m", "implementation.demo_app"])

    def test_restart_action_is_not_registered_in_file_menu(self):
        app = self._build_app()

        self.assertNotIn("restart", app.menu_registry.actions)

    def test_close_dialog_offers_cancel_shutdown_and_restart_labels(self):
        self._build_app()
        eater = ConfirmCloseEventEater(
            func_on_close=Mock(),
            func_on_restart=Mock(),
        )
        event = Mock()
        event.type.return_value = QtCore.QEvent.Close
        cancel_button = QtWidgets.QPushButton("Cancel")

        def add_button(text, role):
            return QtWidgets.QPushButton(text)

        message_box = QtWidgets.QMessageBox
        with (
            patch.object(message_box, "exec_", return_value=0),
            patch.object(message_box, "addButton", side_effect=add_button) as add,
            patch.object(
                message_box,
                "clickedButton",
                return_value=cancel_button,
            ),
        ):
            eater.eventFilter(None, event)

        self.assertEqual(
            [call.args[0] for call in add.call_args_list],
            ["Shut down", "Restart", "Cancel"],
        )
        event.ignore.assert_called_once_with()

    def test_gradient_editor_rejection_without_selected_tick_is_safe(self):
        self._build_app()
        item = GradientEditorItem()

        item.currentColorRejected()

    def test_restart_marker_restores_latest_history_snapshot(self):
        os.environ["SCOPEFOUNDRY_RESTART"] = "1"
        self.addCleanup(os.environ.pop, "SCOPEFOUNDRY_RESTART", None)
        snapshot = ("timestamp", Path(self.working_dir.name) / "snapshot")

        with (
            patch.object(
                StateHistoryManager,
                "entry_paths",
                return_value=[snapshot],
            ),
            patch.object(
                StateHistoryManager,
                "restore_snapshot",
            ) as restore_snapshot,
        ):
            app = self._build_app(no_ui=True)

        restore_snapshot.assert_called_once_with(
            snapshot[1].name,
            restore_window_positions=False,
        )
        self.assertNotIn("SCOPEFOUNDRY_RESTART", os.environ)

    def test_fullscreen_window_is_constrained_to_available_screen(self):
        app = self._build_app()
        available = app._presentation.available_screen_geometry(app.ui)

        geometry = app._presentation.constrained_geometry(
            app.ui,
            [5000, 5000, 5000, 5000],
        )
        x, y, width, height = geometry

        self.assertGreaterEqual(x, available.left())
        self.assertGreaterEqual(y, available.top())
        self.assertLessEqual(x + width, available.right() + 1)
        self.assertLessEqual(y + height, available.bottom() + 1)
        self.assertLessEqual(width, available.width())
        self.assertLessEqual(height, available.height())

        app._presentation._restore_panel_state(
            app.ui,
            {
                "fullscreen": True,
                "geometry": [5000, 5000, 5000, 5000],
            },
        )

        self.assertTrue(app.ui.isFullScreen())
        self.assertLessEqual(app.ui.width(), available.width())
        self.assertLessEqual(app.ui.height(), available.height())

    def test_presentation_defaults_to_mdi(self):
        app = self._build_app()

        self.assertEqual(app.presentation, Presentation.MDI)
        self.assertIsInstance(app._presentation, MdiPresentation)
        self.assertIsInstance(app._presentation.shell, MdiPresentationShell)

    def test_mdi_drag_snapping_uses_button_snap_geometry(self):
        app = self._build_app(presentation="mdi")
        presentation = app._presentation
        presentation.set_subwindow_mode()
        subwin = presentation.add_subwindow(
            QtWidgets.QWidget(),
            "Snap test",
        )
        area = presentation.main_window.mdiArea.viewport()
        area_rect = QtCore.QRect(
            area.mapToGlobal(QtCore.QPoint(0, 0)),
            area.size(),
        )
        cursor_positions = {
            "left": QtCore.QPoint(area_rect.left() + 10, area_rect.center().y()),
            "right": QtCore.QPoint(area_rect.right() - 10, area_rect.center().y()),
            "top": QtCore.QPoint(area_rect.center().x(), area_rect.top() + 10),
            "bottom": QtCore.QPoint(area_rect.center().x(), area_rect.bottom() - 10),
        }
        side_buttons = dict(
            zip(
                ("left", "top", "bottom", "right"),
                subwin._presentation_snap_buttons,
            )
        )
        for side, button in side_buttons.items():
            self.assertEqual(button.objectName(), f"presentation_snap_{side}")
            self.assertFalse(button.text() == "")

        for side, cursor_position in cursor_positions.items():
            with patch.object(
                QtGui.QCursor,
                "pos",
                return_value=cursor_position,
            ):
                self.assertEqual(
                    presentation._pointer_snap_side(subwin),
                    side,
                )

            side_buttons[side].click()
            button_geometry = subwin.geometry()

            subwin.move(QtCore.QPoint(20, 20))
            with patch.object(
                QtGui.QCursor,
                "pos",
                return_value=cursor_position,
            ):
                move_event = QtGui.QMoveEvent(
                    subwin.pos(),
                    QtCore.QPoint(20, 20),
                )
                subwin._presentation_drag_filter.eventFilter(
                    subwin,
                    move_event,
                )

            self.assertEqual(subwin.geometry(), button_geometry)

        presentation.set_subwindow_mode()
        subwin.showMaximized()
        QtWidgets.QApplication.processEvents()
        QtCore.QCoreApplication.processEvents()
        self.assertEqual(
            presentation.main_window.mdiArea.viewMode(),
            QtWidgets.QMdiArea.ViewMode.TabbedView,
        )

        presentation.set_tab_mode()
        for _ in range(100):
            QtWidgets.QApplication.processEvents()
        tab_bars = presentation.main_window.mdiArea.findChildren(
            QtWidgets.QTabBar
        )
        self.assertTrue(tab_bars)
        double_click = QtGui.QMouseEvent(
            QtCore.QEvent.Type.MouseButtonDblClick,
            QtCore.QPointF(10, 10),
            QtCore.Qt.MouseButton.LeftButton,
            QtCore.Qt.MouseButton.LeftButton,
            QtCore.Qt.KeyboardModifier.NoModifier,
        )
        _tab_bar, tab_filter = (
            presentation._presentation_tab_double_click_filters[0]
        )
        tab_filter.eventFilter(
            tab_bars[0],
            double_click,
        )
        QtWidgets.QApplication.processEvents()
        QtCore.QCoreApplication.processEvents()
        self.assertEqual(
            presentation.main_window.mdiArea.viewMode(),
            QtWidgets.QMdiArea.ViewMode.SubWindowView,
        )

        presentation.set_tab_mode()
        tab_bars = presentation.main_window.mdiArea.findChildren(
            QtWidgets.QTabBar
        )
        self.assertTrue(tab_bars)
        tab_filter.eventFilter(tab_bars[0], double_click)
        QtWidgets.QApplication.processEvents()
        QtCore.QCoreApplication.processEvents()
        self.assertEqual(
            presentation.main_window.mdiArea.viewMode(),
            QtWidgets.QMdiArea.ViewMode.SubWindowView,
        )
        self.assertEqual(
            presentation.main_window.mdiArea.viewMode(),
            QtWidgets.QMdiArea.ViewMode.SubWindowView,
        )

    def test_console_is_lazy_by_default_and_flag_enables_startup(self):
        app = self._build_app()

        self.assertFalse(app.enable_console)
        self.assertFalse(hasattr(app, "console_widget"))
        self.assertFalse(hasattr(app, "console_subwin"))

        app._show_console()
        self.assertTrue(app.enable_console)
        self.assertIsNotNone(getattr(app, "console_widget", None))
        self.assertIsNotNone(getattr(app, "console_subwin", None))

        flagged_app = self._build_app(enable_console_argument=True)
        self.assertTrue(flagged_app.enable_console)
        self.assertIsNotNone(getattr(flagged_app, "console_widget", None))

    def test_menu_bar_and_presentation_actions_are_code_created(self):
        app = self._build_app()

        self.assertEqual(app.qtapp.applicationName(), "ScopeFoundry")
        self.assertEqual(app.qtapp.applicationDisplayName(), "ScopeFoundry")

        menu_bar = app.menu_registry.ensure_menu_bar()
        self.assertIsInstance(menu_bar, QtWidgets.QMenuBar)
        self.assertIsNotNone(app.menu_registry.ensure_menu("file", "ScopeFoundry"))
        self.assertIsNotNone(app.menu_registry.ensure_menu("help", "Help"))
        self.assertIsNotNone(app.menu_registry.ensure_menu("window", "View"))
        self.assertEqual(
            app.menu_registry.menus["window"].title(),
            "View",
        )
        self.assertEqual(
            app.menu_registry.menus["file"].title(),
            "ScopeFoundry",
        )
        tools_menu = app.menu_registry.submenus["scopefoundry_tools"]
        self.assertEqual(tools_menu.title(), "ScopeFoundry Tools")
        legacy_menu = app.menu_registry.submenus["legacy"]
        self.assertEqual(legacy_menu.title(), "Legacy")

        action_names = {
            action.objectName()
            for menu in app.menu_registry.menus.values()
            for action in menu.actions()
            if action.objectName()
        }
        self.assertIn("tab_mode", action_names)
        self.assertIn("subwindow_mode", action_names)
        self.assertIn("cascade", action_names)
        self.assertIn("tile", action_names)
        self.assertIn("show_settings", action_names)
        self.assertIn("propose_from_file", action_names)
        self.assertIn("console", action_names)

        file_actions = {
            action.objectName() for action in app.menu_registry.menus["file"].actions()
        }
        window_actions = {
            action.objectName()
            for action in app.menu_registry.menus["window"].actions()
        }
        self.assertIn("show_settings", file_actions)
        show_settings = next(
            action
            for action in app.menu_registry.menus["file"].actions()
            if action.objectName() == "show_settings"
        )
        self.assertEqual(show_settings.text(), "Preferences")
        self.assertEqual(
            show_settings.menuRole(),
            QtGui.QAction.MenuRole.PreferencesRole,
        )
        self.assertIn("propose_from_file", file_actions)
        self.assertIn("console", window_actions)
        tools_actions = {action.objectName() for action in tools_menu.actions()}
        self.assertIn("new_app", tools_actions)
        self.assertNotIn("scopefoundry_tools", tools_actions)
        self.assertNotIn("edit_saved_components", tools_actions)
        legacy_actions = {action.objectName() for action in legacy_menu.actions()}
        self.assertIn("load_ini", legacy_actions)
        self.assertIn("save_ini", legacy_actions)
        self.assertIn("save_window_positions", legacy_actions)
        self.assertIn("load_window_positions", legacy_actions)

        self.assertIn("toggle_view_mode", app.menu_registry.actions)
        self.assertNotIn(
            "toggle_view_mode",
            {
                action.objectName()
                for action in app.menu_registry.menus["window"].actions()
            },
        )

    def test_full_log_uses_existing_cross_platform_file_opener(self):
        app = self._build_app()
        handler = Mock()
        handler.path = str(Path(self.working_dir.name) / "ScopeFoundry.log")
        Path(handler.path).write_text("test log", encoding="utf-8")
        app.log_file_handler = handler

        with patch(
            "ScopeFoundry.presentations.mdi.open_file"
        ) as open_file:
            app._presentation.open_full_log()

        handler.flush.assert_called_once_with()
        open_file.assert_called_once_with(str(Path(handler.path).resolve()))

    def test_full_log_warns_when_file_logging_is_disabled(self):
        app = self._build_app()
        app.log_file_handler = None

        with self.assertLogs(app.log, level="WARNING") as captured:
            app._presentation.open_full_log()

        self.assertIn(
            "Full log file is unavailable --> Enable File Logging",
            "\n".join(captured.output),
        )

    def test_full_log_warns_when_file_does_not_exist(self):
        app = self._build_app()
        handler = Mock()
        handler.path = str(Path(self.working_dir.name) / "missing.log")
        app.log_file_handler = handler

        with self.assertLogs(app.log, level="WARNING") as captured:
            app._presentation.open_full_log()

        self.assertIn(
            "--> Enable File Logging",
            "\n".join(captured.output),
        )

    def test_hardware_connect_status_bar_action_is_registered(self):
        app = self._build_app()
        hardware = app.add_hardware(FigureHardware(app))
        action = app.status_actions["Connect hw/figure_hardware"]

        with patch.object(hardware.connected, "update_value") as update_value:
            action()
            update_value.assert_called_once_with(True)

        app.remove_hardware("figure_hardware")
        self.assertNotIn(
            "Connect hw/figure_hardware",
            app.status_actions,
        )

    def test_measurement_tree_presenter_controls_show_ui_button_visibility(self):
        app = self._build_app()
        app.load_measure_ui(app.measurement)
        manager = app.measurement_tree_presenter.get(app.measurement)

        self.assertIsNotNone(manager)
        self.assertIsNotNone(manager.show_ui_button)
        app.measurement_tree_presenter.set_ui_available(app.measurement, False)
        self.assertTrue(manager.show_ui_button.isHidden())
        app.measurement_tree_presenter.set_ui_available(app.measurement, True)
        self.assertFalse(manager.show_ui_button.isHidden())

    def test_status_bar_buttons_link_view_actions_and_toggle_columns(self):
        app = self._build_app()
        self.assertFalse(hasattr(app, "add_component_button"))
        statusbar = app._presentation.main_window.statusbar
        container = statusbar._presentation_status_bar_buttons
        ipynb_measurement = app.measurements.get("ipynb_analysis")
        if ipynb_measurement is not None:
            ipynb_button = getattr(ipynb_measurement, "button", None)
            self.assertIsNotNone(ipynb_button)
            self.assertEqual(ipynb_button.size().height(), 22)
            self.assertEqual(ipynb_button.size().width(), 22)
        self.assertFalse(
            getattr(app, "console_subwin", None)
            is not None
            and app.console_subwin.isVisible()
        )

        app.log.warning("A complete status-bar message that should remain visible")
        app.show_status_bar_msg("WARNING | Test status", timeout=0)
        connect_action = Mock()
        app.status_actions["Connect hw/figure_hardware"] = connect_action
        app._status_bar_handler.emit(
            logging.LogRecord(
                "ScopeFoundry.Hardware",
                logging.WARNING,
                __file__,
                1,
                "Hardware is disconnected --> Connect hw/figure_hardware",
                (),
                None,
            )
        )
        status_button = app._status_bar_message_label
        self.assertIsInstance(
            status_button,
            QtWidgets.QPushButton,
        )
        self.assertEqual(status_button.text(), "WARNING | Test status")
        self.assertIn(
            '<span style="color:#B26A00;">WARNING</span>', status_button._rich_text
        )
        self.assertEqual(
            status_button.sizePolicy().horizontalPolicy(),
            QtWidgets.QSizePolicy.Policy.Ignored,
        )
        self.assertIn("text-align: left", status_button.styleSheet())
        self.assertEqual(
            status_button.maximumWidth(),
            app._presentation.status_bar_width(),
        )
        app._presentation.show_status_bar_history()
        history_menu = app._presentation._status_bar_history_menu
        self.assertIn(
            "RESET",
            [action.text() for action in history_menu.actions()],
        )
        self.assertIn(
            "FULL LOG",
            [action.text() for action in history_menu.actions()],
        )
        for label in ("RESET", "FULL LOG"):
            item = next(
                action for action in history_menu.actions() if action.text() == label
            )
            self.assertFalse(item.icon().isNull())
        self.assertTrue(
            any(
                "A complete status-bar message that should remain visible"
                in action.text()
                for action in history_menu.actions()
            )
        )
        action_items = [
            action
            for action in history_menu.actions()
            if action.text().startswith("Connect hw/figure_hardware:")
        ]
        self.assertEqual(len(action_items), 1)
        self.assertIn(
            "Hardware is disconnected",
            action_items[0].text(),
        )
        self.assertEqual(
            action_items[0].text().count("Hardware is disconnected"),
            1,
        )
        self.assertFalse(action_items[0].icon().isNull())
        self.assertEqual(
            action_items[0].toolTip(),
            "Run action: Connect hw/figure_hardware",
        )
        action_items[0].trigger()
        connect_action.assert_called_once_with()
        history_menu.close()
        self.assertIsInstance(container, QtWidgets.QWidget)
        for name in (
            "show_favorites",
            "show_tree",
            "toggle_view_mode",
            "show_settings",
            "reload_codes",
        ):
            button = container.findChild(
                QtWidgets.QToolButton,
                f"status_bar_{name}",
            )
            self.assertIsNotNone(button)
            self.assertIs(button.defaultAction(), app.menu_registry.actions[name])

        favorites_button = container.findChild(
            QtWidgets.QToolButton,
            "status_bar_show_favorites",
        )
        tree_button = container.findChild(
            QtWidgets.QToolButton,
            "status_bar_show_tree",
        )
        self.assertFalse(app.menu_registry.actions["show_favorites"].icon().isNull())
        self.assertFalse(app.menu_registry.actions["show_tree"].icon().isNull())
        toggle_button = container.findChild(
            QtWidgets.QToolButton,
            "status_bar_toggle_view_mode",
        )
        self.assertIsNotNone(toggle_button)
        self.assertFalse(app.menu_registry.actions["toggle_view_mode"].icon().isNull())
        self.assertEqual(
            toggle_button.toolButtonStyle(),
            QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly,
        )

        app._presentation.toggle_view_mode()
        self.assertEqual(
            app._presentation.main_window.mdiArea.viewMode(),
            QtWidgets.QMdiArea.ViewMode.SubWindowView,
        )
        self.assertEqual(
            app.menu_registry.actions["toggle_view_mode"].text(),
            "Subwindow Mode",
        )

        favorites = app._presentation.named_widget("quickaccess_scrollArea")
        tree = app._presentation.named_widget("lq_trees_widget")
        favorites_visible = favorites.isVisible()
        tree_visible = tree.isVisible()

        app._presentation.toggle_favorites(not favorites_visible)
        app._presentation.toggle_tree(not tree_visible)

        self.assertEqual(favorites.isVisible(), not favorites_visible)
        self.assertEqual(tree.isVisible(), not tree_visible)
        self.assertEqual(
            app.menu_registry.actions["show_favorites"].isChecked(),
            not favorites_visible,
        )
        self.assertEqual(
            app.menu_registry.actions["show_tree"].isChecked(),
            not tree_visible,
        )

    def test_detached_status_bar_uses_detached_view_action(self):
        app = self._build_app(presentation="detached")

        self.assertIsInstance(app._presentation, DetachedPresentation)
        self.assertFalse(
            getattr(app, "console_subwin", None)
            is not None
            and app.console_subwin.isVisible()
        )
        container = (
            app._presentation.main_window.statusbar._presentation_status_bar_buttons
        )
        button = container.findChild(
            QtWidgets.QToolButton,
            "status_bar_load_all_measurement_uis",
        )
        self.assertIsNotNone(button)
        self.assertIs(
            button.defaultAction(),
            app.menu_registry.actions["load_all_measurement_uis"],
        )
        self.assertIsNone(
            container.findChild(
                QtWidgets.QToolButton,
                "status_bar_tab_mode",
            )
        )

    def test_logging_preference_tab_exists_and_can_be_selected(self):
        app = self._build_app()

        app.show_app_settings("logging")

        preference_labels = [
            app._app_preferences_list.item(row).text()
            for row in range(app._app_preferences_list.count())
        ]
        self.assertIn("Logging", preference_labels)
        logging_row = preference_labels.index("Logging")
        self.assertEqual(app._app_preferences_list.currentRow(), logging_row)
        logging_tab = app._app_preferences_stack.widget(logging_row)
        self.assertIsInstance(logging_tab, QtWidgets.QWidget)
        warning_labels = [
            label.text() for label in logging_tab.findChildren(QtWidgets.QLabel)
        ]
        self.assertIn("Logging might hamper performance.", warning_labels)

    def test_repeated_preference_request_restores_and_raises_window(self):
        app = self._build_app()

        app.show_app_settings()
        widget = app._app_settings_widget
        widget.showMinimized()
        self.assertTrue(widget.isMinimized())

        app.show_app_settings()

        self.assertTrue(widget.isVisible())
        self.assertFalse(widget.isMinimized())

    def test_consol_logging_preferences_update_live_handler(self):
        app = self._build_app()
        root_logger = logging.getLogger()

        app.set_consol_logging_enabled(True)
        handler = app._consol_handler
        self.assertIsNotNone(handler)
        self.assertIn(handler, root_logger.handlers)

        app.set_consol_logging_level("ERROR")
        self.assertEqual(app._consol_handler.level, logging.ERROR)
        self.assertIn(app._consol_handler, root_logger.handlers)

        app.set_consol_logging_enabled(False)
        self.assertIsNone(app._consol_handler)
        self.assertNotIn(handler, root_logger.handlers)

        app.set_consol_logging_enabled(True)
        reenabled = app._consol_handler
        self.assertIsNotNone(reenabled)
        self.assertIn(reenabled, root_logger.handlers)

    def test_detached_presentation_uses_top_level_windows(self):
        app = self._build_app(LifecycleApp, presentation="detached")

        self.assertEqual(app.presentation, Presentation.DETACHED)
        self.assertIs(app.measurement.subwin, app.measurement.ui)

    def test_legacy_mdi_keyword_is_rejected(self):
        implementation_file = Path(self.working_dir.name) / "legacy_mdi_app.py"
        with patch(
            "ScopeFoundry.base_app.base_microscope_app.get_child_file",
            return_value=implementation_file,
        ):
            with self.assertRaisesRegex(
                TypeError,
                "mdi.*not a constructor option",
            ):
                LifecycleApp(
                    [],
                    mdi=False,
                    headless=True,
                    working_dir=self.working_dir.name,
                )

    def test_legacy_mdi_false_selects_detached_presentation(self):
        class LegacyPresentationApp(LifecycleApp):
            mdi = False

        implementation_file = Path(self.working_dir.name) / "legacy_class_app.py"
        with patch(
            "ScopeFoundry.base_app.base_microscope_app.get_child_file",
            return_value=implementation_file,
        ):
            app = LegacyPresentationApp(
                [],
                headless=True,
                working_dir=self.working_dir.name,
            )

        self.addCleanup(close_app_widgets, app)
        self.assertEqual(app.presentation, Presentation.DETACHED)

    def test_legacy_mdi_true_selects_mdi_presentation(self):
        class LegacyPresentationApp(LifecycleApp):
            mdi = True

        implementation_file = Path(self.working_dir.name) / "legacy_true_app.py"
        with patch(
            "ScopeFoundry.base_app.base_microscope_app.get_child_file",
            return_value=implementation_file,
        ):
            app = LegacyPresentationApp(
                ["--presentation", "detached"],
                headless=True,
                working_dir=self.working_dir.name,
            )

        self.addCleanup(close_app_widgets, app)
        self.assertEqual(app.presentation, Presentation.MDI)

    def test_presentation_cli_argument_is_removed_before_qt_setup(self):
        implementation_file = Path(self.working_dir.name) / "cli_layout_app.py"
        with patch(
            "ScopeFoundry.base_app.base_microscope_app.get_child_file",
            return_value=implementation_file,
        ):
            app = LifecycleApp(
                ["--presentation", "detached"],
                headless=True,
                working_dir=self.working_dir.name,
            )

        self.addCleanup(close_app_widgets, app)
        self.assertEqual(app.presentation, Presentation.DETACHED)

    def test_constructor_presentation_is_rejected(self):
        implementation_file = Path(self.working_dir.name) / "constructor_app.py"
        with patch(
            "ScopeFoundry.base_app.base_microscope_app.get_child_file",
            return_value=implementation_file,
        ):
            with self.assertRaisesRegex(
                TypeError,
                "presentation.*not a constructor option",
            ):
                LifecycleApp(
                    [],
                    presentation="mdi",
                    headless=True,
                    working_dir=self.working_dir.name,
                )

    def test_shutdown_console_stops_owned_kernel(self):
        app = object()
        client = Mock()
        manager = Mock()
        manager.kernel = SimpleNamespace(
            shell=SimpleNamespace(user_ns={"app": app, "other": 1})
        )
        widget = SimpleNamespace(
            kernel_client=client,
            kernel_manager=manager,
            _scopefoundry_owns_kernel=True,
        )

        shutdown_console_widget(widget)

        client.stop_channels.assert_called_once_with()
        manager.shutdown_kernel.assert_called_once_with()
        self.assertNotIn("app", manager.kernel.shell.user_ns)
        self.assertIn("other", manager.kernel.shell.user_ns)
        self.assertIsNone(widget.kernel_client)
        self.assertIsNone(widget.kernel_manager)

    def test_shutdown_console_preserves_external_kernel(self):
        client = Mock()
        manager = Mock()
        widget = SimpleNamespace(
            kernel_client=client,
            kernel_manager=manager,
            _scopefoundry_owns_kernel=False,
        )

        shutdown_console_widget(widget)

        client.stop_channels.assert_called_once_with()
        manager.shutdown_kernel.assert_not_called()

    def test_window_close_exits_without_native_crash(self):
        script = textwrap.dedent("""
            import faulthandler
            import sys
            import tempfile
            from pathlib import Path
            from unittest.mock import patch

            faulthandler.enable()

            from qtpy import QtCore, QtWidgets

            from ScopeFoundry import BaseMicroscopeApp


            class CloseProbeApp(BaseMicroscopeApp):
                name = "close probe"

                def setup(self):
                    pass


            with tempfile.TemporaryDirectory() as working_dir:
                implementation_file = Path(working_dir) / "close_probe_app.py"
                with patch(
                    "ScopeFoundry.base_app.base_microscope_app.get_child_file",
                    return_value=implementation_file,
                ):
                    app = CloseProbeApp(
                        [],
                        working_dir=working_dir,
                        confirm_close=True,
                        enable_console=False,
                    )

                QtCore.QTimer.singleShot(100, app._presentation.main_window.close)
                buttons = {}

                def add_button(text, role):
                    button = QtWidgets.QPushButton(text)
                    buttons[text] = button
                    return button

                with (
                    patch.object(QtWidgets.QMessageBox, "exec_", return_value=0),
                    patch.object(
                        QtWidgets.QMessageBox,
                        "addButton",
                        side_effect=add_button,
                    ),
                    patch.object(
                        QtWidgets.QMessageBox,
                        "clickedButton",
                        side_effect=lambda: buttons["Shut down"],
                    ),
                ):
                    sys.exit(app.exec_())
            """)
        env = os.environ.copy()
        env["QT_QPA_PLATFORM"] = "offscreen"
        result = subprocess.run(
            [sys.executable, "-c", script],
            capture_output=True,
            env=env,
            text=True,
            timeout=30,
        )

        self.assertEqual(
            result.returncode,
            0,
            f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}",
        )

    def test_core_phase_has_no_widgets_or_components(self):
        implementation_file = Path(self.working_dir.name) / "core_only_app.py"
        with patch(
            "ScopeFoundry.base_app.base_microscope_app.get_child_file",
            return_value=implementation_file,
        ):
            app = CoreOnlyProbeApp.__new__(CoreOnlyProbeApp)
            with self.assertRaises(ProbeStop):
                app.__init__(
                    [],
                    headless=True,
                    working_dir=self.working_dir.name,
                )

        self.addCleanup(close_app_widgets, app)
        self.assertEqual(app.core_widget_attributes, set())
        self.assertEqual(app.core_components, ((), ()))
        self.assertIsNotNone(app.dynamic_components)
        self.assertEqual(app._initialization_phase, "core")

    def test_phase_methods_reject_repeated_and_out_of_order_calls(self):
        app = self._build_app()
        for method in (
            app.initialize_core,
            app.initialize_ui,
            app.initialize_components,
        ):
            with self.assertRaisesRegex(RuntimeError, "Cannot initialize"):
                method()

        out_of_order = BaseMicroscopeApp.__new__(BaseMicroscopeApp)
        QtCore.QObject.__init__(out_of_order)
        out_of_order._initialization_phase = "not_started"
        with self.assertRaisesRegex(RuntimeError, "expected 'core'"):
            out_of_order.initialize_ui()

    def test_component_setup_runs_after_ui_and_populates_tree_and_figure(self):
        app = self._build_app()

        self.assertEqual(
            app.setup_ui_saw_components,
            ((), ("figure_measurement",)),
        )
        tree_components = [
            app.mm_tree.topLevelItem(index).obj
            for index in range(app.mm_tree.topLevelItemCount())
        ]
        self.assertIn(app.measurement, tree_components)
        self.assertIn(app.measurement.name, app._loaded_measure_uis)
        self.assertIsNotNone(app.measurement.subwin)
        self.assertEqual(app.measurement.figure_phase, "components_in_progress")
        self.assertTrue(app.favorites_widget.has_items())
        self.assertIs(app.quickbar, app.phase3_quickbar)

    def test_measurement_tree_follows_collection_order(self):
        app = self._build_app()

        second = app.add_measurement(SecondFigureMeasurement(app))

        tree_names = [
            app.mm_tree.topLevelItem(index).text(0)
            for index in range(app.mm_tree.topLevelItemCount())
        ]
        self.assertEqual(
            tree_names,
            [app.measurement.name, second.name],
        )

    def test_component_removal_signal_cleans_ui_registration(self):
        app = self._build_app()
        name = app.measurement.name

        app.remove_measurement(name)

        remaining = [
            app.mm_tree.topLevelItem(index).obj
            for index in range(app.mm_tree.topLevelItemCount())
        ]
        self.assertNotIn(app.measurement, remaining)
        self.assertNotIn(name, app._loaded_measure_uis)

    def test_component_reload_rebuilds_tree_item_widgets_in_place(self):
        app = self._build_app()
        old_measurement = app.measurement
        old_index = next(
            index
            for index in range(app.mm_tree.topLevelItemCount())
            if app.mm_tree.topLevelItem(index).obj is old_measurement
        )
        old_measurement.settings["value"] = 42

        with patch(
            "ScopeFoundry.base_app.component_picker.recompile_class",
            return_value=type(old_measurement),
        ):
            with patch(
                "ScopeFoundry.base_app.component_picker.stop",
                return_value=False,
            ):
                replacement = app.reload_measurement(old_measurement.name)

        self.assertIsNot(replacement, old_measurement)
        self.assertEqual(replacement.settings["value"], 42)
        replacement_index = next(
            index
            for index in range(app.mm_tree.topLevelItemCount())
            if app.mm_tree.topLevelItem(index).obj is replacement
        )
        self.assertEqual(replacement_index, old_index)
        header = app.mm_tree.topLevelItem(replacement_index)
        self.assertGreater(header.childCount(), 0)
        self.assertIsNotNone(app.mm_tree.itemWidget(header, 1))
        for index in range(header.childCount()):
            self.assertIsNotNone(
                app.mm_tree.itemWidget(header.child(index), 1),
                header.child(index).text(0),
            )

    def test_component_reload_restores_old_component_and_ui_on_add_failure(self):
        app = self._build_app()
        old_measurement = app.measurement
        original_add = app.add_measurement

        def fail_replacement(measure, *args, **kwargs):
            if measure is not old_measurement:
                raise RuntimeError("replacement failed")
            return original_add(measure, *args, **kwargs)

        with patch(
            "ScopeFoundry.base_app.component_picker.recompile_class",
            return_value=type(old_measurement),
        ):
            with patch.object(app, "add_measurement", side_effect=fail_replacement):
                with self.assertRaisesRegex(RuntimeError, "old component restored"):
                    app.reload_measurement(old_measurement.name)

        self.assertIs(app.measurements[old_measurement.name], old_measurement)
        header = next(
            app.mm_tree.topLevelItem(index)
            for index in range(app.mm_tree.topLevelItemCount())
            if app.mm_tree.topLevelItem(index).obj is old_measurement
        )
        self.assertGreater(header.childCount(), 0)
        for index in range(header.childCount()):
            self.assertIsNotNone(app.mm_tree.itemWidget(header.child(index), 1))

    def test_hardware_reload_rebuilds_header_widget(self):
        app = self._build_app()
        old_hardware = app.add_hardware(FigureHardware(app))

        with patch(
            "ScopeFoundry.base_app.component_picker.recompile_class",
            return_value=type(old_hardware),
        ):
            replacement = app.reload_hardware(old_hardware.name)

        header = next(
            app.hw_tree.topLevelItem(index)
            for index in range(app.hw_tree.topLevelItemCount())
            if app.hw_tree.topLevelItem(index).obj is replacement
        )
        header_widget = app.hw_tree.itemWidget(header, 1)
        self.assertIsNotNone(header_widget)
        self.assertTrue(
            header_widget.findChildren(QtWidgets.QCheckBox),
            "Reloaded hardware header is missing its connect checkbox",
        )

        app.remove_hardware(replacement.name)

    def test_core_settings_receive_ui_actions_during_ui_phase(self):
        app = self._build_app()
        sample = app.settings.get_lq("sample")
        action_names = [action[-2] for action in sample.actions if len(action) >= 2]

        self.assertIn("add to favorites", action_names)
        self.assertIn("Save current value to profile...", action_names)
        self.assertIn("Remove saved value from profile...", action_names)
        self.assertIn(
            app._save_ui_lq_change_snapshot,
            sample.ui_listeners,
        )

    def test_no_ui_flag_skips_phase_two_and_component_ui(self):
        app = self._build_app(NoUiApp, no_ui=True)
        self.assertTrue(app.no_ui)
        self.assertEqual(app._initialization_phase, "ready")
        self.assertFalse(hasattr(app, "_presentation"))
        self.assertNotIn("--no_ui", app.qt_arguments)
        self.assertFalse(hasattr(app, "ui"))
        self.assertFalse(hasattr(app, "mm_tree"))
        self.assertFalse(hasattr(app, "profile_ui"))
        self.assertFalse(hasattr(app.measurement, "ui"))
        self.assertEqual(app.measurement.subwin, None)
        self.assertEqual(
            [
                (name, value)
                for name, value in vars(app).items()
                if isinstance(value, QtWidgets.QWidget)
            ],
            [],
        )

    def test_no_ui_component_signals_and_ui_api_warning(self):
        app = self._build_app(NoUiApp, no_ui=True)
        self.assertIn(
            ("added", "file_ui_measurement"),
            app.component_events,
        )
        with self.assertWarnsRegex(RuntimeWarning, "quickbar"):
            self.assertIsNone(app.add_quickbar(None))
        app.remove_measurement("file_ui_measurement")
        self.assertEqual(
            app.component_events[-1],
            ("removed", "file_ui_measurement"),
        )

    def test_no_ui_class_attribute_selects_ui_less_startup(self):
        class NoUiAttributeApp(NoUiApp):
            no_ui = True

        implementation_file = Path(self.working_dir.name) / "no_ui_class_app.py"
        with patch(
            "ScopeFoundry.base_app.base_microscope_app.get_child_file",
            return_value=implementation_file,
        ):
            app = NoUiAttributeApp(
                [],
                headless=True,
                working_dir=self.working_dir.name,
            )

        self.addCleanup(close_app_widgets, app)
        self.assertTrue(app.no_ui)
        self.assertFalse(hasattr(app, "ui"))

    def test_no_ui_constructor_keyword_is_rejected(self):
        implementation_file = Path(self.working_dir.name) / "override_app.py"
        with patch(
            "ScopeFoundry.base_app.base_microscope_app.get_child_file",
            return_value=implementation_file,
        ):
            with self.assertRaisesRegex(
                TypeError,
                "no_ui.*not a constructor option",
            ):
                LifecycleApp(
                    ["--no_ui"],
                    no_ui=False,
                    headless=True,
                    working_dir=self.working_dir.name,
                )

    def test_no_ui_argv_is_removed_before_qt_setup(self):
        implementation_file = Path(self.working_dir.name) / "flag_app.py"
        with patch(
            "ScopeFoundry.base_app.base_microscope_app.get_child_file",
            return_value=implementation_file,
        ):
            app = NoUiApp(
                ["--no_ui"],
                working_dir=self.working_dir.name,
            )
        self.addCleanup(close_app_widgets, app)
        self.assertEqual(app.qt_arguments, [])

    def test_no_ui_loads_startup_profile_settings_without_positions(self):
        implementation_file = Path(self.working_dir.name) / "profile_no_ui.py"
        profiles_dir = self.working_dir.name
        profile = Path(profiles_dir) / "profile_no_ui_profiles" / "saved"
        profile.mkdir(parents=True)
        ini_io.save_settings(profile / "settings.ini", {"app/sample": "persisted"})
        (profile / "window_positions.json").write_text(
            json.dumps({"main": {"geometry": [1, 2, 3, 4]}}),
            encoding="utf-8",
        )
        implementation_file.with_suffix(".scopefoundry").write_text(
            json.dumps({"startup_profile": "saved"}),
            encoding="utf-8",
        )
        with patch(
            "ScopeFoundry.base_app.base_microscope_app.get_child_file",
            return_value=implementation_file,
        ):
            app = NoUiApp(
                ["--no_ui"],
                working_dir=self.working_dir.name,
            )
        self.addCleanup(close_app_widgets, app)
        self.assertEqual(app.settings["sample"], "persisted")
        self.assertFalse(hasattr(app, "ui"))

    def test_no_ui_migrates_one_legacy_settings_file_without_dialog(self):
        implementation_file = Path(self.working_dir.name) / "legacy_no_ui.py"
        ini_io.save_settings(
            implementation_file.with_name("legacy.ini"),
            {"app/sample": "migrated"},
        )
        with patch(
            "ScopeFoundry.base_app.base_microscope_app.get_child_file",
            return_value=implementation_file,
        ):
            app = NoUiApp(
                ["--no_ui"],
                working_dir=self.working_dir.name,
            )
        self.addCleanup(close_app_widgets, app)

        self.assertEqual(app.settings["sample"], "migrated")
        positions = (
            app.working_dir
            / "legacy_no_ui_profiles"
            / "start_up"
            / "window_positions.json"
        )
        self.assertEqual(json.loads(positions.read_text(encoding="utf-8")), {})

    def test_no_ui_uses_empty_profile_for_ambiguous_legacy_settings(self):
        implementation_file = Path(self.working_dir.name) / "ambiguous_no_ui.py"
        for name, value in (("one.ini", "one"), ("two.ini", "two")):
            ini_io.save_settings(
                implementation_file.with_name(name),
                {"app/sample": value},
            )
        with (
            patch(
                "ScopeFoundry.base_app.base_microscope_app.get_child_file",
                return_value=implementation_file,
            ),
            self.assertLogs(level="WARNING") as captured,
        ):
            app = NoUiApp(
                ["--no_ui"],
                working_dir=self.working_dir.name,
            )
        self.addCleanup(close_app_widgets, app)

        self.assertEqual(app.settings["sample"], "")
        self.assertTrue(
            any(
                "Multiple legacy startup Settings" in message
                for message in captured.output
            )
        )

    def test_no_ui_state_history_and_settings_report_do_not_use_widgets(self):
        app = self._build_app(NoUiApp, no_ui=True)
        settings_file = Path(self.working_dir.name) / "values.ini"
        ini_io.save_settings(settings_file, {"app/sample": "loaded"})

        with self.assertWarnsRegex(RuntimeWarning, "Settings load report"):
            app.settings_load_ini(settings_file)
        self.assertEqual(app.settings["sample"], "loaded")

        snapshot = app.state_history.save_snapshot("no-ui test")
        self.assertIsNotNone(snapshot)
        self.assertEqual(
            json.loads(
                (snapshot / "window_positions.json").read_text(encoding="utf-8")
            ),
            {},
        )


if __name__ == "__main__":
    unittest.main()
