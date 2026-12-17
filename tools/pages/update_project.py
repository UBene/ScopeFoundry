import subprocess
from pathlib import Path

from ScopeFoundry.tools.features.project_management import (
    update_project,
)
from ScopeFoundry.tools.page import Page


class UpdateProject(Page):
    def setup(self) -> None:
        self.name = "update project"
        self.settings.New("status", str, initial="", is_cmd=True)
        self.operations.new("update project", self.update_project)
        self.procedure = ["update project", "status"]

    def update_project(self) -> None:
        project_folder = Path(self.app.settings["project folder"])
        try:
            result = update_project(project_folder)
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
            self.settings["status"] = f"Update failed: {error}"
            return

        status = f"Project updated: {result.project_folder}"
        if result.imported:
            status += "\nImported dependencies:\n" + "\n".join(result.imported)
        if result.skipped:
            status += "\nSkipped dependencies:\n" + "\n".join(result.skipped)
        if result.conflicts:
            status += "\nDependency conflicts:\n" + "\n".join(result.conflicts)
        if result.warnings:
            status += "\nWarnings:\n" + "\n".join(result.warnings)
        self.settings["status"] = status
