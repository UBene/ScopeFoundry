import subprocess
from pathlib import Path
from qtpy import QtWidgets

from ScopeFoundry.tools.features.project_management import (
    update_project,
)
from ScopeFoundry.tools.page import Page
from ScopeFoundry.widgets import StatusQLabel

SOURCE_DESCRIPTION = """
Latest official: 'official-latest'
Pin to an official PyPI release: 'v2.5.0' or '2.5.0'
Use a Git repository URL or local checkout to build from source. Append @tag, @branch, or @commit to a Git URL.
Use a GitHub release .whl, .tar.gz, or .zip URL to install explicitly packaged code.
"""


class UpdateProject(Page):
    def setup(self) -> None:
        self.name = "update project"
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
        self.operations.new("update project", self.update_project)
        self.procedure = ["source", "update project", "status"]

    def update_project(self) -> None:
        project_folder = Path(self.app.settings["project folder"])
        try:
            result = update_project(
                project_folder,
                source=str(self.settings["source"]).strip(),
            )
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
            self.settings["status"] = f"Update failed: {error}"
            return

        status = f"Project updated: {result.project_folder}"
        if result.warnings:
            status += "\nWarnings:\n" + "\n".join(result.warnings)
        self.settings["status"] = status
