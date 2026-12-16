from qtpy import QtWidgets
import subprocess
from pathlib import Path

from ScopeFoundry.tools.features.installer import create_project
from ScopeFoundry.tools.page import Page


class CreateProject(Page):
    def setup(self) -> None:
        self.name = "create project"
        print(
            "Setting up CreateProject page",
            type(str(Path.cwd() / "my_project_folder")),
            str(Path.cwd() / "my_project_folder"),
        )
        self.settings.new_file(
            "project folder",
            is_dir=True,
            relative_to=None,
            initial=str(Path.home() / "my_project_folder"),
        )
        self.settings.New("application name", str, initial="my_app")
        self.settings.New("python", str, initial="3.14")
        self.settings.New("status", str, initial="", is_cmd=True)
        self.operations.new("create project", self.create_project)
        self.procedure = (
            "Create a new ScopeFoundry project",
            "project folder",
            "application name",
            "python",
            "create project",
            "status",
        )

    def create_project(self) -> None:
        project_folder = Path(self.settings["project folder"]).expanduser().resolve()
        app_name = str(self.settings["application name"]).strip()
        print(
            "Creating project with folder:", project_folder, "and app name:", app_name
        )
        try:
            result = create_project(
                project_folder,
                app_name,
                python=str(self.settings["python"]),
            )
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
            self.settings["status"] = f"Project creation failed: {error}"
            print(f"Project creation failed: {error}")
            return
        print(f"Project creation succeeded: {result}")
        self.settings["status"] = f"Project creation succeeded: {result}"
