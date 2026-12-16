from qtpy import QtWidgets
import json
import subprocess
from pathlib import Path

from ScopeFoundry.tools.features.installer import (
    detect_conda_environment,
    extract_conda_environment,
    list_conda_environments,
    update_project,
)
from ScopeFoundry.tools.page import Page


class UpdateProject(Page):
    def setup(self) -> None:
        self.name = "update project"
        self.settings.New("status", str, initial="", is_cmd=True)
        conda_error = None
        try:
            environments = list_conda_environments()
        except (OSError, RuntimeError, subprocess.SubprocessError, json.JSONDecodeError):
            environments = []
            conda_error = "Conda environment discovery failed. Conda may be unavailable or the environment list could not be read."
        if conda_error:
            self.settings["status"] = conda_error
        if environments:
            self.settings.New(
                "conda environment",
                str,
                initial=environments[0],
                choices=environments,
            )
        self.settings.New("migration snapshot", str, initial="", is_cmd=True)
        self.operations.new("extract Conda environment", self.extract_conda_environment)
        self.operations.new("update project", self.update_project)
        self.procedure = ["conda environment", "extract Conda environment", "update project", "status"]
        if detect_conda_environment() is not None or environments:
            self.settings.New(
                "conda import",
                str,
                initial="continue",
                choices=["continue", "import", "manual"],
            )
            self.settings.New(
                "replace conflicts",
                str,
                initial="",
            )
            self.procedure = [
                "conda environment",
                "conda import",
                "replace conflicts",
                "update project",
                "status",
            ]

    def extract_conda_environment(self) -> None:
        if "conda environment" not in self.settings.as_dict():
            self.settings["status"] = "Conda is unavailable or no Conda environment could be listed."
            return
        environment = str(self.settings["conda environment"])
        project_folder = Path(self.app.settings["project folder"])
        try:
            snapshot = extract_conda_environment(project_folder, environment)
        except (OSError, RuntimeError, subprocess.SubprocessError, json.JSONDecodeError) as error:
            self.settings["status"] = f"Conda environment extraction failed: {error}"
            return
        self.settings["migration snapshot"] = str(snapshot)
        self.settings["status"] = (
            "Conda environment extracted:\n"
            f"Snapshot: {snapshot}\n"
            "Review environment.yml and requirements.txt, then confirm Update Project."
        )

    def update_project(self) -> None:
        project_folder = Path(self.app.settings["project folder"])
        mode = (
            self.settings["conda import"]
            if "conda import" in self.settings.as_dict()
            else "continue"
        )
        conda_import = "import" if mode == "import" else "skip"
        conflict_decisions = {}
        for name in str(self.settings["replace conflicts"]).split(","):
            name = name.strip()
            if name:
                conflict_decisions[name.lower()] = "replace"
        if mode == "manual":
            self.settings["status"] = (
                "Manual migration: export the Conda environment with "
                "`conda env export --from-history --no-builds`, then rerun update-project."
            )
            return
        conda_requirements = None
        if conda_import == "import":
            snapshot_text = str(self.settings["migration snapshot"])
            if not snapshot_text:
                self.settings["status"] = (
                    "Extract a Conda environment before importing dependencies."
                )
                return
            requirements = Path(snapshot_text) / "requirements.txt"
            if not requirements.is_file():
                self.settings["status"] = (
                    "The extracted requirements.txt is missing."
                )
                return
            conda_requirements = [
                line.strip()
                for line in requirements.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
        try:
            result = update_project(
                project_folder,
                conda_import=conda_import,
                conflict_decisions=conflict_decisions,
                conda_requirements=conda_requirements,
            )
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
