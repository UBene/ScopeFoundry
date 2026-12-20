import sys
from pathlib import Path
from typing import Dict

from qtpy import QtGui, QtWidgets

from ScopeFoundry import ini_io
from ScopeFoundry import LQCollection
from ScopeFoundry.tools.page import Page
from ScopeFoundry.tools.features.project import (
    HARDWARE_FOLDER_SETTING,
    LEGACY_HARDWARE_FOLDER_SETTING,
    PUBLISH_FOLDER_SETTING,
)
from ScopeFoundry.tools.pages.new_app import NewApp
from ScopeFoundry.tools.pages.new_hardware import NewHardware
from ScopeFoundry.tools.pages.new_measurement import NewMeasurement
from ScopeFoundry.tools.pages.publish_hw import PublishHW
from ScopeFoundry.tools.pages.ipynb import IPynbPage
from ScopeFoundry.tools.pages.update_project import UpdateProject
from ScopeFoundry.tools.pages.create_project import CreateProject
from ScopeFoundry.tools.pages.recommendations import RecommendationsPage
from ScopeFoundry.recommendations import (
    RecommendationEngine,
)

ROOT = Path(__file__).parent.parent
ICONS_PATH = ROOT / "base_app/icons"
DEFAULT_INI_FILE_CONTENT = {
    "new hardware/authors": "",
    "publish HW on GitHub/gh_username": "",
    HARDWARE_FOLDER_SETTING: "ScopeFoundryHW",
    PUBLISH_FOLDER_SETTING: "ScopeFoundryHW",
    "publish HW on GitHub/private_or_public": "--public",
}

EXCLUDED_TOOLS_SETTINGS = {
    "create project/project folder",
    "create project/application name",
    "create project/status",
    "create project/run",
    "update project/status",
    "new app/app name",
    "new app/status",
    "new app/run",
    "new hardware/company",
    "new hardware/series or model",
    "new hardware/pretty name",
    "new hardware/communication type",
    "new hardware/import",
    "new hardware/run",
    "new measurement/name",
    "new measurement/import",
    "publish HW on GitHub/message",
    "publish HW on GitHub/private_or_public",
    "publish on gh/message",
    "publish on gh/private_or_public",
}


class ToolsApp(QtWidgets.QMainWindow):

    def __init__(self, project_folder=None) -> None:
        super().__init__()
        self.settings = LQCollection()
        resolved_project_folder = Path(
            project_folder or Path.cwd()
        ).expanduser().resolve()
        self._selecting_project_folder = False
        self.settings.new_file(
            "project folder",
            initial=str(resolved_project_folder),
            is_dir=True,
        )
        self.settings.New(
            "mode",
            str,
            initial="Project Management",
            choices=["Create Project", "Project Management", "IPYNB"],
        )
        self.settings.get_lq("project folder").add_listener(
            lambda: self._project_folder_changed(self.settings["project folder"])
        )
        self.settings.get_lq("mode").add_listener(self._mode_changed)
        self.settings_path = (
            resolved_project_folder / ".scopefoundry" / "tools.ini"
        )

        self.tab_widget = QtWidgets.QTabWidget()
        shell = QtWidgets.QWidget()
        shell_layout = QtWidgets.QHBoxLayout(shell)
        shell_layout.setContentsMargins(0, 0, 0, 0)

        self.mode_list = QtWidgets.QListWidget()
        self.mode_list.setSelectionMode(
            QtWidgets.QAbstractItemView.SelectionMode.SingleSelection
        )
        self.mode_list.setMaximumWidth(220)
        self.mode_list.setMinimumWidth(180)
        shell_layout.addWidget(self.mode_list)

        mode_content = QtWidgets.QWidget()
        mode_content_layout = QtWidgets.QVBoxLayout(mode_content)
        mode_content_layout.setContentsMargins(0, 0, 0, 0)
        project_layout = QtWidgets.QHBoxLayout()
        project_layout.addWidget(QtWidgets.QLabel("Project Folder"))
        self.project_folder_widget = self.settings.get_lq(
            "project folder"
        ).new_default_widget()
        project_layout.addWidget(self.project_folder_widget)
        self.project_layout_widget = QtWidgets.QWidget()
        project_layout_container = QtWidgets.QVBoxLayout(self.project_layout_widget)
        project_layout_container.addLayout(project_layout)
        mode_content_layout.addWidget(self.project_layout_widget)
        self.project_status = QtWidgets.QLabel("")
        mode_content_layout.addWidget(self.project_status)
        mode_content_layout.addWidget(self.tab_widget, 1)
        shell_layout.addWidget(mode_content, 1)
        self.setCentralWidget(shell)
        self.pages: Dict[str, Page] = {}
        self.pages_index = []
        self.recommendation_engine = RecommendationEngine(
            project_folder=resolved_project_folder,
        )
        self._setup_mode_menu()
        self.statusBar().showMessage(
            f"Project Management: {resolved_project_folder}"
        )
        self.project_valid = False

    def _mode_changed(self, value=None) -> None:
        mode = value or self.settings["mode"]
        self.apply_mode(mode)

    def _setup_mode_menu(self) -> None:
        action_group = QtWidgets.QActionGroup(self)
        action_group.setExclusive(True)
        self.mode_actions = {}

        for mode in ("Create Project", "Project Management", "IPYNB"):
            action = action_group.addAction(mode)
            action.setCheckable(True)
            self.mode_list.addItem(mode)
            self.mode_actions[mode] = action

            def select_mode(checked=False, selected=mode):
                if checked:
                    self.settings["mode"] = selected

            action.triggered.connect(select_mode)

        mode_rows = {
            "Create Project": 0,
            "Project Management": 1,
            "IPYNB": 2,
        }
        self.mode_list.currentRowChanged.connect(
            lambda row: (
                self.settings.get_lq("mode").update_value(
                    next(
                        (
                            mode
                            for mode, mode_row in mode_rows.items()
                            if mode_row == row
                        ),
                        "Project Management",
                    ),
                    _from_ui=True,
                )
                if row >= 0
                else None
            )
        )

        self.settings.get_lq("mode").add_listener(
            lambda: self._sync_mode_menu(self.settings["mode"])
        )
        self._sync_mode_menu(self.settings["mode"])

    def _sync_mode_menu(self, mode: str) -> None:
        action = self.mode_actions.get(mode)
        if action is not None:
            action.setChecked(True)
        mode_rows = {
            "Create Project": 0,
            "Project Management": 1,
            "IPYNB": 2,
        }
        row = mode_rows.get(mode)
        if row is not None and self.mode_list.currentRow() != row:
            self.mode_list.setCurrentRow(row)

    def apply_mode(self, mode: str) -> None:
        mode_aliases = {
            "create": "Create Project",
            "create project": "Create Project",
            "project management": "Project Management",
            "ipynb": "IPYNB",
            "ipython": "IPYNB",
        }
        mode = mode_aliases.get(mode.lower(), mode)
        if mode not in ("Create Project", "Project Management", "IPYNB"):
            mode = "Project Management"
        if self.settings["mode"] != mode:
            self.settings["mode"] = mode
        self.project_layout_widget.setVisible(mode == "Project Management")
        self.project_status.setVisible(mode == "Project Management")
        self.tab_widget.clear()

        if mode == "Create Project":
            self.project_status.setText("")
            self.statusBar().showMessage("Mode: Create Project")
            if "create project" in self.pages:
                self.tab_widget.addTab(
                    self.pages["create project"].ui,
                    "create project",
                )
        elif mode == "IPYNB":
            self.project_status.setText("")
            self.statusBar().showMessage("Mode: IPYNB")
            if "ipynb" in self.pages:
                self.tab_widget.addTab(self.pages["ipynb"].ui, "ipynb")
        else:
            self._activate_project_management()

    def switch_mode(
        self,
        mode: str,
        project_folder=None,
        implementation_path=None,
        application_entry_path=None,
        application_name=None,
    ) -> None:
        if project_folder is not None:
            resolved_project_folder = Path(project_folder).expanduser().resolve()
            self._selecting_project_folder = True
            try:
                self.settings["project folder"] = str(resolved_project_folder)
            finally:
                self._selecting_project_folder = False
            self.settings_path = (
                resolved_project_folder
                / ".scopefoundry"
                / "tools.ini"
            )
            resolved_implementation = (
                Path(implementation_path).expanduser().resolve()
                if implementation_path is not None
                else None
            )
            resolved_entry = (
                Path(application_entry_path).expanduser().resolve()
                if application_entry_path is not None
                else None
            )
            application_config_path = (
                resolved_entry.with_suffix(".scopefoundry")
                if resolved_entry is not None
                else None
            )
            self.recommendation_engine = RecommendationEngine(
                project_folder=resolved_project_folder,
                implementation_path=resolved_implementation,
                application_config_path=application_config_path,
                application_entry_path=resolved_entry,
                application_name=application_name,
            )
        self.settings["mode"] = mode
        self.apply_mode(mode)

    def _activate_project_management(self) -> None:
        project_folder = Path(
            self.settings["project folder"]
        ).expanduser().resolve()
        marker = project_folder / ".scopefoundry" / "tools.ini"
        manifest = project_folder / "pyproject.toml"

        if not manifest.is_file() and not marker.is_file():
            choice = self._missing_settings_choice()
            if choice == "create":
                from ScopeFoundry.tools.features.project import prepare_project_marker
                project_folder.mkdir(parents=True, exist_ok=True)
                prepare_project_marker(project_folder)
                self.settings_path = marker
            elif choice == "select":
                selected = QtWidgets.QFileDialog.getExistingDirectory(
                    self,
                    "Select ScopeFoundry Project Folder",
                    str(project_folder.parent),
                )
                if selected:
                    selected_folder = Path(selected).expanduser().resolve()
                    self._selecting_project_folder = True
                    try:
                        self.settings["project folder"] = str(selected_folder)
                    finally:
                        self._selecting_project_folder = False
                    from ScopeFoundry.tools.features.project import prepare_project_marker
                    selected_folder.mkdir(parents=True, exist_ok=True)
                    marker = prepare_project_marker(selected_folder)
                    project_folder = selected_folder
                    manifest = selected_folder / "pyproject.toml"
                    self.settings_path = marker
            else:
                self.project_valid = False
                self.project_status.setText(
                    "Project selection or reconciliation was cancelled."
                )
                return

        if not marker.is_file():
            choice = self._missing_settings_choice()
            if choice != "create":
                self.project_valid = False
                self.project_status.setText(
                    "Project reconciliation was cancelled."
                )
                return
            from ScopeFoundry.tools.features.project import prepare_project_marker
            prepare_project_marker(project_folder)
            self.settings_path = marker

        self.project_valid = True
        self.project_status.setText(f"Project: {project_folder}")
        application_name = getattr(
            getattr(self.recommendation_engine, "context", None),
            "application_name",
            None,
        )
        status = f"Project Management: {project_folder}"
        if application_name:
            status += f" | Application: {application_name}"
        self.statusBar().showMessage(status)
        for page_name in (
            "recommendations",
            "new app",
            "new hardware",
            "new measurement",
            "publish HW on GitHub",
            "update project",
        ):
            if page_name in self.pages:
                self.tab_widget.addTab(
                    self.pages[page_name].ui,
                    page_name,
                )
                if page_name == "recommendations":
                    recommendations_page = self.pages[page_name]
                    if hasattr(recommendations_page, "refresh"):
                        recommendations_page.refresh()
        self.load_project_settings()

    def set_project_folder(self, project_folder) -> None:
        resolved = Path(project_folder).expanduser().resolve()
        current = Path(self.settings["project folder"]).expanduser().resolve()
        self.recommendation_engine = RecommendationEngine(
            project_folder=resolved,
        )
        if resolved == current:
            self.settings_path = resolved / ".scopefoundry" / "tools.ini"
            self.apply_mode("Project Management")
            return
        self.settings_path = resolved / ".scopefoundry" / "tools.ini"
        self.settings["project folder"] = str(resolved)
        self.apply_mode("Project Management")

    def _project_folder_changed(self, value=None) -> None:
        if not value:
            return
        resolved = Path(value).expanduser().resolve()
        self.settings_path = resolved / ".scopefoundry" / "tools.ini"
        self.statusBar().showMessage(
            f"Project Folder: {resolved}",
        )
        for page in self.pages.values():
            for lq in page.settings.as_dict().values():
                if (
                    hasattr(lq, "set_relative_to")
                    and getattr(lq, "relative_to", None) is not None
                ):
                    lq.set_relative_to(resolved)
        if getattr(self, "_selecting_project_folder", False):
            return
        if self.settings["mode"] == "Project Management":
            self._activate_project_management()

    def load_project_settings(self) -> dict:
        settings = self.read_settings()
        self._apply_settings(settings)
        return settings

    def _apply_settings(self, settings: dict) -> None:
        for path, value in settings.items():
            if path in EXCLUDED_TOOLS_SETTINGS:
                continue
            try:
                page_name, name = path.rsplit("/", 1)
            except ValueError:
                continue
            page = self.pages.get(page_name)
            if page is not None and name in page.settings:
                page.settings[name] = value

    def add_page(self, page: Page) -> None:
        page.setup()
        page.setup_figure()
        self.pages[page.name] = page
        self.pages_index.append(page.name)

    def show_page(self, name: str) -> None:
        if name == "create project":
            self.switch_mode("Create Project")
        elif name == "ipynb":
            self.switch_mode("IPYNB")
        else:
            self.switch_mode("Project Management")
            if name in self.pages:
                for index in range(self.tab_widget.count()):
                    if self.tab_widget.tabText(index) == name:
                        self.tab_widget.setCurrentIndex(index)
                        break

    def read_and_set_settings(self) -> None:
        if self.settings["mode"] == "Project Management":
            self.load_project_settings()

    def read_settings(self):
        if not self.settings_path.is_file():
            if self.settings["mode"] != "Project Management":
                return dict(self._default_settings_for_project())
            Path(self.settings["project folder"]).mkdir(parents=True, exist_ok=True)
            choice = self._missing_settings_choice()
            if choice == "create":
                defaults = self._default_settings_for_project()
                Path(self.settings_path).parent.mkdir(parents=True, exist_ok=True)
                ini_io.save_settings(str(self.settings_path), defaults)
                return defaults
            if choice == "select":
                selected = QtWidgets.QFileDialog.getExistingDirectory(
                    self,
                    "Select Another Project Folder",
                    str(Path(self.settings["project folder"]).parent),
                )
                if selected:
                    selected_folder = Path(selected).expanduser().resolve()
                    self._selecting_project_folder = True
                    try:
                        self.settings["project folder"] = str(selected_folder)
                    finally:
                        self._selecting_project_folder = False
                    self.settings_path = (
                        selected_folder / ".scopefoundry" / "tools.ini"
                    )
                    if self.settings_path.is_file():
                        return self._read_existing_settings()
                    return dict(self._default_settings_for_project())
            return dict(self._default_settings_for_project())
        return self._read_existing_settings()

    def _read_existing_settings(self) -> dict:
        saved = ini_io.load_settings(str(self.settings_path))
        for path in EXCLUDED_TOOLS_SETTINGS:
            saved.pop(path, None)
        folder = next(
            (saved[path] for path in (
                HARDWARE_FOLDER_SETTING,
                LEGACY_HARDWARE_FOLDER_SETTING,
                PUBLISH_FOLDER_SETTING,
            ) if path in saved),
            None,
        )
        saved.pop(LEGACY_HARDWARE_FOLDER_SETTING, None)
        if folder is not None:
            saved[HARDWARE_FOLDER_SETTING] = folder
            saved[PUBLISH_FOLDER_SETTING] = folder
        settings = dict(self._default_settings_for_project())
        settings.update(saved)
        return settings

    def _default_settings_for_project(self) -> dict:
        project_folder = Path(
            self.settings["project folder"]
        ).expanduser().resolve()
        settings = dict(DEFAULT_INI_FILE_CONTENT)
        settings[HARDWARE_FOLDER_SETTING] = "ScopeFoundryHW"
        settings[PUBLISH_FOLDER_SETTING] = "ScopeFoundryHW"
        return settings

    def _missing_settings_choice(self) -> str:
        message = QtWidgets.QMessageBox(self)
        message.setIcon(QtWidgets.QMessageBox.Warning)
        message.setWindowTitle("Project Folder settings missing")
        message.setText(
            f"No .scopefoundry/tools.ini exists in "
            f"{Path(self.settings['project folder']).expanduser().resolve()}."
        )
        message.setInformativeText(
            "Create a settings file here or select another Project Folder."
        )
        create_button = message.addButton(
            "Create Settings",
            QtWidgets.QMessageBox.AcceptRole,
        )
        select_button = message.addButton(
            "Select Another Project Folder",
            QtWidgets.QMessageBox.ActionRole,
        )
        message.addButton(QtWidgets.QMessageBox.Cancel)
        message.exec()
        if message.clickedButton() == create_button:
            return "create"
        if message.clickedButton() == select_button:
            return "select"
        return "cancel"

    def save_settings(self):
        if not self.settings_path.is_file():
            return
        ins = ini_io.load_settings(str(self.settings_path))
        ins.pop(LEGACY_HARDWARE_FOLDER_SETTING, None)
        for path in EXCLUDED_TOOLS_SETTINGS:
            ins.pop(path, None)
        ins.update(self._default_settings_for_project())
        for page_name, page in self.pages.items():
            for name in page.settings.as_dict():
                path = f"{page_name}/{name}"
                if path not in EXCLUDED_TOOLS_SETTINGS:
                    ins[path] = page.settings[name]
        ini_io.save_settings(str(self.settings_path), ins)


def main() -> None:
    if len(sys.argv) > 1:
        start_app(" ".join(sys.argv[1:]))
    else:
        start_app()


START_PAGE = "Project Management"


def start_app(
    page=START_PAGE,
    project_folder=None,
    application_name=None,
    python=None,
    source=None,
) -> None:
    app = QtWidgets.QApplication([])
    window = ToolsApp(project_folder=project_folder)
    window.setWindowTitle("ScopeFoundry tools")
    logo_icon = QtGui.QIcon(str(ICONS_PATH / "scopefoundry_logo2C_1024.png"))
    window.setWindowIcon(logo_icon)
    window.add_page(NewApp(window))
    window.add_page(NewHardware(window))
    window.add_page(NewMeasurement(window))
    window.add_page(PublishHW(window))
    window.add_page(UpdateProject(window))
    window.add_page(CreateProject(window))
    window.add_page(IPynbPage(window))
    window.add_page(RecommendationsPage(window))
    if "create project" in window.pages:
        create_page = window.pages["create project"]
        if project_folder is not None:
            create_page.settings["project folder"] = str(
                Path(project_folder).expanduser().resolve()
            )
        if application_name is not None:
            create_page.settings["application name"] = application_name
        if python is not None:
            create_page.settings["python"] = python
        if source is not None:
            create_page.settings["source"] = source
    window.show()
    window.show_page(page)
    window.read_and_set_settings()
    app.exec_()
    window.save_settings()
    sys.exit()


if __name__ == "__main__":
    main()
