import subprocess
from pathlib import Path
from qtpy import QtWidgets

from ScopeFoundry.tools.features.project_management import create_project
from ScopeFoundry.tools.features.new_app import run_app_detached
from ScopeFoundry.tools.page import Page
from ScopeFoundry.widgets import StatusQLabel
from ScopeFoundry.tools.pages.update_project import SOURCE_DESCRIPTION


class CreateProject(Page):
    def setup(self) -> None:
        self.name = "create project"
        self.settings.new_file(
            "project folder",
            is_dir=True,
            relative_to=None,
            initial=str(Path.home() / "my_scopefoundry"),
        )
        self.settings.New("application name", str, initial="my_app")
        self.settings.New("python", str, initial="3.14")
        self.settings.New(
            "source",
            str,
            initial="official-latest",
            description=SOURCE_DESCRIPTION,
        )
        self.settings.New(
            "status",
            str,
            initial="",
            default_widget_factory=StatusQLabel,
        )
        self.settings.New(
            "run",
            str,
            initial="",
            is_cmd=True,
            is_clipboardable=True,
            cwd=str(Path.home() / "my_scopefoundry"),
        )
        self.operations.new("create project", self.create_project)
        self.procedure = (
            "Select the folder for the new project",
            "project folder",
            "Enter the name for the first application",
            "application name",
            "Specify the Python version for the project",
            "python",
            "Select the ScopeFoundry source",
            "source",
            "create project",
            "status",
            "To open the app",
            "run",
        )

    def _setup_figure(self) -> None:
        self.ui = QtWidgets.QWidget()
        self.layout = QtWidgets.QFormLayout(self.ui)

        project_folder_lq = self.settings.get_lq("project folder")
        self.project_folder_widget = QtWidgets.QLineEdit(str(project_folder_lq.val))
        self.project_folder_widget.textChanged.connect(
            lambda text: project_folder_lq.update_value(text, _from_ui=True)
        )

        browse_button = QtWidgets.QPushButton("Select Project Folder")
        browse_button.clicked.connect(self.select_project_folder)

        folder_row = QtWidgets.QWidget()
        folder_layout = QtWidgets.QHBoxLayout(folder_row)
        folder_layout.setContentsMargins(0, 0, 0, 0)
        folder_layout.addWidget(self.project_folder_widget)
        folder_layout.addWidget(browse_button)
        self.layout.addRow("project folder", folder_row)

        application_name_lq = self.settings.get_lq("application name")
        application_name_widget = application_name_lq.new_default_widget()
        application_name_widget.textChanged.connect(
            lambda text: application_name_lq.update_value(text, _from_ui=True)
        )
        self.layout.addRow("application name", application_name_widget)

        self.layout.addRow(
            "python",
            self.settings.get_lq("python").new_default_widget(),
        )
        self.layout.addRow(
            "source",
            self.settings.get_lq("source").new_default_widget(),
        )
        self.layout.addRow(
            "create project",
            self.operations.new_button("create project"),
        )
        self.layout.addRow(
            "status",
            self.settings.get_lq("status").new_default_widget(),
        )
        self.layout.addRow(
            "run",
            self.settings.get_lq("run").new_default_widget(),
        )

    def select_project_folder(self) -> None:
        current = str(self.settings["project folder"]).strip()
        start = current or str(Path.cwd())
        selected = QtWidgets.QFileDialog.getExistingDirectory(
            self.ui,
            "Select Project Folder",
            start,
        )
        if not selected:
            return

        project_folder = str(Path(selected).expanduser().resolve())
        self.settings["project folder"] = project_folder
        if hasattr(self, "project_folder_widget"):
            self.project_folder_widget.setText(project_folder)

    def create_project(self) -> None:
        project_folder = Path(self.settings["project folder"]).expanduser().resolve()
        app_name = str(self.settings["application name"]).strip()
        if not app_name:
            self.settings["status"] = "Application name is required"
            return
        try:
            result = create_project(
                project_folder,
                app_name,
                python=str(self.settings["python"]),
                source=str(self.settings["source"]).strip(),
            )
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
            self.settings["status"] = f"Project creation failed: {error}"
            return
        module_name = app_name.replace("-", "_")
        run_command = (
            f'cd "{result.project_folder}" && ' f"uv run python -m {module_name}.app"
        )
        self.settings["run"] = run_command
        self.settings.get_lq("run").cwd = str(result.project_folder)
        status = f"Project created: {result.project_folder}"
        try:
            process = run_app_detached(result.project_folder, app_name)
            status += f"\nApplication started (PID {process.pid})"
        except (OSError, RuntimeError, subprocess.SubprocessError) as error:
            status += f"\nApplication could not be started: {error}"
        self.settings["status"] = status
        implementation_path = result.project_folder / app_name
        # self.app.switch_mode(
        #     "Project Management",
        #     result.project_folder,
        #     implementation_path=implementation_path,
        #     application_entry_path=implementation_path / "app.py",
        #     application_name=app_name,
        # )
