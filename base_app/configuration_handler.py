import json
import os
import stat
import tempfile
from functools import partial
from typing import Any, Dict, List
from pathlib import Path

from qtpy import QtCore, QtWidgets

VERSION = "241"  # Change this when the configuration format changes to the ScopeFoundry release version
NEVER = "never"
MODERATE = "moderate"
STRICT = "strict"
SETTINGS_LOADING_REPORTING_OPTIONS = [NEVER, MODERATE, STRICT]
FILE_LOADING_OPTIONS = ("skip_protected_settings", "settings_loading_reporting")
STATUS_BAR_LOGGING_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")


class ConfigurationHandler(QtCore.QObject):
    """Manage .scopefoundry file-loading options and their persistent controls.

    The JSON keys ``skip_protected_settings`` and
    ``settings_loading_reporting`` default to true and ``moderate``. Reporting
    can also be ``never`` or ``strict``. These options are not profile settings.
    """

    skip_protected_settings_changed = QtCore.Signal(bool)
    settings_loading_reporting_changed = QtCore.Signal(str)
    status_bar_logging_enabled_changed = QtCore.Signal(bool)
    status_bar_logging_level_changed = QtCore.Signal(str)
    consol_logging_enabled_changed = QtCore.Signal(bool)
    consol_logging_level_changed = QtCore.Signal(str)

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.skip_protected_settings = True
        self.settings_loading_reporting = MODERATE
        self._load_file_loading_config()
        self._ensure_config_exists()

    def _read_config(self) -> Dict[str, Any]:
        config = json.loads(self.app.microscope_config_path.read_text(encoding="utf-8"))
        if not isinstance(config, dict):
            raise ValueError("Microscope configuration must be a JSON object")
        return config

    def load_config(self) -> Dict[str, Any]:
        """Read configuration using the app's existing defaults if unavailable."""
        try:
            return self._read_config()
        except FileNotFoundError:
            return self._default_configs()
        except (OSError, ValueError) as error:
            self.app.log.error(
                "Could not load microscope configuration %s: %s",
                self.app.microscope_config_path,
                error,
            )
            return self._default_configs()

    @staticmethod
    def _default_configs() -> dict:
        return {
            "skip_protected_settings": True,
            "settings_loading_reporting": MODERATE,
            "consol_logging_enabled": False,
            "consol_logging_level": "DEBUG",
            "file_logging_enabled": True,
            "file_logging_level": "INFO",
            "status_bar_logging_enabled": True,
            "status_bar_logging_level": "INFO",
            "startup_profile": "",
            "dynamic_components": [
                {
                    "source": "builtin",
                    "module": "ScopeFoundry.h5_analyze_with_ipynb.ipynb_analysis_measure",
                    "class_name": "IpynbAnalysisMeasurement",
                    "kind": "measurement",
                    "measurement_options": {
                        "initially_hidden": True,
                        "unhide_on_connection": None,
                    },
                }
            ],
            "ignored_missing_settings": [],
            "setting_path_mappings": {
                "app/ipynb_option": "mm/ipynb_analysis/ipynb_option"
            },
            "configuration_format_version": VERSION,
        }

    def _ensure_config_exists(self) -> None:
        if self.app.microscope_config_path.exists():
            return
        try:
            initial_config = self._default_configs()
            self.save_config(initial_config)
        except OSError as error:
            log = getattr(self.app, "log", None)
            if log is not None:
                log.error(
                    "Could not create microscope configuration %s: %s",
                    self.app.microscope_config_path,
                    error,
                )

    def save_config(self, config: Dict[str, Any]) -> None:
        path = self.app.microscope_config_path
        path.parent.mkdir(parents=True, exist_ok=True)
        data = json.dumps(config, indent=2) + "\n"
        fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as file:
                file.write(data)
            if path.exists():
                os.chmod(temporary, stat.S_IMODE(path.stat().st_mode))
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def _load_file_loading_config(self) -> None:
        try:
            config = self._read_config()
        except FileNotFoundError:
            return
        except (OSError, ValueError) as error:
            self.app.log.error(
                "Could not load microscope configuration %s: %s",
                self.app.microscope_config_path,
                error,
            )
            return
        for name in FILE_LOADING_OPTIONS:
            if name in config:
                try:
                    self._validate_file_loading_config(name, config[name])
                except ValueError as error:
                    self.app.log.error("Invalid microscope configuration: %s", error)
                else:
                    setattr(self, name, config[name])

    @staticmethod
    def _validate_file_loading_config(name: str, value: Any) -> None:
        if name == "skip_protected_settings":
            valid = isinstance(value, bool)
        elif name == "settings_loading_reporting":
            valid = (
                isinstance(value, str) and value in SETTINGS_LOADING_REPORTING_OPTIONS
            )
        else:
            raise ValueError(f"Unknown file loading configuration: {name}")
        if not valid:
            raise ValueError(f"Invalid value for {name}: {value!r}")

    def set_file_loading_config(self, name: str, value: Any) -> None:
        """Persist a file-loading option before applying it to the running app."""
        self._validate_file_loading_config(name, value)
        try:
            config = self._read_config()
        except FileNotFoundError:
            config = {}
        config[name] = value
        self.save_config(config)
        setattr(self, name, value)
        getattr(self, f"{name}_changed").emit(value)

    def get_config_value(self, name: str, default: Any = None) -> Any:
        """Read one value from the microscope .scopefoundry configuration."""
        config = self.load_config()
        value = config.get(name, default)
        return value

    def set_config_value(self, name: str, value: Any) -> None:
        """Persist one value while preserving all other microscope settings."""
        try:
            config = self._read_config()
        except FileNotFoundError:
            config = {}
        config[name] = value
        self.save_config(config)
        signal = getattr(self, f"{name}_changed", None)
        if signal is not None:
            signal.emit(value)

    def get_project_folder(self) -> Path:
        """Resolve the explicit Application Project Folder association."""

        value = self.get_config_value("project_folder", "")
        if not isinstance(value, str) or not value.strip():
            return None
        implementation_path = Path(self.app.implementation_path).expanduser().resolve()
        direct = (implementation_path / value).expanduser().resolve()
        marker = direct / ".scopefoundry" / "tools.ini"
        if direct.is_dir() and marker.is_file():
            return direct

        marker_relative = Path(".scopefoundry") / "tools.ini"
        for ancestor in (implementation_path, *implementation_path.parents):
            candidate = (ancestor / value).expanduser().resolve()
            if candidate.is_dir() and (candidate / marker_relative).is_file():
                return candidate

        raise ValueError(
            f"Project Folder association is missing or invalid: {value}"
        )

    def set_project_folder(self, project_folder) -> None:
        """Set a normalized relative Project Folder association."""
        from pathlib import Path
        import os

        implementation_path = Path(self.app.implementation_path).expanduser().resolve()
        project_folder = Path(project_folder).expanduser().resolve()
        if not project_folder.is_dir():
            raise ValueError(f"Project Folder does not exist: {project_folder}")
        marker = project_folder / ".scopefoundry" / "tools.ini"
        if not marker.is_file():
            raise ValueError(
                f"Project Folder marker does not exist: {marker}"
            )
        relative = Path(os.path.relpath(project_folder, implementation_path)).as_posix()
        self.set_config_value("project_folder", relative)

    def update_config_values(self, values: Dict[str, Any]) -> None:
        """Persist multiple values in one read/write transaction."""
        try:
            config = self._read_config()
        except FileNotFoundError:
            config = {}
        config.update(values)
        self.save_config(config)

    def get_setting_path_mappings(self) -> Dict[str, str]:
        mappings = self.get_config_value("setting_path_mappings", {})
        return mappings if isinstance(mappings, dict) else {}

    def get_ignored_missing_settings(self) -> List[str]:
        ignored = self.get_config_value("ignored_missing_settings", [])
        return ignored if isinstance(ignored, list) else []

    def set_setting_path_mappings(self, mappings: Dict[str, str]) -> None:
        self.set_config_value("setting_path_mappings", mappings)

    def set_ignored_missing_settings(self, ignored: List[str]) -> None:
        self.set_config_value("ignored_missing_settings", ignored)

    def _change_file_loading_config(self, name: str, value: Any) -> None:
        if value == getattr(self, name):
            return
        if name == "skip_protected_settings" and not value:
            answer = QtWidgets.QMessageBox.question(
                self.app._presentation.dialog_parent(),
                "Enable protected setting writes?",
                "Loading a settings file can overwrite protected settings. "
                "This is discouraged. Enable this option?",
                QtWidgets.QMessageBox.StandardButton.Yes
                | QtWidgets.QMessageBox.StandardButton.No,
                QtWidgets.QMessageBox.StandardButton.No,
            )
            if answer != QtWidgets.QMessageBox.StandardButton.Yes:
                self.skip_protected_settings_changed.emit(self.skip_protected_settings)
                return
        try:
            self.set_file_loading_config(name, value)
        except (OSError, ValueError) as error:
            self.app.log.error("Could not save microscope configuration: %s", error)
            QtWidgets.QMessageBox.warning(
                self.app._presentation.dialog_parent(), "Could not save microscope configuration", str(error)
            )
            getattr(self, f"{name}_changed").emit(getattr(self, name))

    def new_reporting_widget(self) -> QtWidgets.QComboBox:
        combo = QtWidgets.QComboBox()
        combo.addItems(SETTINGS_LOADING_REPORTING_OPTIONS)
        combo.setCurrentText(self.settings_loading_reporting)
        combo.currentTextChanged.connect(
            partial(self._change_file_loading_config, "settings_loading_reporting")
        )
        self.settings_loading_reporting_changed.connect(combo.setCurrentText)
        combo.setToolTip("Stored in the microscope's .scopefoundry file.")
        return combo

    def new_widget(self) -> QtWidgets.QGroupBox:
        group = QtWidgets.QGroupBox("Loading settings from files")
        layout = QtWidgets.QFormLayout(group)
        protected = QtWidgets.QCheckBox()
        protected.setChecked(self.skip_protected_settings)
        protected.setToolTip(
            "Skip protected settings (🔒) when loading settings from files."
        )
        protected.toggled.connect(
            partial(self._change_file_loading_config, "skip_protected_settings")
        )
        self.skip_protected_settings_changed.connect(protected.setChecked)
        layout.addRow("Skip protected settings", protected)
        reporting = self.new_reporting_widget()
        reporting.setToolTip("""<b>Never:</b> never show a report. 
            <b>Moderate:</b> skip missing components and use saved mappings and ignores.<br> 
            <b>Strict:</b> report all missing settings.""")
        layout.addRow("reporting model", reporting)
        return group

    def new_setting_mappings_widget(self) -> QtWidgets.QGroupBox:
        group = QtWidgets.QGroupBox("Stored setting resolutions")
        layout = QtWidgets.QVBoxLayout(group)

        mappings = self.get_setting_path_mappings()
        layout.addWidget(QtWidgets.QLabel("Setting path mappings"))
        mapping_table = QtWidgets.QTableWidget(len(mappings), 3)
        mapping_table.setHorizontalHeaderLabels(["old path", "new path", ""])
        mapping_table.horizontalHeader().setStretchLastSection(True)
        mapping_table.setEditTriggers(
            QtWidgets.QAbstractItemView.DoubleClicked
            | QtWidgets.QAbstractItemView.EditKeyPressed
        )
        mapping_rows = {}

        def refresh_mappings():
            current = self.get_setting_path_mappings()
            mapping_table.blockSignals(True)
            mapping_table.setRowCount(len(current))
            mapping_rows.clear()
            for row, (old_path, new_path) in enumerate(sorted(current.items())):
                old_item = QtWidgets.QTableWidgetItem(old_path)
                old_item.setFlags(old_item.flags() & ~QtCore.Qt.ItemIsEditable)
                mapping_table.setItem(row, 0, old_item)
                mapping_table.setItem(row, 1, QtWidgets.QTableWidgetItem(new_path))
                remove = QtWidgets.QPushButton("Remove")
                mapping_rows[row] = (old_path, remove)
                remove.clicked.connect(
                    partial(self._remove_setting_mapping, old_path, mapping_table)
                )
                mapping_table.setCellWidget(row, 2, remove)
            mapping_table.blockSignals(False)
            mapping_table.resizeColumnsToContents()

        def mapping_changed(item):
            if item.column() != 1:
                return
            old_path = mapping_table.item(item.row(), 0).text()
            new_path = item.text().strip()
            current = self.get_setting_path_mappings()
            if new_path:
                current[old_path] = new_path
            else:
                current.pop(old_path, None)
            try:
                self.set_setting_path_mappings(current)
            except (OSError, ValueError) as error:
                self.app.log.error("Could not save setting path mappings: %s", error)

        mapping_table.itemChanged.connect(mapping_changed)
        refresh_mappings()
        layout.addWidget(mapping_table)

        layout.addWidget(QtWidgets.QLabel("Always ignored settings"))
        ignored_table = QtWidgets.QTableWidget(
            len(self.get_ignored_missing_settings()), 2
        )
        ignored_table.setHorizontalHeaderLabels(["setting path", ""])
        ignored_table.horizontalHeader().setStretchLastSection(True)

        def refresh_ignored():
            ignored = self.get_ignored_missing_settings()
            ignored_table.setRowCount(len(ignored))
            for row, path in enumerate(ignored):
                item = QtWidgets.QTableWidgetItem(path)
                item.setFlags(item.flags() & ~QtCore.Qt.ItemIsEditable)
                ignored_table.setItem(row, 0, item)
                remove = QtWidgets.QPushButton("Remove")
                remove.clicked.connect(
                    partial(self._remove_ignored_setting, path, ignored_table)
                )
                ignored_table.setCellWidget(row, 1, remove)
            ignored_table.resizeColumnsToContents()

        refresh_ignored()
        layout.addWidget(ignored_table)
        layout.addStretch(1)
        return group

    def _remove_setting_mapping(
        self, old_path: str, table: QtWidgets.QTableWidget
    ) -> None:
        mappings = self.get_setting_path_mappings()
        mappings.pop(old_path, None)
        self.set_setting_path_mappings(mappings)
        table.setRowCount(0)
        for row, (mapped_old, mapped_new) in enumerate(sorted(mappings.items())):
            table.insertRow(row)
            table.setItem(row, 0, QtWidgets.QTableWidgetItem(mapped_old))
            table.setItem(row, 1, QtWidgets.QTableWidgetItem(mapped_new))
            remove = QtWidgets.QPushButton("Remove")
            remove.clicked.connect(
                partial(self._remove_setting_mapping, mapped_old, table)
            )
            table.setCellWidget(row, 2, remove)

    def _remove_ignored_setting(self, path: str, table: QtWidgets.QTableWidget) -> None:
        ignored = [item for item in self.get_ignored_missing_settings() if item != path]
        self.set_ignored_missing_settings(ignored)
        table.setRowCount(0)
        for row, ignored_path in enumerate(ignored):
            table.insertRow(row)
            item = QtWidgets.QTableWidgetItem(ignored_path)
            item.setFlags(item.flags() & ~QtCore.Qt.ItemIsEditable)
            table.setItem(row, 0, item)
            remove = QtWidgets.QPushButton("Remove")
            remove.clicked.connect(
                partial(self._remove_ignored_setting, ignored_path, table)
            )
            table.setCellWidget(row, 1, remove)
