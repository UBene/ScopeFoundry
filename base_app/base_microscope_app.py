import datetime
import inspect
import json
import logging
import subprocess
import sys
import time
import warnings

from collections import OrderedDict
from functools import partial
from pathlib import Path
from typing import Any, Dict, List, Optional, Protocol, Tuple
from qtpy import QtCore, QtGui, QtWidgets

from .auto_color import auto_color
from .console_widget import new_console_widget, shutdown_console_widget
from .logging_widget import LoggingWidget
from .base_app import EventFilter, WRITE_RES, get_missing_component
from .configuration_handler import ConfigurationHandler
from .profile_manager import ProfileManager
from .profile_ui import ProfileUI
from .state_history import StateHistoryManager
from .state_history_ui import StateHistoryUI

from .base_microscope_app_mdi import Ui_MainWindow
from .logging_handlers import HtmlHandler, StatusBarHandler, new_log_file_handler
from .show_io_report_dialog import show_io_report_dialog


from .. import h5_io, ini_io
from ..dynamical_widgets import (
    new_favorites_widget,
    new_tree_widget,
    new_widget,
    SearchField,
)
from ..component_collection import ComponentCollection
from ..helper_funcs import (
    confirm_on_close,
    find_matches,
    get_scopefoundry_version,
    ignore_on_close,
    itemize_launchers,
    load_qt_ui_file,
    sibling_path,
    get_child_file,
    init_docs_path,
    get_logger_from_class,
)

from ..logged_quantity import LoggedQuantity, LQCollection
from ..operations import Operation, Operations


class ComponentAlreadyExistsError(ValueError):
    """A hardware component or measurement conflicts with an existing entry."""


class MeasurementProtocol(Protocol):
    name: str
    settings: LQCollection
    operations: Operations
    ui: QtWidgets.QWidget
    subwin: QtWidgets.QMdiSubWindow
    activation: LoggedQuantity
    show_btn: QtWidgets.QPushButton

    def setup_figure(self): ...
    def setup(self): ...
    def show_ui(self): ...


class HardwareProtocol(Protocol):
    name: str
    settings: LQCollection
    operations: Operations
    connected: LoggedQuantity

    def connect(self): ...
    def disconnect(self): ...


class BaseMicroscopeApp(QtCore.QObject):
    """Application lifecycle supporting normal and UI-less startup."""

    name = "ScopeFoundry"
    mdi = True
    colorize_components = False

    hardware_added = QtCore.Signal(object)
    hardware_removed = QtCore.Signal(object)
    measurement_added = QtCore.Signal(object)
    measurement_removed = QtCore.Signal(object)

    def __init__(self, argv: Optional[List[str]] = None, **kwargs: Any) -> None:
        """Initialize from argv, recognizing ``--no-ui`` or ``no_ui=True``."""
        super().__init__()
        argv = list(argv or ())
        argv_no_ui = "--no-ui" in argv
        argv = [argument for argument in argv if argument != "--no-ui"]
        self.no_ui = bool(kwargs.pop("no_ui", argv_no_ui))
        self._close_prepared = False
        self._cleanup_started = False
        self._initialization_phase = "not_started"
        self.initialize_core(argv, **kwargs)
        if not self.no_ui:
            self.initialize_ui()
        self.initialize_components()

    def _enter_initialization_phase(
        self, name: str, expected: str, in_progress: str
    ) -> None:
        if self._initialization_phase != expected:
            raise RuntimeError(
                f"Cannot initialize {name} while lifecycle phase is "
                f"{self._initialization_phase!r}; expected {expected!r}"
            )
        self._initialization_phase = in_progress

    def initialize_core(self, argv: Optional[List[str]] = None, **kwargs: Any) -> None:
        """Build the widget-free application core."""
        argv = list(argv or ())
        self._enter_initialization_phase("core", "not_started", "core_in_progress")
        try:
            self.icons_path = Path(__file__).parent / "icons"
            headless = kwargs.get("headless", False)
            self.enable_console = (
                False if headless else kwargs.get("enable_console", True)
            )
            self.enable_html_handler = (
                False
                if headless
                else kwargs.get(
                    "enable_html_handler",
                    kwargs.get("enable_html_logging", True),
                )
            )
            self._html_handler = None
            self._html_log_handler = None
            self._setup_qtapp(argv)
            self.q_object = QtCore.QObject()
            self._setup_logging_core()

            self._subtree_managers_ = []
            self._widgets_managers_ = []
            self._setting_paths = {}
            self.operations = Operations(path="app")
            self.event_filter = EventFilter(self.qtapp)
            self.settings = LQCollection(path="app", event_filter=self.event_filter)
            self.settings.New(
                "wheel manipulation",
                dtype=bool,
                initial=True,
                description="Allows the mouse wheel to manipulate the values of settings.",
            )
            self.event_filter.install_settings(self.settings)
            self.add_lq_collection_to_settings_path(self.settings)

            self.settings_icon_path = self.icons_path / "settings_logo.png"
            confirm_close = kwargs.get("confirm_close")
            if headless or self.no_ui:
                confirm_close = False
            elif confirm_close is None:
                confirm_close = self.qtapp.platformName() != "offscreen"
            self._confirm_close = bool(confirm_close)

            self.implementation_file = get_child_file(self)
            self.implementation_path = self.implementation_file.parent
            working_dir = kwargs.get("working_dir")
            self.working_dir = (
                Path(working_dir).expanduser().resolve()
                if working_dir is not None
                else self.implementation_path
            )
            self.working_dir.mkdir(parents=True, exist_ok=True)
            self.docs_path = self.working_dir / "docs"
            self.microscope_config_path = (
                self.implementation_path
                / f"{self.implementation_file.stem}.scopefoundry"
            )

            self.configuration_handler = ConfigurationHandler(self)
            from ..recommendations import RecommendationEngine

            try:
                associated_project_folder = (
                    self.configuration_handler.get_project_folder()
                )
            except (OSError, ValueError):
                associated_project_folder = None
            self.recommendation_engine = RecommendationEngine(
                project_folder=associated_project_folder,
                implementation_path=self.implementation_path,
                application_config_path=self.microscope_config_path,
                application_entry_path=self.implementation_file,
                application_name=self.name,
            )
            self._setup_log_file_handler()
            self._setup_settings_operations(**kwargs)

            self.hardware: Dict[str, HardwareProtocol] = ComponentCollection()
            self.measurements: Dict[str, MeasurementProtocol] = ComponentCollection()
            self.profile_manager = ProfileManager(
                self,
                self.working_dir / (self.implementation_file.stem + "_profiles"),
            )
            from .component_picker import DynamicComponents

            self.dynamic_components = DynamicComponents(self)
            history_dir = self.profile_manager.store.profiles_dir / "history"
            self.state_history = StateHistoryManager(self, history_dir)
            self.logo_path = str(self.icons_path / "scopefoundry_logo2B_1024.png")
            self.quickbar = None
        except Exception:
            self._initialization_phase = "failed"
            raise
        self._initialization_phase = "core"

    def initialize_ui(self) -> None:
        """Build the UI after the core and before components are created."""
        if getattr(self, "no_ui", False):
            raise RuntimeError("Cannot initialize UI for an Application in no-UI mode")
        self._enter_initialization_phase("ui", "core", "ui_in_progress")
        try:
            self.setup_console_widget()
            self._setup_logging_ui()
            self.favorites_widget = new_favorites_widget(self)
            self.favorites_widget.main_widget.setMaximumWidth(300)

            from .recommendations_ui import RecommendationsUI

            self.recommendations_ui = RecommendationsUI(self)
            self.profile_ui = ProfileUI(self, self.profile_manager)
            history_dir = self.profile_manager.store.profiles_dir / "history"
            self.state_history_ui = StateHistoryUI(
                self,
                history_dir,
                manager=self.state_history,
            )
            self.profile_ui.history = self.state_history_ui
            self._install_deferred_setting_ui_actions()

            self._setup_ui_base()
            self.recommendations_ui.application.refresh_lightweight()
            self.recommendations_ui.start_update_probe()
            self._setup_ui_buttons()
            self._setup_ui_tree_column()
            self._connect_component_ui_signals()
            if self.mdi:
                self._setup_ui_mdi_area()
            self._setup_ui_menu_bar()
            self.setup_ui()
            self._register_operation_shortcuts()
            self._post_setup_ui_quickaccess()
            self._setup_ui_logo()
            self._add_docs_to_help_menu()
        except Exception:
            self._initialization_phase = "failed"
            raise
        self._initialization_phase = "ui"

    def initialize_components(self) -> None:
        """Create application components after the UI containers exist."""
        expected_phase = "core" if self.no_ui else "ui"
        self._enter_initialization_phase(
            "components", expected_phase, "components_in_progress"
        )
        try:
            self.setup()
            self.dynamic_components.restore()
            if self.no_ui:
                self.profile_manager.initialize_startup_profile_non_interactively(
                    self._app_implementation_ini_files()
                )
            else:
                self._finalize_component_ui()
                self.profile_ui.initialize_startup_profile()
        except Exception:
            self._initialization_phase = "failed"
            raise
        self._initialization_phase = "ready"

    def _finalize_component_ui(self) -> None:
        self.favorites_widget.refresh_widgets()
        if self.quickbar is not None:
            self.ui.quickaccess_scrollArea.setVisible(True)
        self._adjust_quickaccess_scroll_area_size_policies()

    def _app_implementation_ini_files(self) -> List[Path]:
        return sorted(
            path
            for path in self.implementation_path.glob("*.ini")
            if path.is_file() and path.name != "tools_defaults.ini"
        )

    def _ui_only_call_unavailable(self, operation: str) -> bool:
        if not self.no_ui:
            return False
        warnings.warn(
            f"{operation} is unavailable for a UI-less Application.",
            RuntimeWarning,
            stacklevel=2,
        )
        return True

    def _setup_qtapp(self, argv: List[str]) -> None:
        self.qtapp = QtWidgets.QApplication.instance()
        if not self.qtapp:
            self.qtapp = QtWidgets.QApplication(argv)
        self.qtapp.setApplicationName(self.name)

    @property
    def this_path(self) -> Path:
        return Path(__file__).parent.parent

    @property
    def this_filename(self) -> str:
        return Path(__file__).name

    def setup_dark_mode_option(self, dark_mode: bool = None) -> None:
        if hasattr(self.qtapp.styleHints(), "setColorScheme") and dark_mode is None:
            choices = QtCore.Qt.ColorScheme
            initial = QtCore.Qt.ColorScheme.Unknown.value
            self.settings.New(
                name="dark_mode",
                dtype=int,
                choices=choices,
                initial=initial,
                description=f"<i>{QtCore.Qt.ColorScheme.Unknown.name}</i> let the operating system decide",
            ).add_listener(self.set_color_scheme, argtype=int)
        elif dark_mode:
            warnings.warn(
                "dark mode selection only available with Qt6.8+: pip install PyQt6 or pip install --upgrade PyQt6. trying to use qdarkmode",
                RuntimeWarning,
            )
            try:
                import qdarktheme

                self.qtapp.setStyleSheet(
                    self.qtapp.styleSheet() + qdarktheme.load_stylesheet("dark")
                )
            except Exception as err:
                warnings.warn(
                    "trying to use qdarkmode failed. pip install pyqtdarkmode",
                    RuntimeWarning,
                )
                print(f"qdarkmode unavailable: {err}")
        else:
            warnings.warn(
                "dark mode selection only available with Qt6.8+: pip install PyQt6 or pip install --upgrade PyQt6",
                RuntimeWarning,
            )

    def set_color_scheme(self, choice: int) -> None:
        scheme = {c.value: c for c in QtCore.Qt.ColorScheme}[choice]
        self.qtapp.styleHints().setColorScheme(scheme)

    def close(self) -> None:
        try:
            self._prepare_for_close()
        finally:
            self._cleanup_resources()

    def _cleanup_resources(self) -> None:
        if self._cleanup_started:
            return
        self._cleanup_started = True

        console_widget = getattr(self, "console_widget", None)
        if console_widget is not None:
            try:
                shutdown_console_widget(console_widget)
            except Exception:
                self.log.exception("Could not shut down the console cleanly")

        status_bar_handler = getattr(self, "_status_bar_handler", None)
        if status_bar_handler is not None:
            self.log.removeHandler(status_bar_handler)
            status_bar_handler.close()
            self._status_bar_handler = None

        root_logger = logging.getLogger()
        handlers = (
            getattr(self, "_html_handler", None),
            getattr(self, "_html_log_handler", None),
            getattr(self, "log_file_handler", None),
        )
        for handler in dict.fromkeys(
            handler for handler in handlers if handler is not None
        ):
            root_logger.removeHandler(handler)
            handler.close()
        self._html_handler = None
        self._html_log_handler = None

        for widget_name in ("console_widget", "logging_widget", "ui"):
            widget = getattr(self, widget_name, None)
            if widget is not None:
                close_event_eater = getattr(widget, "closeEventEater", None)
                if close_event_eater is not None:
                    widget.removeEventFilter(close_event_eater)
                    del widget.closeEventEater
                widget.close()
                widget.deleteLater()
        self.qtapp.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
        self.qtapp.processEvents()

    def _prepare_for_close(self) -> None:
        if self._close_prepared:
            return
        self._close_prepared = True
        on_close = getattr(self, "on_close", None)
        if callable(on_close):
            on_close()

    def exec_(self) -> int:
        try:
            return self.qtapp.exec_()
        finally:
            self.close()

    def setup_console_widget(self, kernel: Any = None) -> QtWidgets.QWidget:
        if self._ui_only_call_unavailable("Creating a console widget"):
            return None
        if not self.enable_console:
            self.console_widget = QtWidgets.QWidget()
            self.console_widget.setWindowIcon(
                QtGui.QIcon(str(self.icons_path / "console_logo.png"))
            )
            return self.console_widget
        try:
            self.console_widget = new_console_widget(self, kernel)
        except Exception as err:
            print(f"failed to setup console widget {err}")
            self.console_widget = QtWidgets.QWidget()
        self.console_widget.setWindowIcon(
            QtGui.QIcon(str(self.icons_path / "console_logo.png"))
        )
        return self.console_widget

    def _setup_logging_core(self) -> None:
        self.log = get_logger_from_class(self)
        self.log.setLevel(logging.INFO)
        logging.basicConfig(level=logging.WARN)
        logging.getLogger("traitlets").setLevel(logging.WARN)
        logging.getLogger("ipykernel.inprocess").setLevel(logging.WARN)
        logging.getLogger("LoggedQuantity").setLevel(logging.WARN)
        logging.getLogger("PyQt5").setLevel(logging.WARN)

    def _setup_logging_ui(self) -> None:
        if self.no_ui:
            return
        self.logging_widget = LoggingWidget()
        self.logging_widget.setWindowIcon(
            QtGui.QIcon(str(self.icons_path / "log_logo.png"))
        )
        if self.enable_html_handler:
            handler = HtmlHandler(level=logging.DEBUG)
            handler.new_log_signal.connect(self.logging_widget.on_new_log)
            logging.getLogger().addHandler(handler)
            self._html_handler = handler
            self._html_log_handler = handler

    def setup_logging(self) -> None:
        """Initialize logging and its UI widget."""
        if not hasattr(self, "log"):
            self._setup_logging_core()
        if self._ui_only_call_unavailable("Creating logging UI"):
            return
        self._setup_logging_ui()

    def settings_save_ini_ask(self, dir: str = None, save_ro: bool = True) -> str:
        if self._ui_only_call_unavailable("Selecting a Settings file to save"):
            return ""
        fname, _ = QtWidgets.QFileDialog.getSaveFileName(
            self.ui, caption="Save Settings", dir="", filter="Settings (*.ini)"
        )
        if fname:
            self.settings_save_ini(fname, save_ro=save_ro)
        return fname

    def settings_load_ini_ask(self, dir: str = None) -> str:
        if self._ui_only_call_unavailable("Selecting a Settings file to load"):
            return ""
        fname, _ = QtWidgets.QFileDialog.getOpenFileName(None, "Settings (*.ini)")
        if fname:
            self.settings_load_ini(fname)
        return fname

    def on_new_subtree(self, subtree) -> None:
        pass

    def on_right_click(self) -> None:
        pass

    def add_lq_collection_to_settings_path(self, settings: LQCollection) -> None:
        settings.q_object.lq_added.connect(self.add_setting_path)
        settings.q_object.lq_removed.connect(self.remove_setting_path)
        for lq in settings.as_dict().values():
            self.add_setting_path(lq)

    def remove_lq_collection_from_settings_path(self, settings: LQCollection) -> None:
        settings.q_object.lq_added.disconnect(self.add_setting_path)
        settings.q_object.lq_removed.disconnect(self.remove_setting_path)
        for lq in settings.as_dict().values():
            self.remove_setting_path(lq)

    def write_setting(self, path: str, value: Any) -> WRITE_RES:
        lq = self.get_lq(path)
        if lq is None:
            return WRITE_RES.MISSING
        lq.update_value(value)
        return WRITE_RES.SUCCESS

    def write_setting_safe(
        self, path: str, value: Any, error_msgs: Dict[str, Any] = None
    ) -> WRITE_RES:
        lq = self.get_lq(path)
        if lq is None:
            if get_missing_component(self, path) is not None:
                return WRITE_RES.MISSING_COMPONENT
            return WRITE_RES.MISSING
        if lq.protected and self._skip_protected_settings():
            return WRITE_RES.PROTECTED
        try:
            lq.update_value(value)
            return WRITE_RES.SUCCESS
        except Exception as error:
            self.log.error("Error writing setting %s: %s", path, error)
            if error_msgs is not None:
                error_msgs[path] = str(error)
            return WRITE_RES.ERROR

    def write_settings_safe(
        self, settings: Dict[str, Any]
    ) -> Tuple[Dict[str, WRITE_RES], Dict[str, str]]:
        report = {}
        error_msgs = {}
        connected_lqs = {}
        deferred = {}
        for path, lq in settings.items():
            if path.endswith("/connected"):
                connected_lqs[path] = lq
            elif (
                setting := self.get_lq(path)
            ) is not None and setting.set_before_connection:
                report[path] = self.write_setting_safe(path, lq, error_msgs)
            else:
                deferred[path] = lq
        for path, value in connected_lqs.items():
            report[path] = self.write_setting_safe(path, value, error_msgs)
        for path, value in deferred.items():
            report[path] = self.write_setting_safe(path, value, error_msgs)
        return report, error_msgs

    def settings_save_dict(self, fname: str, settings: Dict[str, Any]) -> None:
        ini_io.save_settings(fname, settings)

    def propose_settings_values(self, name: str, settings: Dict[str, Any]) -> None:
        for path, value in settings.items():
            lq = self.get_lq(path)
            if lq is None:
                continue
            lq.propose_value(name, value)
        self.log.info("proposed values %s", name)

    def add_operation(
        self,
        name: str,
        op_func,
        description: str = "",
        icon_path: str = "",
        keyboard_shortcut: str = None,
    ) -> None:
        self.operations.new(name, op_func, description, icon_path, keyboard_shortcut)

    def remove_operation(self, name: str) -> None:
        self.operations.remove(name)

    def _register_operation_shortcuts(self) -> None:
        """QShortcut needs a widget parent, available once the main window exists."""
        self.operations.set_shortcut_parent(self.ui)

    def load_microscope_config(self) -> Dict[str, Any]:
        return self.configuration_handler.load_config()

    def save_microscope_config(self, config: Dict[str, Any]) -> None:
        self.configuration_handler.save_config(config)

    def get_application_recommendations(self):
        if self.no_ui:
            return self.recommendation_engine.get_recommendations()
        return self.recommendations_ui.application.refresh()

    def query_feature_availability(self, feature_id: str):
        return self.recommendation_engine.query_feature(feature_id)

    def resolve_application_recommendation(
        self,
        recommendation_id: str,
        action_id: str,
        parameters=None,
    ):
        return self.recommendation_engine.resolve(
            recommendation_id,
            action_id,
            parameters,
        )

    def _skip_protected_settings(self) -> bool:
        """Check whether file loading should skip protected settings."""
        return self.configuration_handler.skip_protected_settings

    def setup(self) -> None:
        """Override to add Hardware and Measurement Components after the UI exists."""
        pass

    def setup_ui(self) -> None:
        """Optional override to set up UI elements before Components are added."""
        pass

    def add_setting_path(self, lq: LoggedQuantity) -> None:
        self._setting_paths[lq.path] = lq
        self._install_setting_ui_actions(lq)

    def _install_setting_ui_actions(self, lq: LoggedQuantity) -> None:
        if hasattr(self, "favorites_widget") and not any(
            len(action) >= 2 and action[-2] == "add to favorites"
            for action in lq.actions
        ):
            lq.actions.append(
                (
                    QtGui.QIcon(str(self.icons_path / "favorite.png")),
                    "add to favorites",
                    partial(self.favorites_widget.add_lq_path, lq.path),
                )
            )
        if not hasattr(self, "profile_ui"):
            return
        profile_action_text = "Save current value to profile..."
        remove_profile_action_text = "Remove saved value from profile..."
        if (
            not lq.ro
            and not lq.protected
            and not any(
                len(action) >= 2 and action[-2] == profile_action_text
                for action in lq.actions
            )
        ):
            lq.actions.append(
                (
                    profile_action_text,
                    partial(self.profile_ui.save_setting_to_profile, lq.path),
                )
            )
        if (
            not lq.ro
            and not lq.protected
            and not any(
                len(action) >= 2 and action[-2] == remove_profile_action_text
                for action in lq.actions
            )
        ):
            lq.actions.append(
                (
                    remove_profile_action_text,
                    partial(self.profile_ui.remove_setting_from_profile, lq.path),
                )
            )
        if not lq.ro and self._save_ui_lq_change_snapshot not in lq.ui_listeners:
            lq.add_listener_ui(
                self._save_ui_lq_change_snapshot, argtype=(str, object, object)
            )

    def _install_deferred_setting_ui_actions(self) -> None:
        for lq in self._setting_paths.values():
            self._install_setting_ui_actions(lq)

    def remove_setting_path(self, lq: LoggedQuantity) -> None:
        if self._save_ui_lq_change_snapshot in lq.ui_listeners:
            lq.remove_listener_ui(
                self._save_ui_lq_change_snapshot, argtype=(str, object, object)
            )
        self._setting_paths.pop(lq.path, None)

    def _connect_component_ui_signals(self) -> None:
        self.hardware_added.connect(self._on_hardware_added_ui)
        self.hardware_removed.connect(self._on_hardware_removed_ui)
        self.measurement_added.connect(self._on_measurement_added_ui)
        self.measurement_removed.connect(self._on_measurement_removed_ui)

    def _on_hardware_added_ui(self, hw: HardwareProtocol) -> None:
        from ..dynamical_widgets.tree_widget import SubtreeManager

        index = len(self.hardware) - 1 - list(self.hardware).index(hw.name)
        SubtreeManager(self.hw_tree, hw, index=index)
        hw.operations.set_shortcut_parent(self.ui)

    def _on_hardware_removed_ui(self, hw: HardwareProtocol) -> None:
        for subtree_manager in list(hw._subtree_managers_):
            subtree_manager.cleanup()
        hw._subtree_managers_.clear()

    def _on_measurement_added_ui(self, measure: MeasurementProtocol) -> None:
        from ..dynamical_widgets.tree_widget import SubtreeManager

        index = len(self.measurements) - 1 - list(self.measurements).index(measure.name)
        SubtreeManager(self.mm_tree, measure, index=index)
        measure.operations.set_shortcut_parent(self.ui)

    def _on_measurement_removed_ui(self, measure: MeasurementProtocol) -> None:
        for subtree_manager in list(measure._subtree_managers_):
            subtree_manager.cleanup()
        measure._subtree_managers_.clear()

        for show_btn in measure._show_btns:
            show_btn.deleteLater()
        measure._show_btns.clear()

        name = measure.name
        if name in self._loaded_measure_uis:
            ui = self._loaded_measure_uis[name]
            if ui:
                if self.mdi and getattr(measure, "subwin", None):
                    self.ui.mdiArea.removeSubWindow(measure.subwin)
                    measure.subwin.deleteLater()
                    measure.subwin = None
                else:
                    ui.close()
                    ui.deleteLater()
            del self._loaded_measure_uis[name]

        self._measure_menu_actions.pop(name, None)
        self._pending_win_states.pop(name, None)
        for action in self.ui.menuWindow.actions():
            if action.text() == name:
                self.ui.menuWindow.removeAction(action)
                break

    @QtCore.Slot(str, object, object)
    def _save_ui_lq_change_snapshot(
        self, path: str, old_value: Any, new_value: Any
    ) -> None:
        if path.endswith("/activation") and path.startswith("mm/"):
            mm = path.split("/")[1]
            if new_value:
                self.state_history.save_snapshot(f"{mm} started")
            else:
                self.state_history.save_snapshot(f"{mm} stopped")
        else:
            if isinstance(new_value, float):
                self.state_history.save_snapshot(
                    f"{path} {round(old_value, 6)} -> {round(new_value, 6)}"
                )
            else:
                self.state_history.save_snapshot(f"{path} {old_value} -> {new_value}")

    def _setup_settings_operations(self, **kwargs: Any) -> None:
        initial_save_path = self.working_dir / "data"
        if not initial_save_path.is_dir():
            initial_save_path.mkdir(parents=True)
        self.save_dir = self.settings.new_file(
            "save_dir", is_dir=True, initial=initial_save_path.as_posix()
        )
        self.settings.New("sample", dtype=str, initial="")
        self.settings.New(
            name="data_fname_format",
            dtype=str,
            initial="{timestamp:%y%m%d_%H%M%S}_{measurement.name}.{ext}",
        )
        # Potential new alternative default: '{unique_id_short}_{measurement.name}.{ext}'

        self.settings.new_file(
            name="propose_from_file",
            description="right click on setting widget to see and load value from a file",
            file_filters=["Settings (*.ini *.h5)"],
        ).add_listener(self.propose_settings_values_from_file)

        # self.settings.New('log_dir', dtype='file', is_dir=True, initial=initial_log_dir)

        self.setup_dark_mode_option(dark_mode=kwargs.get("dark_mode", None))
        self.add_operation(
            "Read from Hardwares",
            self.read_from_hardwares,
            description="reads settings from <b>connected</b> hardwares",
        )
        self.add_operation(
            "Reload_Codes",
            self.reload_codes,
            description="reloads modules for all hardware and measurements",
            icon_path=QtWidgets.QApplication.style().standardIcon(
                QtWidgets.QStyle.StandardPixmap.SP_BrowserReload
            ),
            keyboard_shortcut="Ctrl+R",
        )

    def reload_codes(self):
        for hw in self.hardware.values():
            hw.reload_code()
        for meas in self.measurements.values():
            meas.reload_code()

    def reload_hardware(self, name: str) -> HardwareProtocol:
        """Replace the named hardware using its original constructor arguments."""
        return self._reload_component(self.hardware[name], "hardware")

    def reload_measurement(self, name: str) -> MeasurementProtocol:
        """Replace the named measurement using its original constructor arguments."""
        return self._reload_component(self.measurements[name], "measurement")

    def _reload_component(self, component, kind):
        return self.dynamic_components.reload(kind, component.name)

    def _reload_component_from_ui(self, component, kind):
        try:
            replacement = self._reload_component(component, kind)
        except Exception as error:
            self.log.exception("Could not reload component %s", component.name)
            QtWidgets.QMessageBox.warning(
                self.ui, "Component reload failed", str(error)
            )
            return
        self.show_status_bar_msg(f"Reloaded component {replacement.name}", 5000)

    def _setup_log_file_handler(self) -> None:
        log_path = self.working_dir / "log"
        if not log_path.is_dir():
            log_path.mkdir(parents=True)
        _fname = f"{self.name}_log_{datetime.datetime.now():%y%m%d_%H%M%S}.txt"
        self.log_file_handler = new_log_file_handler(log_path / _fname)
        logging.getLogger().addHandler(self.log_file_handler)

    def _setup_ui_base(self) -> None:
        """Load the main window and initialize its UI containers."""
        if not hasattr(self, "ui_filename"):
            self.ui_filename = sibling_path(__file__, "base_microscope_app_mdi.ui")

        self.ui = load_qt_ui_file(self.ui_filename)
        self.ui: Ui_MainWindow = self.ui  # useful for developing - may cause problems
        self.ui.mdiArea.setVisible(self.mdi)
        self.ui.mdiArea.setMinimumSize(QtCore.QSize(0, 0))
        self.ui.quickaccess_scrollArea.setVisible(self.mdi)

        if self.mdi:
            self.ui.col_splitter.setStretchFactor(0, 0)
            self.ui.col_splitter.setStretchFactor(1, 1)

        self._loaded_measure_uis = {}
        self._measure_menu_actions = {}
        self._pending_win_states = {}

        self.ui.show()
        self.ui.activateWindow()

        if getattr(self, "_confirm_close", True):
            confirm_on_close(
                widget=self.ui,
                title=f"Close {self.name}?",
                message=f"Do you wish to shut down {self.name}",
                func_on_close=self._prepare_for_close,
            )
        handler = StatusBarHandler(logging.INFO, self.show_status_bar_msg)
        self.log.addHandler(handler)
        self._status_bar_handler = handler

        with open(self.this_path / "base_app" / "base_microscope_app.qss", "r") as file:
            self.qtapp.setStyleSheet(self.qtapp.styleSheet() + file.read())

    def show_status_bar_msg(self, msg: str, timeout: int = 2000) -> None:
        if self._ui_only_call_unavailable("Status-bar messages"):
            return
        self.ui.statusbar.showMessage(msg, timeout)

    def _setup_ui_buttons(self) -> None:
        # since v 1.6 no longer required if default .ui is used.
        if hasattr(self.ui, "console_pushButton"):
            self.ui.console_pushButton.clicked.connect(self.console_widget.show)
            self.ui.console_pushButton.clicked.connect(
                self.console_widget.activateWindow
            )
        if hasattr(self.ui, "settings_autosave_pushButton"):
            self.ui.settings_autosave_pushButton.clicked.connect(
                self.settings_auto_save_ini
            )
        if hasattr(self.ui, "settings_load_last_pushButton"):
            self.ui.settings_load_last_pushButton.clicked.connect(
                self.settings_load_last
            )
        if hasattr(self.ui, "settings_save_pushButton"):
            self.ui.settings_save_pushButton.clicked.connect(self.settings_save_dialog)
        if hasattr(self.ui, "settings_load_pushButton"):
            self.ui.settings_load_pushButton.clicked.connect(self.settings_load_dialog)

    def _setup_ui_tree_column(self) -> None:

        self.mm_tree = new_tree_widget(
            self.measurements.values(),
            ["Measurements", "Value"],
        )
        self.hw_tree = new_tree_widget(
            self.hardware.values(),
            ["Hardware", "Value"],
        )
        app_widget = new_widget(
            obj=self,
            title="app",
            style="form",
            include=("save_dir", "sample"),
        )
        app_widget.setAcceptDrops(True)
        app_widget.dragEnterEvent = self.on_drag_on_app_widget
        app_widget.dropEvent = self.on_drop_on_app_widget
        app_widget.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Minimum,
            QtWidgets.QSizePolicy.Policy.Maximum,
        )
        settings_btn = QtWidgets.QPushButton(" Preferences")
        self.settings_btn = settings_btn
        settings_btn.clicked.connect(lambda _checked=False: self.show_app_settings())
        settings_btn.setIcon(QtGui.QIcon(str(self.settings_icon_path)))
        recommendation_btn = QtWidgets.QPushButton()
        recommendation_btn.setObjectName("recommendation_indicator")
        recommendation_btn.setText("")
        recommendation_btn.setToolTip("Open application recommendations")
        recommendation_btn.clicked.connect(
            lambda _checked=False: self.show_app_settings("recommendations")
        )
        recommendation_btn.hide()
        self.recommendation_btn = recommendation_btn
        if hasattr(self, "recommendations_ui"):
            self.recommendations_ui.set_recommendation_button(recommendation_btn)
        relaod_btn = self.operations.new_button("Reload_Codes")
        relaod_btn.setText("")
        relaod_btn.setFixedWidth(20)
        self._app_widget_buttons_layout = QtWidgets.QHBoxLayout()
        self._app_widget_buttons_layout.addWidget(relaod_btn)
        self._app_widget_buttons_layout.addWidget(settings_btn)
        self._app_widget_buttons_layout.addWidget(recommendation_btn)
        app_widget.layout().addLayout(self._app_widget_buttons_layout)
        app_widget.setObjectName("app_settings")
        app_widget.setTitle("to inspect drop a .h5 or .ini, to load also press ctrl")

        self.tree_search_field = SearchField(
            self.hw_tree, self.mm_tree, placeholder="search path, e.g. hw/power…"
        )
        self.ui.tree_layout.addWidget(self.tree_search_field)
        self.add_component_button = QtWidgets.QPushButton("Add or remove components...")
        self.add_component_button.clicked.connect(
            lambda _checked=False: self.show_app_settings("components")
        )
        self.ui.tree_layout.addWidget(self.add_component_button)
        self.show_hidden_checkbox = QtWidgets.QCheckBox("show hidden")
        self.show_hidden_checkbox.setToolTip(
            "List hardware and measurements whose 'hidden' setting is checked"
        )
        self.show_hidden_checkbox.toggled.connect(self.hw_tree.set_show_hidden)
        self.show_hidden_checkbox.toggled.connect(self.mm_tree.set_show_hidden)
        search_layout = QtWidgets.QHBoxLayout()
        search_layout.setContentsMargins(0, 0, 0, 0)
        search_layout.addWidget(self.tree_search_field, 1)
        search_layout.addWidget(self.show_hidden_checkbox)
        self.ui.tree_layout.addLayout(search_layout)

        splitter = QtWidgets.QSplitter(QtCore.Qt.Orientation.Vertical)
        splitter.addWidget(self.hw_tree)
        splitter.addWidget(self.mm_tree)
        splitter.addWidget(app_widget)
        self.ui.tree_layout.addWidget(splitter)

    def _setup_ui_mdi_area(self) -> None:
        self.ui.mdiArea.setTabsClosable(False)
        self.ui.mdiArea.setTabsMovable(True)

        self.logging_subwin = self.add_mdi_subwin(self.logging_widget, "Log")
        self.console_subwin = self.add_mdi_subwin(self.console_widget, "Console")

    def _on_measure_hidden_changed(self, measure: MeasurementProtocol, hidden) -> None:
        """Hiding only hides the window; ui and subwin stay alive."""
        if not hasattr(self, "ui"):
            return
        action = self._measure_menu_actions.get(measure.name)
        if action is not None:
            action.setVisible(not hidden)
        if hidden:
            widget = (
                measure.subwin
                if self.mdi
                else self._loaded_measure_uis.get(measure.name)
            )
            if widget is not None:
                widget.hide()
            return
        ui = self.load_measure_ui(measure)
        widget = measure.subwin if self.mdi else ui
        if widget is not None:
            widget.show()

    def _load_all_measure_uis(self) -> None:
        for measure in self.measurements.values():
            if not measure.settings["hidden"]:
                self.load_measure_ui(measure)
        self.ui.action_load_all_measure_uis.setVisible(False)

    def _setup_ui_menu_bar(self) -> None:
        self.ui.action_set_data_dir.triggered.connect(self.save_dir.file_browser)
        self.ui.action_load_ini.triggered.connect(self.settings_load_dialog)
        self.ui.action_auto_save_ini.triggered.connect(self.settings_auto_save_ini)
        self.ui.action_save_ini.triggered.connect(self.settings_save_dialog)
        self.ui.action_load_last.triggered.connect(self.settings_load_last)
        self.ui.action_load_measurement_data.triggered.connect(
            self.load_measurement_data_dialog
        )
        if self.mdi:
            self.ui.action_console.triggered.connect(
                partial(self.bring_mdi_subwin_to_front, subwin=self.console_subwin)
            )
            self.ui.action_log_viewer.triggered.connect(
                partial(self.bring_mdi_subwin_to_front, subwin=self.logging_subwin)
            )
        else:
            self.ui.action_console.triggered.connect(self.console_widget.show)
            self.ui.action_log_viewer.triggered.connect(self.logging_widget.show)
        self.ui.action_console.setIcon(self.console_widget.windowIcon())
        self.ui.action_log_viewer.setIcon(self.logging_widget.windowIcon())
        self.ui.action_propose_from_file.triggered.connect(
            self.settings.get_lq("propose_from_file").file_browser
        )

        self.ui.action_show_settings.triggered.connect(
            lambda _checked=False: self.show_app_settings()
        )
        self.ui.action_show_settings.setIcon(QtGui.QIcon(str(self.settings_icon_path)))
        self.ui.action_docs.triggered.connect(
            partial(self.launch_browser, url="https://www.scopefoundry.org/docs")
        )
        self.ui.action_about.triggered.connect(self.on_about)
        # Refer to existing ui object:
        self.menubar = self.ui.menuWindow
        self.profile_ui.setup_menu(self.ui.menubar)

        self.ui.menuAdvanced.addAction(
            "ScopeFoundry Tools",
            partial(self.start_tools, "Project Management"),
        )
        self.ui.menuAdvanced.addAction("new app", partial(self.start_tools, "new app"))
        self.ui.menuAdvanced.addAction(
            "new hardware", partial(self.start_tools, "new hardware")
        )
        self.ui.menuAdvanced.addAction(
            "new measurement", partial(self.start_tools, "new measurement")
        )
        self.ui.menuAdvanced.addAction(
            "Edit saved components...",
            lambda: self.show_app_settings("components"),
        )
        self.ui.menuAdvanced.addAction(
            "publish hardware", partial(self.start_tools, "publish HW on GitHub")
        )

        if self.mdi:
            self.ui.tab_action.triggered.connect(self.set_tab_mode)
            self.ui.window_action.triggered.connect(self.set_subwindow_mode)
            self.ui.cascade_action.triggered.connect(self.cascade_layout)
            self.ui.tile_action.triggered.connect(self.tile_layout)
            self.ui.action_load_window_positions.triggered.connect(
                self.window_positions_load_dialog
            )
            self.ui.action_save_window_positions.triggered.connect(
                self.window_positions_save_dialog
            )
            self.ui.action_load_all_measure_uis.setVisible(False)
            self._add_view_mode_action()
        else:
            self.ui.tab_action.setVisible(False)
            self.ui.window_action.setVisible(False)
            self.ui.cascade_action.setVisible(False)
            self.ui.tile_action.setVisible(False)
            self.ui.action_load_window_positions.setVisible(False)
            self.ui.action_save_window_positions.setVisible(False)
            self.ui.action_load_all_measure_uis.triggered.connect(
                self._load_all_measure_uis
            )

    def _post_setup_ui_quickaccess(self) -> None:
        # check again if quickbar is defined.
        if isinstance(self.quickbar, QtWidgets.QWidget):
            self.ui.quickaccess_scrollArea.setVisible(True)
            layout: QtWidgets.QVBoxLayout = self.ui.quickaccess_layout
            if layout.isEmpty():
                layout.addWidget(self.quickbar)
        else:
            self.ui.quickaccess_scrollArea.setVisible(False)
        self.ui.quickaccess_layout.addWidget(self.favorites_widget.scroll_area)
        if self.favorites_widget.has_items():
            self.ui.quickaccess_scrollArea.setVisible(self.favorites_widget.has_items())
        self._adjust_quickaccess_scroll_area_size_policies()

        scroll_area = self.ui.quickaccess_scrollArea

        def update_quickaccess_width():
            """Update the width of quickaccess content to match viewport"""
            if scroll_area.widget() is not None:
                # Get the actual viewport width
                viewport_width = scroll_area.viewport().width()

                # Set the content widget size to match viewport exactly
                scroll_area.widget().setFixedWidth(viewport_width)

        # Override resize event
        original_resize = scroll_area.resizeEvent

        def quickaccess_resize_event(event):
            original_resize(event)
            update_quickaccess_width()

        scroll_area.resizeEvent = quickaccess_resize_event

        # Also connect to splitter moved signal
        self.ui.col_splitter.splitterMoved.connect(update_quickaccess_width)

        # Apply initial width fix
        update_quickaccess_width()

        self._install_proportional_subwin_scaling()

    def _install_proportional_subwin_scaling(self) -> None:
        """Scale subwindows with the MDI area when it is resized, e.g. by a splitter."""
        app = self
        mdi_area = self.ui.mdiArea
        app._suppress_subwin_scaling = False

        class _Filter(QtCore.QObject):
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
                for sw in mdi_area.subWindowList():
                    if sw.isMaximized() or sw.isMinimized() or sw.isFullScreen():
                        continue
                    g = sw.geometry()
                    sw.setGeometry(
                        round(g.x() * fx),
                        round(g.y() * fy),
                        max(round(g.width() * fx), 1),
                        max(round(g.height() * fy), 1),
                    )
                return False

        mdi_area._scale_filter = _Filter(mdi_area)
        mdi_area.installEventFilter(mdi_area._scale_filter)

    def _adjust_quickaccess_scroll_area_size_policies(self) -> None:
        # Fix horizontal scrolling: ensure content widget width matches viewport width
        scroll_area = self.ui.quickaccess_scrollArea

        # Override problematic UI file settings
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

        # Fix content widget size policy
        if scroll_area.widget() is not None:
            scroll_area.widget().setSizePolicy(
                QtWidgets.QSizePolicy.Policy.Maximum,
                QtWidgets.QSizePolicy.Policy.Preferred,
            )

    def _setup_ui_logo(self) -> None:
        logo_icon = QtGui.QIcon(self.logo_path)
        self.qtapp.setWindowIcon(logo_icon)
        self.ui.setWindowIcon(logo_icon)
        self.ui.setWindowTitle(self.name)

    def show(self) -> None:
        """Tells Qt to show the user interface"""
        if self._ui_only_call_unavailable("Showing the main window"):
            return
        self.ui.show()

    def set_subwindow_mode(self) -> None:
        """Switches Multiple Document Interface to Subwindowed viewing mode."""
        if self._ui_only_call_unavailable("Changing the UI view mode"):
            return
        self.ui.mdiArea.setViewMode(QtWidgets.QMdiArea.ViewMode.SubWindowView)
        self._update_view_mode_action()

    def set_tab_mode(self) -> None:
        """Switches Multiple Document Interface to Tabbed viewing mode."""
        if self._ui_only_call_unavailable("Changing the UI view mode"):
            return
        self.ui.mdiArea.setViewMode(QtWidgets.QMdiArea.ViewMode.TabbedView)
        self._update_view_mode_action()

    # figure spaces pad both labels to a similar width
    _VIEW_MODE_LABELS = {
        "subwindow": "\u29c9 Windows",
        "tab": "\u25ad Tabs\u2007\u2007\u2007",
    }

    def _add_view_mode_action(self) -> None:
        # QMenuBar only renders plain actions and menus, not widgets
        action = QtGui.QAction(self.ui.menubar)
        action.triggered.connect(self.toggle_view_mode)
        self._view_mode_action = action
        self.ui.menubar.addAction(action)
        self._update_view_mode_action()

    def _update_view_mode_action(self) -> None:
        action = getattr(self, "_view_mode_action", None)
        if action is None:
            return
        tabbed = self.ui.mdiArea.viewMode() == QtWidgets.QMdiArea.ViewMode.TabbedView
        # label shows the current mode
        action.setText(self._VIEW_MODE_LABELS["tab" if tabbed else "subwindow"])
        action.setToolTip(
            "Tabbed mode (click for subwindows)"
            if tabbed
            else "Subwindow mode (click for tabs)"
        )

    def toggle_view_mode(self) -> None:
        if self.no_ui:
            self._ui_only_call_unavailable("Changing the UI view mode")
            return
        if self.ui.mdiArea.viewMode() == QtWidgets.QMdiArea.ViewMode.TabbedView:
            self.set_subwindow_mode()
        else:
            self.set_tab_mode()

    def tile_layout(self) -> None:
        """Tiles subwindows in user interface. Specifically in the Multi Document Interface."""
        if self._ui_only_call_unavailable("Tiling UI windows"):
            return
        self.set_subwindow_mode()
        self.ui.mdiArea.tileSubWindows()

    def cascade_layout(self) -> None:
        """Cascades subwindows in user interface. Specifically in the Multi Document Interface."""
        if self._ui_only_call_unavailable("Cascading UI windows"):
            return
        self.set_subwindow_mode()
        self.ui.mdiArea.cascadeSubWindows()

    def bring_measure_ui_to_front(self, measure: MeasurementProtocol) -> None:
        if self._ui_only_call_unavailable("Showing a Measurement UI"):
            return
        self.load_measure_ui(measure)
        ui = self._loaded_measure_uis.get(measure.name, None)
        if ui is None:
            return
        if self.mdi:
            self.bring_mdi_subwin_to_front(measure.subwin)
        else:
            ui.show()

    def load_measure_ui(self, measure: MeasurementProtocol) -> QtWidgets.QWidget:
        """Idempotently builds the ui (and, with mdi, its subwindow) of *measure*."""
        if self._ui_only_call_unavailable("Loading a Measurement UI"):
            return None
        name = measure.name
        if name not in self._loaded_measure_uis:
            measure.setup_figure()
            if not hasattr(measure, "ui"):
                self._loaded_measure_uis[name] = None
                for btn in measure._show_btns:
                    btn.setVisible(False)
            else:
                self._loaded_measure_uis[name] = measure.ui
                measure.ui.setWindowTitle(name)
                self._measure_menu_actions[name] = self.ui.menuWindow.addAction(
                    name, measure.show_ui
                )

        ui = self._loaded_measure_uis[name]
        if ui is not None and self.mdi and measure.subwin is None:
            measure.subwin = self.add_mdi_subwin(ui, name, measure.color)
            win_state = self._pending_win_states.pop(name, None)
            if win_state is not None:
                self._restore_win_state(measure.subwin, win_state)
        return ui

    def bring_mdi_subwin_to_front(self, subwin: QtWidgets.QMdiSubWindow) -> None:
        if self._ui_only_call_unavailable("Showing an MDI subwindow"):
            return
        view_mode = self.ui.mdiArea.viewMode()
        if view_mode == QtWidgets.QMdiArea.ViewMode.SubWindowView:
            subwin.showNormal()
            subwin.raise_()
        elif view_mode == QtWidgets.QMdiArea.ViewMode.TabbedView:
            subwin.showMaximized()
            subwin.raise_()

    def add_mdi_subwin(
        self, widget: QtWidgets.QWidget, name: str, color: QtGui.QColor = None
    ) -> QtWidgets.QMdiSubWindow:
        if self._ui_only_call_unavailable("Adding an MDI subwindow"):
            return None
        mdiArea: QtWidgets.QMdiArea = self.ui.mdiArea

        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(widget)
        scroll.setMinimumSize(0, 0)

        subwin = mdiArea.addSubWindow(
            scroll,
            QtCore.Qt.WindowType.CustomizeWindowHint
            | QtCore.Qt.WindowType.WindowTitleHint
            | QtCore.Qt.WindowType.WindowMinMaxButtonsHint,
        )
        subwin.setMinimumSize(0, 0)
        self._add_snap_actions(subwin)
        ignore_on_close(subwin)
        subwin.setWindowTitle(name)
        subwin.setWindowIcon(widget.windowIcon())

        # subwin.setParent(self.ui.mdiArea)
        subwin.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.MinimumExpanding,
            QtWidgets.QSizePolicy.Policy.MinimumExpanding,
        )
        subwin.show()
        return subwin

    def _add_snap_actions(self, subwin: QtWidgets.QMdiSubWindow) -> None:
        """Overlay snap buttons on the top right of the subwindow title bar."""
        PM_TITLE = QtWidgets.QStyle.PixelMetric.PM_TitleBarHeight

        class _TallTitleStyle(QtWidgets.QProxyStyle):
            def pixelMetric(self, metric, option=None, widget=None):
                value = super().pixelMetric(metric, option, widget)
                return round(value * 1.3) if metric == PM_TITLE else value

        subwin._tall_title_style = _TallTitleStyle(subwin.style().objectName())
        subwin.setStyle(subwin._tall_title_style)

        # the title bar uses the subwindow font; keep the content font unchanged
        content_font = subwin.font()
        title_font = QtGui.QFont(content_font)
        title_font.setPointSizeF(content_font.pointSizeF() * 1.3)
        title_font.setBold(True)
        subwin.setFont(title_font)
        subwin.widget().setFont(content_font)

        buttons = []
        for text, tip, side in [
            ("\u2b12", "Snap top half", "top"),
            ("\u2b13", "Snap bottom half", "bottom"),
            ("\u25e7", "Snap left half", "left"),
            ("\u25e8", "Snap right half", "right"),
        ]:
            btn = QtWidgets.QToolButton(subwin)
            btn.setText(text)
            btn.setToolTip(tip)
            btn.setAutoRaise(True)
            glyph_font = QtGui.QFont(title_font)
            if side == "left" or side == "right":
                glyph_font.setPointSizeF(title_font.pointSizeF() * 1.6)
            btn.setFont(glyph_font)
            btn.clicked.connect(partial(self.snap_mdi_subwin, subwin, side))
            buttons.append(btn)

        def reposition():
            if QtCore.QCoreApplication.closingDown():
                return
            style = subwin.style()
            if style is None:
                return
            th = subwin.style().pixelMetric(
                QtWidgets.QStyle.PixelMetric.PM_TitleBarHeight
            )
            size = round(th * 0.8)
            # place the buttons left of the style's own min/max buttons
            opt = QtWidgets.QStyleOptionTitleBar()
            opt.initFrom(subwin)
            opt.rect = QtCore.QRect(0, 0, subwin.width(), th)
            opt.titleBarFlags = subwin.windowFlags()
            opt.subControls = QtWidgets.QStyle.SubControl.SC_TitleBarMinButton
            min_rect = subwin.style().subControlRect(
                QtWidgets.QStyle.ComplexControl.CC_TitleBar,
                opt,
                QtWidgets.QStyle.SubControl.SC_TitleBarMinButton,
                subwin,
            )
            right_edge = (
                min_rect.left() if min_rect.isValid() else subwin.width() - 3 * th
            )
            widths = [size] * len(buttons)
            x = right_edge - 8 - sum(widths)
            visible = not subwin.isMaximized()
            for btn, w in zip(buttons, widths):
                btn.setGeometry(x, max((th - size) // 2, 0), w, size)
                x += w
                btn.setVisible(visible)
                btn.raise_()

        class _Filter(QtCore.QObject):
            def eventFilter(self, obj, event):
                if event.type() in (
                    QtCore.QEvent.Type.Resize,
                    QtCore.QEvent.Type.Show,
                    QtCore.QEvent.Type.WindowStateChange,
                ):
                    reposition()
                return False

        subwin._snap_filter = _Filter(subwin)
        subwin.installEventFilter(subwin._snap_filter)
        reposition()

    def snap_mdi_subwin(self, subwin: QtWidgets.QMdiSubWindow, side: str) -> None:
        """Resize subwin to fill one half of the MDI area."""
        if self._ui_only_call_unavailable("Snapping an MDI subwindow"):
            return
        area = self.ui.mdiArea.viewport().rect()
        w, h = area.width(), area.height()
        rects = {
            "left": (0, 0, w // 2, h),
            "right": (w // 2, 0, w - w // 2, h),
            "top": (0, 0, w, h // 2),
            "bottom": (0, h // 2, w, h - h // 2),
        }
        subwin.showNormal()
        subwin.setGeometry(*rects[side])
        subwin.raise_()

    def add_quickbar(self, widget: QtWidgets.QWidget) -> QtWidgets.QWidget:
        if self._ui_only_call_unavailable("Adding a quickbar"):
            return None
        self.ui.quickaccess_scrollArea.setVisible(True)
        self.ui.quickaccess_scrollArea.show()
        self.ui.quickaccess_layout.addWidget(widget)
        self.quickbar = widget
        self._adjust_quickaccess_scroll_area_size_policies()
        return self.quickbar

    def on_close(self) -> None:
        self.log.info("on_close")
        self.state_history.save_snapshot("Application closing")
        self.state_history.trim_history_dir()
        for hw in self.hardware.values():
            self.log.info(f"disconnecting {hw.name}")
            try:
                hw.settings["connected"] = False
                hw.settings.disconnect_all_from_hardware()
            except Exception as err:
                self.log.error(f"tried to disconnect {hw.name}: {err}")

    def read_from_hardwares(self):
        for hw in self.hardware.values():
            if hw.settings["connected"]:
                hw.read_from_hardware()

    def add_hardware(
        self, hw: HardwareProtocol, initially_hidden: Optional[bool] = None
    ) -> HardwareProtocol:
        """Loads a HardwareComponent object into the app.

        If *hw* is a class, rather an instance, create an instance
        and add it to self.hardware.

        Raises ComponentAlreadyExistsError if its name is already registered.
        and add it to self.hardware

        If *initially_hidden* is True, the hardware is only listed in the tree when
        "show initially_hidden" is checked.
        """
        # If *hw* is a class, rather an instance, create an instance
        if inspect.isclass(hw):
            hw = hw(app=self)

        hw.color = auto_color(hw)

        if hw.name in self.hardware:
            raise ComponentAlreadyExistsError(
                f"Hardware '{hw.name}' already exists. Remove it first with app.remove_hardware('{hw.name}')"
            )

        if initially_hidden is not None:
            hw.settings["hidden"] = initially_hidden

        self.hardware.add(hw.name, hw)

        self.add_lq_collection_to_settings_path(hw.settings)
        signal = getattr(self, "hardware_added", None)
        if signal is not None:
            signal.emit(hw)

        return hw

    def add_hardware_component(self, hw: HardwareProtocol) -> HardwareProtocol:
        # DEPRECATED use add_hardware()
        return self.add_hardware(hw)

    def remove_hardware(self, name: str, del_entry: bool = True) -> None:
        if name not in self.hardware:
            self.log.warning(f"Hardware {name} not found")
            return

        hw = self.hardware[name]

        if hw.is_connected:
            self.log.info(f"Disconnecting {name} before removal")
            hw.settings["connected"] = False

        for widget_manager in list(hw._widgets_managers_):
            if hasattr(widget_manager, "deleteLater"):
                widget_manager.deleteLater()
        hw._widgets_managers_.clear()

        if del_entry:
            del self.hardware[name]
        else:
            self.hardware.tombstone(name)
        signal = getattr(self, "hardware_removed", None)
        if signal is not None:
            signal.emit(hw)

        self.remove_lq_collection_from_settings_path(hw.settings)
        hw.operations.clear_shortcuts()
        hw.teardown()

        if not getattr(self, "_component_reload_in_progress", False):
            self.dynamic_components.removed("hardware", name)

        self.log.info(f"Hardware {name} removed")

    def add_measurement(
        self,
        measure: MeasurementProtocol,
        initially_hidden: Optional[bool] = None,
        unhide_on_connection: Optional[HardwareProtocol] = None,
    ) -> MeasurementProtocol:
        """Loads a Measurement object into the app.

        If *measure* is a class, rather an instance, create an instance
        and add it to self.measurements.

        Raises ComponentAlreadyExistsError if its name is already registered.
        If *initially_hidden* is True, the measurement's UI is not loaded and it is only
        listed in the tree when "show hidden" is checked. It can be unhidden
        with its "hidden" setting. None leaves the setting untouched.

        If *unhide_on_connection* is a hardware component, *initially_hidden* is
        ignored and the measurement is hidden as long as that hardware is not
        connected (one-way: changing "hidden" does not affect the hardware).
        """
        # If *measure* is a class, rather an instance, create an instance
        if inspect.isclass(measure):
            measure = measure(app=self)

        measure.color = auto_color(measure)

        if measure.name in self.measurements:
            raise ComponentAlreadyExistsError(
                f"Measurement '{measure.name}' already exists. Remove it first with app.remove_measurement('{measure.name}')"
            )

        if unhide_on_connection is not None:
            if not isinstance(
                unhide_on_connection.settings, LQCollection
            ) or not hasattr(unhide_on_connection, "connected"):
                raise ValueError(
                    "unhide_on_connection hardware must have a 'connected' LoggedQuantity"
                )
            self.set_measurement_connection_visibility(measure, unhide_on_connection)
            initially_hidden = not unhide_on_connection.connected.val

        if initially_hidden is not None:
            measure.settings["hidden"] = initially_hidden

        self.measurements.add(measure.name, measure)

        self.add_lq_collection_to_settings_path(measure.settings)

        measure._hidden_change_callback = partial(
            self._on_measure_hidden_changed, measure
        )
        measure.settings.get_lq("hidden").updated_value[bool].connect(
            measure._hidden_change_callback
        )

        signal = getattr(self, "measurement_added", None)
        if signal is not None:
            signal.emit(measure)
        if (
            not getattr(self, "no_ui", False)
            and self.mdi
            and not measure.settings["hidden"]
        ):
            self.load_measure_ui(measure)

        return measure

    def set_measurement_connection_visibility(
        self, measure: MeasurementProtocol, hardware: Optional[HardwareProtocol]
    ) -> None:
        """Replace the one-way hardware connection listener on a measurement."""
        listener = getattr(measure, "_unhide_on_connection_listener", None)
        if listener is not None:
            connected_lq, callback = listener
            connected_lq.updated_value[bool].disconnect(callback)
            del measure._unhide_on_connection_listener
        if hardware is not None:
            connected_lq = hardware.connected
            hidden_lq = measure.settings.get_lq("hidden")
            callback = lambda connected, lq=hidden_lq: lq.update_value(not connected)
            connected_lq.updated_value[bool].connect(callback)
            measure._unhide_on_connection_listener = (connected_lq, callback)
            hidden_lq.update_value(not connected_lq.val)

    def add_measurement_component(
        self, measure: MeasurementProtocol
    ) -> MeasurementProtocol:
        # DEPRECATED, use add_measurement()
        return self.add_measurement(measure)

    def remove_measurement(self, name: str, del_entry: bool = True) -> None:
        if name not in self.measurements:
            self.log.warning(f"Measurement {name} not found")
            return

        measure = self.measurements[name]

        self.set_measurement_connection_visibility(measure, None)
        hidden_callback = getattr(measure, "_hidden_change_callback", None)
        if hidden_callback is not None:
            measure.settings.get_lq("hidden").updated_value[bool].disconnect(
                hidden_callback
            )
            del measure._hidden_change_callback

        if measure.is_measuring():
            self.log.info(f"Interrupting {name} before removal")
            measure.interrupt()
            if hasattr(measure, "acq_thread") and measure.acq_thread:
                measure.acq_thread.wait(5000)

        if hasattr(measure, "q_object") and hasattr(
            measure.q_object, "display_update_timer"
        ):
            measure.q_object.display_update_timer.stop()

        for widget_manager in list(measure._widgets_managers_):
            if hasattr(widget_manager, "deleteLater"):
                widget_manager.deleteLater()
        measure._widgets_managers_.clear()

        if del_entry:
            del self.measurements[name]
        else:
            self.measurements.tombstone(name)
        signal = getattr(self, "measurement_removed", None)
        if signal is not None:
            signal.emit(measure)

        self.remove_lq_collection_from_settings_path(measure.settings)
        measure.operations.clear_shortcuts()
        measure.teardown()

        if hasattr(self, "dynamic_components") and not getattr(
            self, "_component_reload_in_progress", False
        ):
            self.dynamic_components.removed("measurement", name)

        self.log.info(f"Measurement {name} removed")

    def add_favorites(
        self,
        lq_paths=(),
        lq_paths_lists=(),
        operation_paths=(),
    ) -> None:
        if self._ui_only_call_unavailable("Adding favorites"):
            return
        self.favorites_widget.add_lq_paths(lq_paths)
        self.favorites_widget.add_lq_paths_lists(lq_paths_lists)
        self.favorites_widget.add_operation_paths(operation_paths)

    def settings_save_h5(self, fname: str) -> None:
        """
        Saves h5 file to a file.

        ==============  =========  =============================================
        **Arguments:**  **Type:**  **Description:**
        fname           str        relative path to the filename of the h5 file.
        ==============  =========  =============================================
        """
        with h5_io.h5_base_file(self, fname) as h5_file:
            for measurement in self.measurements.values():
                h5_io.h5_create_measurement_group(measurement, h5_file)
            self.log.info(f"settings saved to {fname}")

    def settings_save_ini(
        self,
        fname: str,
        save_ro: bool = True,
        save_app: bool = True,
        save_hardware: bool = True,
        save_measurements: bool = True,
    ) -> None:
        """
        ==============  =========  ==============================================
        **Arguments:**  **Type:**  **Description:**
        fname           str        relative path to the filename of the ini file.
        ==============  =========  ==============================================
        """
        exclude_patterns = []
        if not save_app:
            exclude_patterns.append("app")
        if not save_hardware:
            exclude_patterns.append("measurement")
        if not save_measurements:
            exclude_patterns.append("hardware")
        paths = self.get_setting_paths(exclude_patterns, exclude_ro=not save_ro)

        settings = self.read_settings(paths, ini_string_value=True)
        ini_io.save_settings(fname, settings)

        self.propose_settings_values(Path(fname).name, settings)

        self.log.info(f"settings saved to {fname}")

    def settings_load_file(self, fname: Path) -> None:
        fname = Path(fname)
        if fname.suffix == ".ini":
            self.settings_load_ini(fname)
        elif fname.suffix == ".h5":
            self.settings_load_h5(fname)

    def read_settings_file(
        self, fname: Path, expected_suffix: str = None
    ) -> Dict[str, Any]:
        """Read an INI or HDF5 settings file without applying its values."""
        fname = Path(fname)
        suffix = (expected_suffix or fname.suffix).lower()
        if suffix == ".ini":
            settings = ini_io.load_settings(fname)
        elif suffix == ".h5":
            settings = h5_io.load_settings(fname)
            for key in ("ScopeFoundry_version", "time_id", "unique_id", "uuid"):
                settings.pop(key, None)
        else:
            raise ValueError("Choose an INI or HDF5 (.h5) settings file.")
        return settings

    def settings_select_file_dialog(self) -> str:
        """Open the standard settings file picker and return its selection."""
        if self._ui_only_call_unavailable("Selecting a Settings file"):
            return ""
        fname, _selected_filter = QtWidgets.QFileDialog.getOpenFileName(
            self.ui, "Open Settings file", "", "Settings File (*.ini *.h5)"
        )
        return fname

    def settings_load_ini(
        self, fname: str, ignore_hw_connect: bool = False, show_report: bool = True
    ) -> None:
        """
        ==============  =========  ==============================================
        **Arguments:**  **Type:**  **Description:**
        fname           str        relative path to the filename of the ini file.
        ==============  =========  ==============================================
        """
        settings = self.read_settings_file(fname, ".ini")

        if ignore_hw_connect:
            settings = {
                k: v for k, v in settings.items() if not k.endswith("connected")
            }

        report, error_msgs = self.write_settings_safe(settings)
        self._report = report  # _report for test purpose

        if show_report and self.no_ui:
            self._ui_only_call_unavailable("Showing the Settings load report")
        elif show_report:
            show_io_report_dialog(
                fname, report, self.settings_load_ini, error_msgs, self
            )
        self.propose_settings_values(Path(fname).name, settings)
        self.log.info(f"settings loaded from {fname}")

    def settings_load_h5(
        self, fname: str, ignore_hw_connect: bool = False, show_report: bool = True
    ) -> None:
        """
        Loads settings from an h5 file.

        ==============  =========  ====================================================================================
        **Arguments:**  **Type:**  **Description:**
        fname           str        relative path to the filename of the h5 file.
        ==============  =========  ====================================================================================
        """
        settings = self.read_settings_file(fname, ".h5")

        if ignore_hw_connect:
            settings = {
                k: v for k, v in settings.items() if not k.endswith("connected")
            }

        report, error_msgs = self.write_settings_safe(settings)
        self._report = report  # _report for test purpose

        if show_report and self.no_ui:
            self._ui_only_call_unavailable("Showing the Settings load report")
        elif show_report:
            show_io_report_dialog(
                fname, report, self.settings_load_h5, error_msgs, self
            )
        self.propose_settings_values(Path(fname).name, settings)
        self.log.info(f"settings loaded from {fname}")

    def settings_auto_save_ini(self) -> None:
        """
        Saves the ini file to app/save_dir directory with a time stamp in the filename.
        """
        fname = (
            Path(self.settings["save_dir"])
            / f"{datetime.datetime.now():%y%m%d_%H%M%S}_settings.ini"
        )
        self.settings_save_ini(fname)
        self.state_history.save_snapshot("Settings autosaved")

    def settings_load_last(self) -> None:
        """
        Loads last saved ini file.
        """
        fnames = list(self.implementation_path.glob("*_settings.ini"))
        fnames += list(Path(self.settings["save_dir"]).glob("*_settings.ini"))
        self.settings_load_ini(sorted(fnames)[-1])

    def settings_save_dialog(self) -> None:
        """Opens a save as ini dialogue in the app user interface."""
        if self._ui_only_call_unavailable("Showing the Settings save dialog"):
            return
        fname, selectedFilter = QtWidgets.QFileDialog.getSaveFileName(
            self.ui, "Save Settings file", "", "Settings File (*.ini)"
        )
        if fname:
            self.settings_save_ini(fname)

    def settings_load_dialog(self) -> str:
        """Select and load a settings file using the standard file picker."""
        if self._ui_only_call_unavailable("Showing the Settings load dialog"):
            return ""
        fname = self.settings_select_file_dialog()
        if not fname:
            return ""
        self.settings_load_file(fname)
        return fname

    def get_operation(self, path: str) -> Operation:
        parts = path.split("/")
        section = parts[0].lower()
        if section in ("hw", "hardware"):
            return self.hardware[parts[1]].operations.get(parts[2])
        if section in ("mm", "measurement", "measure", "measurements"):
            return self.measurements[parts[1]].operations.get(parts[2])
        if section in ("app", "application"):
            return self.operations.get(parts[1])
        print(f"WARNING: {path} does not exist")

    def get_lq(self, path: str) -> LoggedQuantity:
        """
        returns the LoggedQuantity defined by a path string of the form 'section/[component/]setting'
        where section are "mm", "hw" or "app"
        """
        parts = path.split("/")
        section = parts[0].lower()
        if section in ("hw", "hardware"):
            path = f"hw/{parts[1]}/{parts[2]}"
        elif section in ("measurement", "measure", "measurements"):
            path = f"mm/{parts[1]}/{parts[2]}"
        if path and (not path in self._setting_paths):
            print(f"WARNING: {'/'.join(parts)} does not exist")
        return self._setting_paths.get(path, None)

    def read_setting(
        self, path: str, read_from_hardware: bool = True, ini_string_value: bool = False
    ) -> Any:
        lq = self.get_lq(path)
        if read_from_hardware and lq.has_hardware_read:
            lq.read_from_hardware()
        if ini_string_value:
            return lq.ini_string_value()
        return lq.val

    def get_setting_paths(
        self,
        filter_has_hardware_read: bool = False,
        filter_has_hardware_write: bool = False,
        exclude_patterns: List[str] = None,
        exclude_ro: bool = False,
    ) -> List[str]:
        if filter_has_hardware_read and filter_has_hardware_write:
            paths = (
                path
                for path, lq in self._setting_paths.items()
                if lq.has_hardware_read() or lq.has_hardware_write()
            )
        elif filter_has_hardware_read:
            paths = (
                path
                for path, lq in self._setting_paths.items()
                if lq.has_hardware_read()
            )
        elif filter_has_hardware_write:
            paths = (
                path
                for path, lq in self._setting_paths.items()
                if lq.has_hardware_write()
            )
        else:
            paths = self._setting_paths.keys()

        exclude_paths = []
        if exclude_ro:
            exclude_paths += [path for path in paths if self.get_lq(path).ro]
        if exclude_patterns is not None:
            exclude_paths += find_matches(paths, exclude_patterns)

        return [path for path in paths if path not in exclude_paths]

    def read_settings(
        self,
        paths: List[str] = None,
        read_from_hardware: bool = False,
        ini_string_value: bool = False,
    ) -> Dict[str, Any]:
        """returns a dictionary (path, value):
        ================== =========  =============================================================================
        **Arguments:**     **Type:**  **Description:**
        paths              List[str]  paths to setting, if None(default) all paths are used
        read_from_hardware bool       if True, values are read from hardware, else the current value is used
        ================== =========  =============================================================================
        """
        paths = self.get_setting_paths() if paths is None else paths
        return {
            p: self.read_setting(p, read_from_hardware, ini_string_value) for p in paths
        }

    def lq_path(self, path: str) -> LoggedQuantity:
        warnings.warn(
            "App.lq_path deprecated, use App.get_lq instead", DeprecationWarning
        )
        return self.get_lq(path)

    def lq_paths_list(self) -> List[str]:
        warnings.warn(
            "App.lq_paths_list deprecated, use App.get_setting_paths instead",
            DeprecationWarning,
        )
        return self.get_setting_paths()

    @property
    def hardware_components(self) -> Dict[str, HardwareProtocol]:
        warnings.warn(
            "App.hardware_components deprecated, used App.hardware", DeprecationWarning
        )
        return self.hardware

    @property
    def measurement_components(self) -> Dict[str, MeasurementProtocol]:
        warnings.warn(
            "App.measurement_components deprecated, used App.measurements",
            DeprecationWarning,
        )
        return self.measurements

    @property
    def logged_quantities(self) -> Dict[str, LoggedQuantity]:
        warnings.warn(
            "app.logged_quantities deprecated use app.settings", DeprecationWarning
        )
        return self.settings.as_dict()

    @staticmethod
    def _restore_win_state(subwin: QtWidgets.QMdiSubWindow, win_state) -> None:
        subwin.showNormal()
        if win_state.get("fullscreen", False):
            subwin.showFullScreen()
        elif win_state.get("maximized", False):
            subwin.showMaximized()
        elif win_state.get("minimized", False):
            subwin.showMinimized()
        else:
            subwin.setGeometry(*win_state["geometry"])

    def set_window_positions(
        self, positions: Dict[str, Any], adjust_main_window_size: bool = True
    ) -> None:
        if self._ui_only_call_unavailable("Restoring window positions"):
            return
        restore_win_state = self._restore_win_state

        if not self.mdi:
            main_state = positions.get("main", {})
            if main_state and adjust_main_window_size:
                restore_win_state(self.ui, main_state)
            return

        self.set_subwindow_mode()
        self._suppress_subwin_scaling = True
        for name, win_state in positions.items():
            if name == "view_mode":
                continue
            if name == "log":
                restore_win_state(self.logging_subwin, win_state)
            elif name == "console":
                restore_win_state(self.console_subwin, win_state)
            elif name == "main" and adjust_main_window_size:
                restore_win_state(self.ui, win_state)
                self.ui.col_splitter.setSizes(win_state["col_splitter_sizes"])
            elif name.startswith("measurement/"):
                mm_name = name.split("/")[-1]
                if mm_name in self.measurements:
                    M = self.measurements[mm_name]
                    if M.subwin is None:
                        # applied once the ui gets loaded
                        self._pending_win_states[mm_name] = win_state
                        continue
                    restore_win_state(M.subwin, win_state)
                    if M.settings["hidden"]:
                        M.subwin.hide()

        subwins = {
            "log": self.logging_subwin,
            "console": self.console_subwin,
        }
        for name in positions:
            if name.startswith("measurement/"):
                mm_name = name.split("/")[-1]
                if mm_name in self.measurements:
                    M = self.measurements[mm_name]
                    if M.subwin and not M.settings["hidden"]:
                        subwins[name] = M.subwin
        z_ordered = sorted(
            (n for n in subwins if "z" in positions[n]),
            key=lambda n: positions[n]["z"],
        )
        for name in z_ordered:  # bottom to top
            subwins[name].raise_()

        if positions.get("view_mode") == "tab":
            self.set_tab_mode()
        else:
            self.set_subwindow_mode()

        # the active subwindow decides which tab is shown
        if z_ordered:
            self.ui.mdiArea.setActiveSubWindow(subwins[z_ordered[-1]])
        self._suppress_subwin_scaling = False

    def get_window_positions(self) -> Dict[str, Any]:
        if self._ui_only_call_unavailable("Reading window positions"):
            return {}
        positions = OrderedDict()
        stacking = (
            self.ui.mdiArea.subWindowList(QtWidgets.QMdiArea.WindowOrder.StackingOrder)
            if self.mdi
            else []
        )

        def qrect_to_tuple(qr):
            return (qr.x(), qr.y(), qr.width(), qr.height())

        def win_state_from_subwin(subwin: QtWidgets.QMdiSubWindow):
            window_state = dict(
                geometry=qrect_to_tuple(subwin.geometry()),
                maximized=subwin.isMaximized(),
                minimized=subwin.isMinimized(),
                fullscreen=subwin.isFullScreen(),
            )
            if subwin in stacking:
                window_state["z"] = stacking.index(subwin)
            return window_state

        positions["main"] = win_state_from_subwin(self.ui)
        positions["main"]["col_splitter_sizes"] = self.ui.col_splitter.sizes()

        if not self.mdi:
            return positions

        tabbed = self.ui.mdiArea.viewMode() == QtWidgets.QMdiArea.ViewMode.TabbedView
        positions["view_mode"] = "tab" if tabbed else "subwindow"

        positions["log"] = win_state_from_subwin(self.logging_subwin)
        positions["console"] = win_state_from_subwin(self.console_subwin)

        for name, M in self.measurements.items():
            if M.subwin is not None:
                positions[f"measurement/{name}"] = win_state_from_subwin(M.subwin)
            elif name in self._pending_win_states:
                positions[f"measurement/{name}"] = self._pending_win_states[name]

        return positions

    def save_window_positions_json(self, fname: str) -> None:
        if self._ui_only_call_unavailable("Saving window positions"):
            return
        positions = self.get_window_positions()
        self.save_window_positions_file(fname, positions)

    def save_window_positions_file(
        self,
        fname: str,
        positions: Dict[str, Any],
    ) -> None:
        with open(fname, "w") as outfile:
            json.dump(positions, outfile, indent=4)

    def read_window_positions_file(self, fname: str) -> Dict[str, Any]:
        with open(fname, "r") as infile:
            positions = json.load(infile)
        return positions if isinstance(positions, dict) else {}

    def load_window_positions_json(
        self, fname: str, adjust_main_window_size: bool = True
    ) -> None:
        if self._ui_only_call_unavailable("Loading window positions"):
            return
        positions = self.read_window_positions_file(fname)
        self.set_window_positions(positions, adjust_main_window_size)

    def window_positions_load_dialog(self) -> None:
        if self._ui_only_call_unavailable("Selecting a window-position file"):
            return
        fname, selectedFilter = QtWidgets.QFileDialog.getOpenFileName(
            self.ui, "Open Window Position file", "", "position File (*.json)"
        )
        self.load_window_positions_json(fname, adjust_main_window_size=True)

    def window_positions_save_dialog(self) -> None:
        """Opens a save as ini dialogue in the app user interface."""
        if self._ui_only_call_unavailable("Saving a window-position file"):
            return
        fname, selectedFilter = QtWidgets.QFileDialog.getSaveFileName(
            self.ui, "Save Window Position file", "", "position File (*.json)"
        )
        if fname:
            self.save_window_positions_json(fname)

    def load_measurement_data_dialog(self) -> None:
        """Opens a load measurement data dialogue in the app user interface"""
        if self._ui_only_call_unavailable("Selecting measurement data"):
            return
        fname, selectedFilter = QtWidgets.QFileDialog.getOpenFileName(
            self.ui,
            "Open Measurement Data file",
            "",
            "Measurement Data File (*.h5)",
        )
        self.load_measurement_data(fname)

    def generate_data_path(
        self, measurement: MeasurementProtocol, ext: str, t: float = None
    ) -> Path:
        if t is None:
            t = time.time()
        f = self.settings["data_fname_format"].format(
            app=self,
            measurement=measurement,
            timestamp=datetime.datetime.fromtimestamp(t),
            ext=ext,
        )
        return Path(self.settings["save_dir"]) / f

    def propose_settings_values_from_file(self, fname: str = None) -> None:
        """
        Adds to proposed_values of LQs.
        """
        if fname is None:
            fname = self.settings["propose_from_file"]
        path = Path(fname)
        if not path.exists() or path.suffix not in (".ini", ".h5"):
            return
        settings = self.read_settings_file(path)
        self.propose_settings_values(path.name, settings)

    def launch_browser(self, url: str) -> None:
        QtGui.QDesktopServices.openUrl(QtCore.QUrl(url))

    def on_about(self) -> None:
        if self._ui_only_call_unavailable("Showing About ScopeFoundry"):
            return
        with open(self.this_path / "README.md") as f:
            markdown = f.read().replace(
                "ScopeFoundry", f"ScopeFoundry ({get_scopefoundry_version()})", 1
            )

        readme = QtWidgets.QTextEdit()
        readme.setMarkdown(markdown)

        dialog = QtWidgets.QDialog()
        layout = QtWidgets.QVBoxLayout()
        layout.addWidget(readme)
        dialog.setLayout(layout)
        dialog.exec_()

    def on_drag_on_app_widget(self, event: QtGui.QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            fname = Path([u.toLocalFile() for u in event.mimeData().urls()][0])
            if fname.suffix in (".ini", ".h5"):
                if event.modifiers() == QtCore.Qt.KeyboardModifier.ControlModifier:
                    event.setDropAction(QtCore.Qt.DropAction.CopyAction)
                    self.show_status_bar_msg("drop to load settings")
                else:
                    event.setDropAction(QtCore.Qt.DropAction.LinkAction)
                    self.show_status_bar_msg(
                        "hold ctrl key to load settings - otherwise values are proposed only."
                    )
                event.accept()
                return
        event.ignore()

    def on_drop_on_app_widget(self, event: QtGui.QDropEvent) -> None:
        fname = Path([u.toLocalFile() for u in event.mimeData().urls()][0])
        if event.modifiers() == QtCore.Qt.KeyboardModifier.ControlModifier:
            self.settings_load_file(fname)
            self.load_measurement_data(fname)
        else:
            self.propose_settings_values_from_file(fname)

    def load_measurement_data(self, fname: str) -> None:
        if Path(fname).suffix == ".h5":
            self.load_h5_measurement_data(fname)

    def load_h5_measurement_data(self, fname):
        import h5py

        with h5py.File(fname, "r") as file:
            if "measurement" in file.attrs:
                mm_name = file.attrs["measurement"]
            else:
                mm_name = list(file["measurement"].keys())[0]
            m = file[f"measurement/{mm_name}"]

            if not mm_name in self.measurements:
                QtWidgets.QMessageBox.warning(
                    self.ui,
                    f"Cannot load data for measurement data",
                    f"your app does not have a measurement {mm_name} required to load {fname}",
                    buttons=QtWidgets.QMessageBox.StandardButton.Ok,
                )
                return
            measure = self.measurements[mm_name]

            raw_data = {}
            for k, v in m.items():
                if not isinstance(v, h5py.Dataset):
                    continue
                raw_data[k] = v[:]

        measure.load_data(raw_data)
        measure.update_display()
        self.bring_measure_ui_to_front(measure)

    def show_app_settings(self, tab: Optional[str] = None) -> None:
        if self._ui_only_call_unavailable("Showing Application Preferences"):
            return
        if hasattr(self, "recommendations_ui"):
            self.recommendations_ui.application.refresh_lightweight()
            self.recommendations_ui.update_preferences_indicator()
            self.recommendations_ui.start_update_probe()
        if not hasattr(self, "_app_settings_widget"):

            app_widget = new_widget(self)
            app_widget.setAcceptDrops(True)
            app_widget.dragEnterEvent = self.on_drag_on_app_widget
            app_widget.dropEvent = self.on_drop_on_app_widget
            app_widget.setObjectName("app_settings")

            save_btn = QtWidgets.QPushButton("save ...")
            save_btn.clicked.connect(self.settings_save_dialog)
            load_btn = QtWidgets.QPushButton("load ...")
            load_btn.clicked.connect(self.settings_load_dialog)
            hlayout = QtWidgets.QHBoxLayout()
            hlayout.addWidget(save_btn)
            hlayout.addWidget(load_btn)

            widget = self._app_settings_widget = QtWidgets.QWidget()
            widget.setSizePolicy(
                QtWidgets.QSizePolicy.Policy.MinimumExpanding,
                QtWidgets.QSizePolicy.Policy.MinimumExpanding,
            )
            widget.setWindowTitle("Preferences")
            widget.setWindowIcon(QtGui.QIcon(str(self.settings_icon_path)))
            layout = QtWidgets.QVBoxLayout(widget)

            preferences_layout = QtWidgets.QHBoxLayout()
            preferences_layout.setContentsMargins(0, 0, 0, 0)

            preference_list = self._app_preferences_list = QtWidgets.QListWidget()
            preference_list.setSelectionMode(
                QtWidgets.QAbstractItemView.SelectionMode.SingleSelection
            )
            preference_list.setMaximumWidth(220)
            preference_list.setMinimumWidth(180)

            preference_stack = self._app_preferences_stack = QtWidgets.QStackedWidget()
            preference_list.currentRowChanged.connect(preference_stack.setCurrentIndex)

            app_tab = QtWidgets.QWidget()
            app_layout = QtWidgets.QVBoxLayout(app_tab)
            app_layout.addWidget(app_widget)
            app_layout.addLayout(hlayout)
            app_layout.addStretch(1)
            preference_list.addItem("App settings")
            preference_stack.addWidget(app_tab)

            preference_list.addItem("Project")
            preference_stack.addWidget(
                self.recommendations_ui.new_project_preferences_widget()
            )

            file_loading_tab = QtWidgets.QWidget()
            file_loading_layout = QtWidgets.QVBoxLayout(file_loading_tab)
            file_loading_layout.addWidget(self.configuration_handler.new_widget())
            file_loading_layout.addWidget(
                self.configuration_handler.new_setting_mappings_widget()
            )
            preference_list.addItem("File loading")
            preference_stack.addWidget(file_loading_tab)

            components_tab = QtWidgets.QWidget()
            components_layout = QtWidgets.QVBoxLayout(components_tab)
            from .component_picker import ComponentPicker

            component_picker = ComponentPicker(self.dynamic_components)
            components_layout.addWidget(component_picker)
            preference_list.addItem("Add or remove components")
            preference_stack.addWidget(components_tab)

            preference_list.addItem("Profiles")
            preference_stack.addWidget(self.profile_ui.new_preferences_widget())

            preference_list.addItem("Recommendations")
            preference_stack.addWidget(
                self.recommendations_ui.new_recommendations_preferences_widget()
            )

            preferences_layout.addWidget(preference_list)
            preferences_layout.addWidget(preference_stack, 1)
            layout.addLayout(preferences_layout)
            preference_list.setCurrentRow(0)

        if tab == "project":
            self._app_preferences_list.setCurrentRow(1)
        elif tab == "file-loading":
            self._app_preferences_list.setCurrentRow(2)
        elif tab == "components":
            self._app_preferences_list.setCurrentRow(3)
        elif tab == "profiles":
            self._app_preferences_list.setCurrentRow(4)
        elif tab == "recommendations":
            self._app_preferences_list.setCurrentRow(5)
            self.recommendations_ui.refresh_recommendations_preferences()

        self._app_settings_widget.show()

    def start_tools(self, page: str = "Welcome") -> None:
        project_folder = None
        try:
            project_folder = self.configuration_handler.get_project_folder()
        except (OSError, ValueError, AttributeError):
            project_folder = None

        if project_folder is None:
            implementation_path = Path(self.implementation_path).expanduser().resolve()
            marker = Path(".scopefoundry") / "tools.ini"
            for candidate in (implementation_path, *implementation_path.parents):
                if (candidate / marker).is_file():
                    project_folder = candidate
                    break
            if project_folder is None:
                project_folder = implementation_path

        project_folder = Path(project_folder).expanduser().resolve()
        subprocess.Popen(
            [
                sys.executable,
                "-m",
                "ScopeFoundry",
                "tools",
                "--project-folder",
                str(project_folder),
                "--page",
                page,
            ],
            cwd=str(project_folder),
            close_fds=True,
            start_new_session=True,
        )

    def _add_docs_to_help_menu(self):
        cmenu = self.ui.menuHelp
        init_docs_path(self.docs_path, self.settings)
        pairs = itemize_launchers(self.docs_path, self.launch_browser)
        if pairs:
            cmenu.addSeparator()
            for name, func in pairs:
                cmenu.addAction(name, func)
