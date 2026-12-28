import datetime
import html
import inspect
import json
import logging
import os
import subprocess
import sys
import time
import warnings


from functools import partial
from pathlib import Path
from typing import Any, Dict, List, Optional, Protocol, Tuple
from qtpy import QtCore, QtGui, QtWidgets

from .auto_color import auto_color
from .console_widget import shutdown_console_widget
from .base_app import EventFilter, WRITE_RES, get_missing_component
from .configuration_handler import ConfigurationHandler
from .profile_manager import ProfileManager
from .state_history import StateHistoryManager

from .logging_handlers import (
    StatusBarHandler,
    new_log_file_handler,
    new_consol_handler,
)
from .show_io_report_dialog import show_io_report_dialog
from ..presentations import (
    create_presentation,
    Presentation,
    resolve_presentation,
)


from .. import h5_io, ini_io

from ..component_collection import ComponentCollection
from ..helper_funcs import (
    find_matches,
    get_child_file,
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
    subwin: object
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


RESTART_EXIT_CODE = 75


class BaseMicroscopeApp(QtCore.QObject):
    """Application lifecycle supporting normal and UI-less startup."""

    name = "ScopeFoundry"
    # Deprecated: True selects MDI Presentation; False selects Detached Presentation, None defers to presentation argument.
    mdi = None
    no_ui = False
    presentation = Presentation.MDI
    colorize_components = False

    hardware_added = QtCore.Signal(object)
    hardware_removed = QtCore.Signal(object)
    measurement_added = QtCore.Signal(object)
    measurement_removed = QtCore.Signal(object)

    def __init__(self, argv: Optional[List[str]] = None, **kwargs: Any) -> None:
        """Initialize from argv, recognizing UI and presentation options."""
        super().__init__()
        for removed_option in ("mdi", "no_ui", "presentation"):
            if removed_option in kwargs:
                raise TypeError(
                    f"{removed_option!r} is not a constructor option; "
                    "use command-line arguments"
                )
        argv = list(argv or ())

        self.no_ui = bool(type(self).no_ui or "--no_ui" in argv or "--no-ui" in argv)
        enable_console_argument = (
            "--enable_console" in argv or "--enable-console" in argv
        )
        presentation_argument = None
        filtered_argv = []
        index = 0
        while index < len(argv):
            argument = argv[index]
            if argument == "--no_ui" or argument == "--no-ui":
                index += 1
                continue
            if argument == "--enable_console" or argument == "--enable-console":
                index += 1
                continue
            if argument == "--presentation":
                if index + 1 >= len(argv):
                    raise ValueError("--presentation requires a value")
                if presentation_argument is not None:
                    raise ValueError("Specify --presentation only once")
                presentation_argument = argv[index + 1]
                index += 2
                continue
            filtered_argv.append(argument)
            index += 1
        argv = filtered_argv
        self.enable_console = bool(
            not self.no_ui
            and (enable_console_argument or kwargs.get("enable_console", False))
        )
        self.presentation = resolve_presentation(
            (
                Presentation.MDI
                if self.mdi is True
                else (
                    Presentation.DETACHED
                    if self.mdi is False
                    else presentation_argument
                )
            ),
            type(self).presentation,
        )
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
            self._setup_qtapp(argv)
            self.q_object = QtCore.QObject()
            self._setup_logging_core()
            self.status_actions = {}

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
            self._setup_consol_logging()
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
            self._restart_requested = False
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
            self._presentation = create_presentation(self, self.presentation)
            self._presentation.initialize_ui()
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
                if getattr(self, "_presentation", None) is not None:
                    self._presentation.hide_initial_auxiliary_panels()
            if os.environ.pop("SCOPEFOUNDRY_RESTART", ""):
                entries = self.state_history.entry_paths()
                if entries:
                    _, snapshot_path = entries[-1]
                    self.state_history.restore_snapshot(
                        snapshot_path.name,
                        restore_window_positions=not self.no_ui,
                    )
        except Exception:
            self._initialization_phase = "failed"
            raise
        self._initialization_phase = "ready"

    def _finalize_component_ui(self) -> None:
        self.favorites_widget.refresh_widgets()
        self._presentation.refresh_quickaccess()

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
        if hasattr(self.qtapp, "setApplicationDisplayName"):
            self.qtapp.setApplicationDisplayName(self.name)

    @property
    def this_path(self) -> Path:
        return Path(__file__).parent.parent

    @property
    def this_filename(self) -> str:
        return Path(__file__).name

    @property
    def ui(self):
        if getattr(self, "no_ui", False):
            raise AttributeError("BaseMicroscopeApp has no ui in no-UI mode")
        warnings.warn(
            "BaseMicroscopeApp.ui is deprecated; use the Presentation API",
            DeprecationWarning,
            stacklevel=2,
        )
        presentation = getattr(self, "_presentation", None)
        return getattr(presentation, "main_window", None)

    @ui.setter
    def ui(self, value):
        warnings.warn(
            "Setting BaseMicroscopeApp.ui is deprecated",
            DeprecationWarning,
            stacklevel=2,
        )

    def setup_dark_mode_option(self, dark_mode: bool = None) -> None:
        presentation = getattr(self, "_presentation", None)
        if presentation is None:
            from ..presentations.mdi import MdiPresentationShell

            presentation = MdiPresentationShell(self)
        presentation.setup_dark_mode(dark_mode)

    def set_color_scheme(self, choice: int) -> None:
        scheme = {c.value: c for c in QtCore.Qt.ColorScheme}[choice]
        self.qtapp.styleHints().setColorScheme(scheme)

    def close(self) -> None:
        try:
            self._prepare_for_close()
        finally:
            self._cleanup_resources()

    def _resolve_restart_project_folder(self) -> Path:
        try:
            project_folder = self.configuration_handler.get_project_folder()
        except (OSError, ValueError, AttributeError):
            project_folder = None

        if project_folder is None:
            implementation_path = (
                Path(getattr(self, "implementation_path", Path.cwd()))
                .expanduser()
                .resolve()
            )
            marker = Path(".scopefoundry") / "tools.ini"
            for candidate in (implementation_path, *implementation_path.parents):
                if (candidate / marker).is_file():
                    project_folder = candidate
                    break
            if project_folder is None:
                project_folder = implementation_path

        return Path(project_folder).expanduser().resolve()

    def _derive_restart_module_name(self, project_folder: Path) -> Optional[str]:
        implementation_file = getattr(self, "implementation_file", None)
        if implementation_file is None:
            return None

        implementation_file = Path(implementation_file).expanduser().resolve()
        implementation_path = implementation_file.parent
        try:
            relative_path = implementation_path.relative_to(project_folder)
        except ValueError:
            relative_path = Path()

        if implementation_file.name == "__init__.py":
            parts = (
                list(relative_path.parts) + [implementation_path.name]
                if relative_path.parts
                else [implementation_path.name]
            )
        else:
            parts = list(relative_path.parts) + [implementation_file.stem]

        return ".".join(part.replace("-", "_") for part in parts) or None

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
            logging.getLogger().removeHandler(status_bar_handler)
            status_bar_handler.close()
            self._status_bar_handler = None

        consol_handler = getattr(self, "_consol_handler", None)
        if consol_handler is not None:
            logging.getLogger().removeHandler(consol_handler)
            consol_handler.close()
            self._consol_handler = None

        root_logger = logging.getLogger()
        handlers = (getattr(self, "log_file_handler", None),)
        for handler in dict.fromkeys(
            handler for handler in handlers if handler is not None
        ):
            root_logger.removeHandler(handler)
            handler.close()
        presentation = getattr(self, "_presentation", None)
        if presentation is not None:
            presentation.teardown_resources()
        for widget_name in ("console_widget",):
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
        presentation = getattr(self, "_presentation", None)
        if presentation is not None:
            presentation.teardown_ui()

    def exec_(self) -> int:
        try:
            exit_code = self.qtapp.exec_()
        finally:
            self.close()

        if getattr(self, "_restart_requested", False):
            env = os.environ.copy()
            env["SCOPEFOUNDRY_RESTART"] = "1"
            project_folder = self._resolve_restart_project_folder()
            os.chdir(project_folder)
            original_argv = getattr(sys, "orig_argv", None)
            if original_argv:
                original_tail = list(original_argv)[1:]
                if (
                    original_tail
                    and original_tail[0] not in ("-m", "-c")
                    and str(original_tail[0]).endswith(".py")
                ):
                    module_name = self._derive_restart_module_name(project_folder)
                    if module_name:
                        argv = [sys.executable, "-m", module_name, *original_tail[1:]]
                    else:
                        argv = [sys.executable, *original_tail]
                else:
                    argv = [sys.executable, *original_tail]
            else:
                implementation_file = getattr(
                    self,
                    "implementation_file",
                    Path(sys.argv[0]),
                )
                argv = [sys.executable, str(implementation_file)]
                argv.extend(sys.argv[1:])
            try:
                os.execve(sys.executable, argv, env)
            except OSError as error:
                if hasattr(self, "log"):
                    self.log.error(
                        f"Could not replace the Application process: {error}"
                    )
            return RESTART_EXIT_CODE

        return exit_code

    def restart(self) -> bool:
        """Request a clean Application restart after the event loop and resources close."""
        if getattr(self, "_restart_requested", False):
            return False

        self._restart_requested = True
        QtWidgets.QApplication.quit()
        return True

    def setup_console_widget(self, kernel: Any = None) -> QtWidgets.QWidget:
        presentation = getattr(self, "_presentation", None)
        if presentation is None:
            from ..presentations.mdi import MdiPresentationShell

            presentation = MdiPresentationShell(self)
        return presentation.setup_console(kernel)

    def _setup_logging_core(self) -> None:
        self.log = get_logger_from_class(self)
        self.log.setLevel(logging.INFO)
        logging.basicConfig(level=logging.WARN)
        logging.getLogger("traitlets").setLevel(logging.WARN)
        logging.getLogger("ipykernel.inprocess").setLevel(logging.WARN)
        logging.getLogger("LoggedQuantity").setLevel(logging.WARN)
        logging.getLogger("PyQt5").setLevel(logging.ERROR)
        logging.getLogger("PyQt6").setLevel(logging.ERROR)
        logging.getLogger("PySide6").setLevel(logging.ERROR)
        logging.getLogger("Qt").setLevel(logging.ERROR)
        self._logging_core_initialized = True

    def setup_logging(self) -> None:
        """Initialize logging."""
        if not hasattr(self, "log"):
            self.log = logging.getLogger(self.__class__.__name__)
        if not hasattr(self, "_logging_core_initialized"):
            self._setup_logging_core()

    def _setup_logging_ui(self) -> None:
        """Logging UI setup hook kept for presentation initialization compatibility."""

    def settings_save_ini_ask(self, dir: str = None, save_ro: bool = True) -> str:
        if self._ui_only_call_unavailable("Selecting a Settings file to save"):
            return ""
        fname, _ = QtWidgets.QFileDialog.getSaveFileName(
            self._presentation.dialog_parent(),
            caption="Save Settings",
            dir="",
            filter="Settings (*.ini)",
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
        self.log.info(f"proposed settings values {name}")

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
        self.operations.set_shortcut_parent(self._presentation.dialog_parent())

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

        index = list(self.hardware).index(hw.name)
        SubtreeManager(self.hw_tree, hw, index=index)
        hw.operations.set_shortcut_parent(self._presentation.dialog_parent())

    def _on_hardware_removed_ui(self, hw: HardwareProtocol) -> None:
        for subtree_manager in list(hw._subtree_managers_):
            subtree_manager.cleanup()
        hw._subtree_managers_.clear()

    def _on_measurement_added_ui(self, measure: MeasurementProtocol) -> None:
        from ..dynamical_widgets.tree_widget import SubtreeManager

        index = list(self.measurements).index(measure.name)
        SubtreeManager(self.mm_tree, measure, index=index)
        measure.operations.set_shortcut_parent(self._presentation.dialog_parent())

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
                panel_id = f"mm/{name}"
                if self._presentation.panel_exists(panel_id):
                    self._presentation.remove_panel(panel_id)
                    measure.subwin = None
                else:
                    ui.close()
                    ui.deleteLater()
            del self._loaded_measure_uis[name]

        self._pending_win_states.pop(name, None)
        view_menu = self.menu_registry.ensure_menu("window", "View")
        for action in view_menu.actions():
            if action.text() == name:
                view_menu.removeAction(action)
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
                self._presentation.dialog_parent(),
                "Component reload failed",
                str(error),
            )
            return
        self.show_status_bar_msg(f"Reloaded component {replacement.name}", 5000)

    def _setup_log_file_handler(self) -> None:
        enabled = self.configuration_handler.get_config_value(
            "file_logging_enabled", True
        )
        level_name = self.configuration_handler.get_config_value(
            "file_logging_level", "INFO"
        )
        if not isinstance(enabled, bool):
            enabled = True
        if level_name not in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"):
            level_name = "INFO"
        self._apply_file_logging(enabled, level_name)

    def _apply_file_logging(self, enabled: bool, level_name: str) -> None:
        root_logger = logging.getLogger()
        handler = getattr(self, "log_file_handler", None)
        if handler is not None:
            root_logger.removeHandler(handler)
            handler.close()
            self.log_file_handler = None
        if not enabled:
            return
        log_path = self.working_dir / "log"
        if not log_path.is_dir():
            log_path.mkdir(parents=True)
        _fname = f"{self.name}_log_{datetime.datetime.now():%y%m%d_%H%M%S}.txt"
        self.log_file_handler = new_log_file_handler(
            log_path / _fname,
            getattr(logging, level_name),
        )
        logging.getLogger().addHandler(self.log_file_handler)

    def set_file_logging_enabled(self, enabled: bool) -> None:
        level_name = self.configuration_handler.get_config_value(
            "file_logging_level", "INFO"
        )
        self.configuration_handler.set_config_value(
            "file_logging_enabled", bool(enabled)
        )
        self._apply_file_logging(bool(enabled), level_name)

    def set_file_logging_level(self, level_name: str) -> None:
        if level_name not in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"):
            level_name = "INFO"
        enabled = self.configuration_handler.get_config_value(
            "file_logging_enabled", True
        )
        self.configuration_handler.set_config_value("file_logging_level", level_name)
        self._apply_file_logging(bool(enabled), level_name)

    def _setup_consol_logging(self) -> None:
        configuration_handler = getattr(self, "configuration_handler", None)
        if configuration_handler is None:
            enabled = False
            level_name = "DEBUG"
        else:
            enabled = configuration_handler.get_config_value(
                "consol_logging_enabled", False
            )
            level_name = configuration_handler.get_config_value(
                "consol_logging_level", "DEBUG"
            )
        if not isinstance(enabled, bool):
            enabled = False
        if level_name not in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"):
            level_name = "DEBUG"
        self._apply_consol_logging(enabled, level_name)

    def _apply_consol_logging(self, enabled: bool, level_name: str) -> None:
        root_logger = logging.getLogger()
        handler = getattr(self, "_consol_handler", None)
        if not enabled:
            if handler is not None:
                root_logger.removeHandler(handler)
                handler.close()
                self._consol_handler = None
            return
        level = getattr(logging, level_name)
        if handler is None:
            handler = new_consol_handler(level)
            root_logger.addHandler(handler)
        else:
            handler.setLevel(level)
            if handler not in root_logger.handlers:
                root_logger.addHandler(handler)
        print(f"Consol logging applied: enabled={enabled}, level={level_name}")
        self._consol_handler = handler

    def set_consol_logging_enabled(self, enabled: bool) -> None:
        level_name = self.configuration_handler.get_config_value(
            "consol_logging_level", "DEBUG"
        )
        self.configuration_handler.set_config_value(
            "consol_logging_enabled", bool(enabled)
        )
        self._apply_consol_logging(bool(enabled), level_name)

    def set_consol_logging_level(self, level_name: str) -> None:
        if level_name not in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"):
            level_name = "DEBUG"
        enabled = self.configuration_handler.get_config_value(
            "consol_logging_enabled", False
        )
        self.configuration_handler.set_config_value("consol_logging_level", level_name)
        self._apply_consol_logging(bool(enabled), level_name)

    def _setup_status_bar_logging(self) -> None:
        enabled = self.configuration_handler.get_config_value(
            "status_bar_logging_enabled", True
        )
        level_name = self.configuration_handler.get_config_value(
            "status_bar_logging_level", "INFO"
        )
        if not isinstance(enabled, bool):
            enabled = True
        if level_name not in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"):
            level_name = "INFO"
        self._apply_status_bar_logging(enabled, level_name)

    def _apply_status_bar_logging(self, enabled: bool, level_name: str) -> None:
        root_logger = logging.getLogger()
        handler = getattr(self, "_status_bar_handler", None)
        if handler is not None:
            root_logger.removeHandler(handler)
            handler.close()
            self._status_bar_handler = None

        if not enabled:
            self._presentation.clear_status_bar()
            self._presentation.set_status_bar_style("")
            label = getattr(self, "_status_bar_message_label", None)
            if label is not None:
                label.set_rich_text("")
            return

        handler = StatusBarHandler(
            getattr(logging, level_name),
            lambda msg: self.show_status_bar_msg(msg, 0),
        )
        root_logger.addHandler(handler)
        self._status_bar_handler = handler

    def set_status_bar_logging_enabled(self, enabled: bool) -> None:
        level_name = self.configuration_handler.get_config_value(
            "status_bar_logging_level", "INFO"
        )
        self.configuration_handler.set_config_value(
            "status_bar_logging_enabled", bool(enabled)
        )
        self._apply_status_bar_logging(bool(enabled), level_name)

    def set_status_bar_logging_level(self, level_name: str) -> None:
        if level_name not in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"):
            level_name = "INFO"
        enabled = self.configuration_handler.get_config_value(
            "status_bar_logging_enabled", True
        )
        self.configuration_handler.set_config_value(
            "status_bar_logging_level", level_name
        )
        self._apply_status_bar_logging(bool(enabled), level_name)

    def show_status_bar_msg(self, msg: str, timeout: int = 2000) -> None:
        if self._ui_only_call_unavailable("Status-bar messages"):
            return
        rich_text = self._format_status_bar_message(msg)
        label = self._presentation.set_status_bar_message(rich_text)

        generation = getattr(self, "_status_bar_message_generation", 0) + 1
        self._status_bar_message_generation = generation
        if timeout:
            QtCore.QTimer.singleShot(
                timeout,
                lambda: (
                    label.set_rich_text("")
                    if getattr(self, "_status_bar_message_generation", 0) == generation
                    else None
                ),
            )

    @staticmethod
    def _status_bar_message_max_width(window_width: int) -> int:
        return max(0, int(window_width * 0.95))

    @staticmethod
    def _format_status_bar_message(msg: str) -> str:
        severity_colors = {
            "DEBUG": "#6C757D",
            "INFO": "#0078D4",
            "WARNING": "#B26A00",
            "ERROR": "#C62828",
            "CRITICAL": "#8B0000",
        }
        severity = next(
            (level for level in severity_colors if msg.startswith(f"{level} | ")),
            None,
        )
        if severity is None:
            return html.escape(msg)
        remainder = msg[len(severity) :]
        return (
            f'<span style="color:{severity_colors[severity]};">'
            f"{html.escape(severity)}</span>"
            f"{html.escape(remainder)}"
        )

    def _show_console(self, checked: bool = False) -> None:
        if self.no_ui:
            return
        if getattr(self, "console_widget", None) is None:
            self.enable_console = True
            self.setup_console_widget()
        if getattr(self, "console_widget", None) is None:
            return
        if not self._presentation.panel_exists("console"):
            panel = self._presentation.add_panel(
                "console",
                "Console",
                self.console_widget,
            )
            self.console_subwin = panel
        self._presentation.show_panel("console")

    def _on_measure_hidden_changed(self, measure: MeasurementProtocol, hidden) -> None:
        """Hiding only hides the window; ui and subwin stay alive."""
        if getattr(self._presentation, "main_window", None) is None:
            return
        panel_id = f"mm/{measure.name}"
        if hidden:
            self._presentation.hide_panel(panel_id)
            return
        ui = self.load_measure_ui(measure)
        panel = self._presentation.get_panel(panel_id)
        if panel is not None:
            panel.show()

    def _load_all_measure_uis(self) -> None:
        for measure in self.measurements.values():
            if not measure.settings["hidden"]:
                self.load_measure_ui(measure)
        action = self.menu_registry.actions.get("load_all_measurement_uis")
        if action is not None:
            action.setVisible(False)

    def _setup_ui_menu_bar(self) -> None:
        registry = self.menu_registry

        registry.add_submenu_action(
            "file",
            "legacy",
            "set_data_dir",
            "Set Data Save Directory ...",
            callback=self.save_dir.file_browser,
            shortcut="Ctrl+D",
        )
        registry.add_submenu_action(
            "file",
            "legacy",
            "load_ini",
            "&Load Settings ...",
            callback=self.settings_load_dialog,
            shortcut="Ctrl+O",
        )
        registry.add_submenu_action(
            "file",
            "legacy",
            "auto_save_ini",
            "Save Settings",
            callback=self.settings_auto_save_ini,
            shortcut="Ctrl+S",
        )
        registry.add_submenu_action(
            "file",
            "legacy",
            "save_ini",
            "&Save Settings As ...",
            callback=self.settings_save_dialog,
            shortcut="Ctrl+Shift+S",
        )
        registry.add_submenu_action(
            "file",
            "legacy",
            "load_last",
            "Load last Settings",
            callback=self.settings_load_last,
        )
        registry.add_separator("file")
        registry.add_action(
            "file",
            "load_measurement_data",
            "Load Measurement data",
            callback=self.load_measurement_data_dialog,
        )
        preferences_action = registry.add_action(
            "file",
            "show_settings",
            "Preferences",
            callback=lambda _checked=False: self.show_app_settings(),
        )
        preferences_action.setMenuRole(QtGui.QAction.MenuRole.PreferencesRole)
        registry.add_action(
            "file",
            "propose_from_file",
            "Inspect file",
            callback=self.settings.get_lq("propose_from_file").file_browser,
        )

        console_action = registry.add_action(
            "window",
            "console",
            "&Console ",
            callback=self._show_console,
            shortcut="Alt+C",
        )
        registry.add_separator("file")
        registry.add_submenu_action(
            "file",
            "scopefoundry_tools",
            "new_app",
            "new app",
            callback=partial(self.start_tools, "new app"),
        )
        registry.add_submenu_action(
            "file",
            "scopefoundry_tools",
            "new_hardware",
            "new hardware",
            callback=partial(self.start_tools, "new hardware"),
        )
        registry.add_submenu_action(
            "file",
            "scopefoundry_tools",
            "new_measurement",
            "new measurement",
            callback=partial(self.start_tools, "new measurement"),
        )
        registry.add_submenu_action(
            "file",
            "scopefoundry_tools",
            "publish_hardware",
            "publish hardware",
            callback=partial(self.start_tools, "publish HW on GitHub"),
        )

        registry.add_action(
            "help",
            "docs",
            "ScopeFoundry Docs",
            callback=partial(
                self.launch_browser,
                url="https://www.scopefoundry.org/docs",
            ),
            shortcut="Alt+F",
        )
        registry.setup_help_docs(self.docs_path, self.settings)
        registry.add_separator("help")
        registry.add_action(
            "help",
            "about",
            "About",
            callback=self.on_about,
        )

        self.profile_ui.setup_menu(self.menu_registry)
        self._presentation.install_menu_actions()
        self._presentation.setup_status_bar_buttons()

    def _post_setup_ui_quickaccess(self) -> None:
        self._presentation.setup_quickaccess()

    def show(self) -> None:
        """Tells Qt to show the user interface"""
        if self._ui_only_call_unavailable("Showing the main window"):
            return
        self._presentation.show()

    def bring_measure_ui_to_front(self, measure: MeasurementProtocol) -> None:
        if self._ui_only_call_unavailable("Showing a Measurement UI"):
            return
        self.load_measure_ui(measure)
        ui = self._loaded_measure_uis.get(measure.name, None)
        if ui is None:
            return
        panel_id = f"mm/{measure.name}"
        self._presentation.show_panel(panel_id)

    def load_measure_ui(self, measure: MeasurementProtocol) -> QtWidgets.QWidget:
        """Idempotently builds the UI and adds it to the selected Panel Host."""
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

        ui = self._loaded_measure_uis[name]
        panel_id = f"mm/{name}"
        if ui is not None and not self._presentation.panel_exists(panel_id):
            measure.subwin = self._presentation.add_panel(
                panel_id, name, ui, measure.color
            )
        return ui

    def add_quickbar(self, widget: QtWidgets.QWidget) -> QtWidgets.QWidget:
        if self._ui_only_call_unavailable("Adding a quickbar"):
            return None
        self.quickbar = widget
        self._presentation.refresh_quickaccess()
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
        action_definition = f"Connect hw/{hw.name}"
        self.status_actions[action_definition] = lambda hw=hw: (
            hw.connected.update_value(True) if not hw.is_connected else None
        )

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
        self.status_actions.pop(f"Connect hw/{name}", None)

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
        if not getattr(self, "no_ui", False) and not measure.settings["hidden"]:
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
        return self._presentation.settings_select_file()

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
            self._presentation.dialog_parent(),
            "Save Settings file",
            "",
            "Settings File (*.ini)",
        )
        if fname:
            self.settings_save_ini(fname)

    def settings_load_dialog(self) -> str:
        """Select and load a settings file using the standard file picker."""
        return self._presentation.settings_load_dialog()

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

    def set_window_positions(
        self, positions: Dict[str, Any], adjust_main_window_size: bool = True
    ) -> None:
        if self._ui_only_call_unavailable("Restoring window positions"):
            return
        self._presentation.restore_state(
            positions,
            adjust_main_window_size=adjust_main_window_size,
        )

    def get_window_positions(self) -> Dict[str, Any]:
        if self._ui_only_call_unavailable("Reading window positions"):
            return {}
        return self._presentation.capture_state()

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
        self._presentation.window_positions_load_dialog()

    def window_positions_save_dialog(self) -> None:
        """Opens a save as ini dialogue in the app user interface."""
        self._presentation.window_positions_save_dialog()

    def load_measurement_data_dialog(self) -> None:
        """Opens a load measurement data dialogue in the app user interface"""
        self._presentation.load_measurement_data_dialog()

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
        self._presentation.on_about()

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
                    self._presentation.dialog_parent(),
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
        self._presentation.show_app_settings(tab)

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
