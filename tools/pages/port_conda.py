import json
import subprocess
from pathlib import Path

from ScopeFoundry.tools.features.conda_porting import (
    extract_conda_environment,
    list_conda_environments,
    port_project,
)
from ScopeFoundry.tools.page import Page


class PortCondaToUv(Page):
    def setup(self) -> None:
        self.name = "port Conda to uv"
        self.settings.New("status", str, initial="", is_cmd=True)
        conda_error = None
        try:
            environments = list_conda_environments()
        except (OSError, RuntimeError, subprocess.SubprocessError, json.JSONDecodeError):
            environments = []
            conda_error = "Conda environment discovery failed"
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
        self.settings.New("replace conflicts", str, initial="")
        self.operations.new(
            "extract Conda environment",
            self.extract_conda_environment,
        )
        self.operations.new("port Conda to uv", self.port_conda_to_uv)
        self.procedure = (
            "conda environment",
            "extract Conda environment",
            "migration snapshot",
            "replace conflicts",
            "port Conda to uv",
            "status",
        )

    def extract_conda_environment(self) -> None:
        if "conda environment" not in self.settings.as_dict():
            self.settings["status"] = "Conda is unavailable"
            return
        project_folder = Path(self.app.settings["project folder"]).expanduser().resolve()
        environment = str(self.settings["conda environment"])
        try:
            snapshot = extract_conda_environment(project_folder, environment)
        except (OSError, RuntimeError, subprocess.SubprocessError, json.JSONDecodeError) as error:
            self.settings["status"] = f"Conda extraction failed: {error}"
            return
        self.settings["migration snapshot"] = str(snapshot)
        self.settings["status"] = (
            f"Conda environment extracted: {snapshot}\n"
            "Review environment.yml and requirements.txt before porting."
        )

    def port_conda_to_uv(self) -> None:
        project_folder = Path(self.app.settings["project folder"]).expanduser().resolve()
        snapshot_text = str(self.settings["migration snapshot"]).strip()
        if snapshot_text:
            requirements_path = Path(snapshot_text) / "requirements.txt"
        else:
            requirements_path = None
        if requirements_path is None or not requirements_path.is_file():
            self.settings["status"] = "Extract a Conda environment before porting."
            return
        requirements = [
            line.strip()
            for line in requirements_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        conflict_decisions = {}
        for name in str(self.settings["replace conflicts"]).split(","):
            name = name.strip()
            if name:
                conflict_decisions[name.lower()] = "replace"
        try:
            result = port_project(
                project_folder,
                exported_requirements=requirements,
                conflict_decisions=conflict_decisions,
            )
        except (OSError, RuntimeError, subprocess.SubprocessError, ValueError) as error:
            self.settings["status"] = f"Conda porting failed: {error}"
            return
        status = f"Conda porting completed: {result.project_folder}"
        if result.imported:
            status += "\nImported dependencies:\n" + "\n".join(result.imported)
        if result.skipped:
            status += "\nSkipped dependencies:\n" + "\n".join(result.skipped)
        if result.conflicts:
            status += "\nDependency conflicts:\n" + "\n".join(result.conflicts)
        if result.warnings:
            status += "\nWarnings:\n" + "\n".join(result.warnings)
        self.settings["status"] = status
