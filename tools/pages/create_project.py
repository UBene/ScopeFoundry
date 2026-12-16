import subprocess
from pathlib import Path

from ScopeFoundry.tools.features.project_management import create_project
from ScopeFoundry.tools.features.new_app import run_app_detached
from ScopeFoundry.tools.page import Page


class CreateProject(Page):
    def setup(self) -> None:
        self.name = "create project"
        self.settings.new_file(
            "project folder",
            is_dir=True,
            relative_to=None,
            initial=str(Path.home() / "my_project_folder"),
        )
        self.settings.New("application name", str, initial="my_app")
        self.settings.New("python", str, initial="3.14")
        self.settings.New("status", str, initial="", is_cmd=True)
        self.settings.New(
            "run",
            str,
            initial="",
            is_cmd=True,
            is_clipboardable=True,
            cwd=str(Path.home() / "my_project_folder"),
        )
        self.operations.new("create project", self.create_project)
        self.procedure = (
            "Create a new ScopeFoundry project",
            "project folder",
            "application name",
            "python",
            "create project",
            "status",
            "run",
        )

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
            )
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
            self.settings["status"] = f"Project creation failed: {error}"
            return
        module_name = app_name.replace("-", "_")
        run_command = (
            f'cd "{result.project_folder}" && '
            f"uv run python -m {module_name}.app"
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
        #     "Open Project",
        #     result.project_folder,
        #     implementation_path=implementation_path,
        #     application_entry_path=implementation_path / "app.py",
        #     application_name=app_name,
        # )
