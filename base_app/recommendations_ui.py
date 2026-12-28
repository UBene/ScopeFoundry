import os
import sys
from pathlib import Path

from qtpy import QtCore, QtGui, QtWidgets

from ScopeFoundry.recommendations import (
    RecommendationEngine,
    _application_launcher_path,
    _probe_scopefoundry_update,
    _windows_desktop_shortcut_path,
)


class UpdateProbeWorker(QtCore.QThread):
    completed = QtCore.Signal(object)

    def __init__(self, project_folder, parent=None):
        super().__init__(parent)
        self.project_folder = project_folder

    def run(self):
        self.completed.emit(
            _probe_scopefoundry_update(self.project_folder)
        )


class RecommendationApplicationAdapter:
    """Application-facing port for recommendation and Project Folder operations."""

    def __init__(self, app, engine=None):
        self.app = app
        self.engine = engine

    def refresh(self):
        return self.engine.get_recommendations()

    def refresh_lightweight(self):
        return self.engine.refresh_lightweight()

    def top_severity(self):
        return self.engine.top_severity()

    def set_update_probe_result(self, result):
        return self.engine.set_update_probe_result(result)

    def resolve(self, recommendation_id, action_id, parameters=None):
        return self.engine.resolve(
            recommendation_id,
            action_id,
            parameters,
        )

    def get_project_folder(self):
        try:
            return self.app.configuration_handler.get_project_folder()
        except (OSError, ValueError):
            return None

    def set_project_folder(self, project_folder):
        self.app.configuration_handler.set_project_folder(project_folder)

    def rebuild_engine(self, project_folder):
        self.engine = RecommendationEngine(
            project_folder=project_folder,
            implementation_path=self.app.implementation_path,
            application_config_path=self.app.microscope_config_path,
            application_entry_path=self.app.implementation_file,
            application_name=self.app.name,
        )
        self.app.recommendation_engine = self.engine
        return self.engine


class RecommendationsUI:
    """Qt adapter for Project Folder and recommendation Preferences."""

    def __init__(self, app):
        self.app = app
        self.application = RecommendationApplicationAdapter(
            app,
            app.recommendation_engine,
        )
        self._recommendations_preferences_layout = None
        self._show_dismissed_recommendations = None
        self._project_folder_field = None
        self._project_folder_status = None
        self._update_probe_cache = None
        self._update_probe_thread = None
        self._recommendation_button = None

    @property
    def engine(self):
        return self.application.engine

    def set_recommendation_button(self, button) -> None:
        self._recommendation_button = button
        self.update_preferences_indicator()

    def invalidate_update_probe_cache(self) -> None:
        self._update_probe_cache = None
        self.engine.context.update_probe_result = None

    def start_update_probe(self, force=False) -> None:
        if (
            not force
            and self._update_probe_cache is not None
        ):
            self.application.set_update_probe_result(
                self._update_probe_cache
            )
            self.update_preferences_indicator()
            return
        if self._update_probe_thread is not None:
            if self._update_probe_thread.isRunning():
                return
        project_folder = self.engine.context.project_folder
        if project_folder is None:
            project_folder = self.application.get_project_folder()
        if project_folder is None:
            return
        if not (project_folder / "pyproject.toml").is_file():
            self._update_probe_cache = {"update_available": False}
            self.application.set_update_probe_result(
                self._update_probe_cache
            )
            self.update_preferences_indicator()
            return
        worker = UpdateProbeWorker(project_folder)
        self._update_probe_thread = worker
        worker.completed.connect(self._update_probe_completed)
        worker.start()

    def _update_probe_completed(self, result) -> None:
        self._update_probe_cache = dict(result)
        self.application.set_update_probe_result(result)
        self.update_preferences_indicator()
        self.refresh_recommendations_preferences()

    def new_project_preferences_widget(self) -> QtWidgets.QWidget:
        widget = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(widget)

        group = QtWidgets.QGroupBox("Project Folder")
        form = QtWidgets.QFormLayout(group)
        self._project_folder_field = QtWidgets.QLineEdit()
        self._project_folder_field.setReadOnly(True)
        browse = QtWidgets.QPushButton("Select Project Folder")
        browse.clicked.connect(self.select_project_folder)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self._project_folder_field)
        row.addWidget(browse)
        form.addRow("Folder", row)

        self._project_folder_status = QtWidgets.QLabel()
        self._project_folder_status.setWordWrap(True)
        form.addRow("Status", self._project_folder_status)
        layout.addWidget(group)
        layout.addStretch(1)
        self.refresh_project_preferences()
        return widget

    def refresh_project_preferences(self) -> None:
        if self._project_folder_field is None:
            return
        project_folder = self.application.get_project_folder()
        if project_folder is None:
            self._project_folder_field.clear()
            self._project_folder_status.setText(
                "No valid Project Folder association. Select a Project Folder "
                "marked by .scopefoundry/tools.ini."
            )
            self._project_folder_status.setStyleSheet("color: #a66a00")
        else:
            self._project_folder_field.setText(str(project_folder))
            self._project_folder_status.setText(
                "Valid Project Folder association."
            )
            self._project_folder_status.setStyleSheet("color: #2c7a2c")

    def select_project_folder(self) -> None:
        start = (
            self._project_folder_field.text()
            if self._project_folder_field is not None
            and self._project_folder_field.text()
            else str(self.app.implementation_path)
        )
        selected = QtWidgets.QFileDialog.getExistingDirectory(
            self.app._presentation.dialog_parent(),
            "Select Project Folder",
            start,
        )
        if not selected:
            return

        project_folder = Path(selected).expanduser().resolve()
        marker = project_folder / ".scopefoundry" / "tools.ini"
        if not marker.is_file():
            answer = QtWidgets.QMessageBox.question(
                self.app._presentation.dialog_parent(),
                "Invalid Project Folder",
                "This folder is not a ScopeFoundry Project Folder:\n"
                f"{project_folder}\n\n"
                "A Project Folder is the root directory where the ScopeFoundry "
                "implementation is developed and managed. It can contain the "
                "Application and ScopeFoundryHW components.\n\n"
                "Convert it to a Project Folder now?",
                QtWidgets.QMessageBox.StandardButton.Yes
                | QtWidgets.QMessageBox.StandardButton.No,
                QtWidgets.QMessageBox.StandardButton.Yes,
            )
            if answer != QtWidgets.QMessageBox.StandardButton.Yes:
                return
            from ScopeFoundry.tools.features.project import prepare_project_marker

            prepare_project_marker(project_folder)

        try:
            self.application.set_project_folder(project_folder)
        except (OSError, ValueError) as error:
            QtWidgets.QMessageBox.warning(
                self.app._presentation.dialog_parent(),
                "Could not associate Project Folder",
                str(error),
            )
            return

        self.invalidate_update_probe_cache()
        self.application.rebuild_engine(project_folder)
        self.refresh_project_preferences()
        self.refresh_recommendations_preferences()
        self.start_update_probe(force=True)

    def new_recommendations_preferences_widget(self) -> QtWidgets.QWidget:
        widget = QtWidgets.QWidget()
        layout = self._recommendations_preferences_layout = (
            QtWidgets.QVBoxLayout(widget)
        )

        header = QtWidgets.QHBoxLayout()
        title = QtWidgets.QLabel("Recommendations")
        title.setStyleSheet("font-weight: bold")
        self._show_dismissed_recommendations = QtWidgets.QCheckBox(
            "Show dismissed"
        )
        self._show_dismissed_recommendations.setChecked(False)
        self._show_dismissed_recommendations.toggled.connect(
            self.refresh_recommendations_preferences
        )
        refresh = QtWidgets.QPushButton("Refresh")
        refresh.clicked.connect(
            lambda: self.manual_refresh_recommendations()
        )
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(self._show_dismissed_recommendations)
        header.addWidget(refresh)
        layout.addLayout(header)
        layout.addStretch(1)
        self.refresh_recommendations_preferences()
        return widget

    def severity_color(self, severity: str) -> str:
        presentation = getattr(self.app, "_presentation", None)
        if presentation is not None:
            parent = presentation.dialog_parent()
        else:
            parent = getattr(self.app, "ui", None)
        if parent is None:
            qtapp = QtWidgets.QApplication.instance()
            parent = qtapp.activeWindow() if qtapp is not None else None
        background = (
            parent.palette().color(QtGui.QPalette.ColorRole.Window)
            if parent is not None
            else QtGui.QPalette().color(QtGui.QPalette.ColorRole.Window)
        )
        dark = background.lightness() < 128
        colors = {
            "blue": ("#0057B8", "#70BFFF"),
            "orange": ("#A64B00", "#FFB74D"),
            "red": ("#B71C1C", "#EF5350"),
            "dismissed": ("#666666", "#B0BEC5"),
        }
        light, alternate = colors.get(
            severity,
            ("#666666", "#B0BEC5"),
        )
        return alternate if dark else light

    def update_preferences_indicator(self) -> None:
        severity = self.application.top_severity()
        if severity is None:
            if self._recommendation_button is not None:
                self._recommendation_button.hide()
            return
        color = self.severity_color(severity)
        if self._recommendation_button is not None:
            self._recommendation_button.setStyleSheet(
                "QPushButton {"
                f" background-color: {color};"
                " border: none;"
                " border-radius: 8px;"
                " min-width: 16px;"
                " max-width: 16px;"
                " min-height: 16px;"
                " max-height: 16px;"
                "}"
            )
            self._recommendation_button.setToolTip(
                f"{severity.upper()} recommendations are available"
            )
            self._recommendation_button.show()

    def manual_refresh_recommendations(self) -> None:
        self.invalidate_update_probe_cache()
        self.application.refresh_lightweight()
        self.start_update_probe(force=True)
        self.refresh_recommendations_preferences()

    def refresh_recommendations_preferences(self) -> None:
        layout = self._recommendations_preferences_layout
        if layout is None:
            return
        while layout.count() > 1:
            item = layout.takeAt(layout.count() - 1)
            if item.widget():
                item.widget().deleteLater()

        records = self.application.refresh()
        self.update_preferences_indicator()
        show_dismissed = (
            self._show_dismissed_recommendations.isChecked()
            if self._show_dismissed_recommendations is not None
            else False
        )
        if not show_dismissed:
            records = tuple(
                record
                for record in records
                if record.state != "dismissed"
            )
        if not records:
            all_records = self.application.refresh()
            dismissed_count = sum(
                1
                for record in all_records
                if record.state == "dismissed"
            )
            message = "No recommendations to show."
            if dismissed_count:
                message += f" {dismissed_count} dismissed recommendation(s) hidden."
            layout.addWidget(QtWidgets.QLabel(message))
            layout.addStretch(1)
            return

        for record in records:
            box = QtWidgets.QGroupBox(record.title)
            accent = self.severity_color(
                record.state
                if record.state in ("dismissed", "stale")
                else record.severity
            )
            box.setStyleSheet(
                "QGroupBox {"
                f" border: 2px solid {accent};"
                " border-radius: 6px;"
                " margin-top: 10px;"
                " padding: 8px;"
                "}"
                "QGroupBox::title {"
                f" color: {accent};"
                " font-weight: bold;"
                " subcontrol-origin: margin;"
                " left: 8px;"
                " padding: 0 4px;"
                "}"
            )
            box_layout = QtWidgets.QVBoxLayout(box)
            message = QtWidgets.QLabel(record.message)
            message.setWordWrap(True)
            box_layout.addWidget(message)
            status = QtWidgets.QLabel(record.state.upper())
            status.setStyleSheet(f"color: {accent}; font-weight: bold")
            box_layout.addWidget(status)
            for action in record.actions:
                button = QtWidgets.QPushButton(action.label)
                button.clicked.connect(
                    lambda checked=False, rec=record, act=action:
                    self.resolve_recommendation(rec, act)
                )
                box_layout.addWidget(button)
            layout.addWidget(box)
        layout.addStretch(1)

    def resolve_recommendation(self, record, action) -> None:
        parameters = {"recommendation_id": record.id}
        if action.id == "select-project-folder":
            self.select_project_folder()
            self.refresh_recommendations_preferences()
            return
        if action.id == "create-project-marker":
            selected = QtWidgets.QFileDialog.getExistingDirectory(
                self.app._presentation.dialog_parent(),
                "Create Project Folder marker in",
                str(self.app.implementation_path),
            )
            if not selected:
                return
            parameters["project_folder"] = selected
        if action.id == "install-git-guidance":
            QtWidgets.QMessageBox.information(
                self.app._presentation.dialog_parent(),
                "Install Git",
                "Git is optional for normal Project Folder updates, but required "
                "for GitHub publishing and Component subtree workflows.\n\n"
                "Install Git with your platform package manager, then restart "
                "ScopeFoundry or refresh recommendations.",
            )
            return

        result = self.application.resolve(
            record.id,
            action.id,
            parameters,
        )
        if action.id == "create-app-launcher" and result.changed:
            launcher = _application_launcher_path(self.engine.context)
            if launcher is not None:
                if os.name == "nt" or sys.platform.startswith("win"):
                    shortcut = _windows_desktop_shortcut_path(self.engine.context)
                    detail = (
                        f"Launcher created at:\n{launcher}\n\n"
                        f"Desktop shortcut:\n{shortcut}"
                    )
                else:
                    detail = f"Launcher created at:\n{launcher}"
                QtWidgets.QMessageBox.information(
                    self.app._presentation.dialog_parent(),
                    "Application launcher created",
                    detail,
                )
        if action.id == "create-desktop-shortcut" and result.changed:
            shortcut = _windows_desktop_shortcut_path(self.engine.context)
            QtWidgets.QMessageBox.information(
                self.app._presentation.dialog_parent(),
                "Desktop shortcut created",
                f"Desktop shortcut created at:\n{shortcut}",
            )
        if result.changed:
            self.refresh_project_preferences()
            self.refresh_recommendations_preferences()
            if action.id == "update-scopefoundry":
                self.invalidate_update_probe_cache()
                self.start_update_probe(force=True)