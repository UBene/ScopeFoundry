import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib


@dataclass
class CondaPortingResult:
    project_folder: Path
    imported: List[str] = field(default_factory=list)
    skipped: List[str] = field(default_factory=list)
    conflicts: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    snapshot: Optional[Path] = None


def detect_conda_environment() -> Optional[Path]:
    prefix = os.environ.get("CONDA_PREFIX")
    return Path(prefix).resolve() if prefix else None


def list_conda_environments() -> List[str]:
    conda = shutil.which("conda")
    if conda is None:
        raise RuntimeError("Conda is unavailable")
    result = subprocess.run(
        [conda, "env", "list", "--json"],
        text=True,
        capture_output=True,
        check=True,
    )
    data = json.loads(result.stdout)
    environments = data.get("envs")
    if not isinstance(environments, list):
        raise RuntimeError("Conda did not return an environment list")
    return [
        str(Path(environment).expanduser().resolve()) for environment in environments
    ]


def extract_conda_environment(
    project_folder: Path,
    environment_prefix: str,
) -> Path:
    conda = shutil.which("conda")
    if conda is None:
        raise RuntimeError("Conda is unavailable")
    project_folder = project_folder.expanduser().resolve()
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    snapshot = project_folder / ".scopefoundry" / "migration" / timestamp
    snapshot.mkdir(parents=True, exist_ok=True)

    environment_export = subprocess.run(
        [
            conda,
            "env",
            "export",
            "--prefix",
            environment_prefix,
            "--from-history",
            "--no-builds",
        ],
        cwd=str(project_folder),
        text=True,
        capture_output=True,
        check=True,
    )
    (snapshot / "environment.yml").write_text(
        environment_export.stdout,
        encoding="utf-8",
    )

    conda_export = subprocess.run(
        [conda, "list", "--prefix", environment_prefix, "--export"],
        cwd=str(project_folder),
        text=True,
        capture_output=True,
        check=True,
    )
    requirements = []
    for line in conda_export.stdout.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or line == "python":
            continue
        parts = line.split("=")
        if len(parts) >= 2:
            name, version = parts[0], parts[1]
            if name.lower() not in {"pip", "setuptools", "wheel"}:
                requirements.append(f"{name}=={version}")
    (snapshot / "requirements.txt").write_text(
        "\n".join(requirements) + ("\n" if requirements else ""),
        encoding="utf-8",
    )
    (snapshot / "manifest.txt").write_text(
        "\n".join(
            (
                f"timestamp={timestamp}",
                f"project_folder={project_folder}",
                f"environment={environment_prefix}",
                "environment.yml=captured",
                "requirements.txt=captured",
            )
        )
        + "\n",
        encoding="utf-8",
    )
    return snapshot


def export_conda_dependencies() -> List[str]:
    conda = shutil.which("conda")
    if conda is None:
        raise RuntimeError(
            "An active Conda environment was detected, but conda is unavailable"
        )
    result = subprocess.run(
        [conda, "list", "--export"],
        text=True,
        capture_output=True,
        check=True,
    )
    dependencies = []
    for line in result.stdout.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or line == "python":
            continue
        parts = line.split("=")
        if len(parts) >= 2:
            name, version = parts[0], parts[1]
            if name and name.lower() not in {"pip", "setuptools", "wheel"}:
                dependencies.append(f"{name}=={version}")
    return dependencies


def parse_dependency_name(requirement: str) -> str:
    requirement = requirement.strip()
    for separator in ("==", ">=", "<=", "~=", "!=", ">", "<", "[", " "):
        if separator in requirement:
            requirement = requirement.split(separator, 1)[0]
    return requirement.strip().lower().replace("_", "-")


def get_manifest_dependencies(project_folder: Path) -> Dict[str, str]:
    manifest = project_folder / "pyproject.toml"
    if not manifest.is_file():
        return {}
    try:
        data = tomllib.loads(manifest.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, OSError):
        return {}
    dependencies = {}
    for requirement in data.get("project", {}).get("dependencies", []):
        name = parse_dependency_name(str(requirement))
        if name:
            dependencies[name] = str(requirement)
    return dependencies


def plan_conda_import(
    project_folder: Path,
    exported: List[str],
    conflict_decisions: Optional[Dict[str, str]] = None,
) -> tuple[List[str], List[str], List[str]]:
    conflict_decisions = conflict_decisions or {}
    existing = get_manifest_dependencies(project_folder)
    imported = []
    skipped = []
    conflicts = []

    for requirement in exported:
        name = parse_dependency_name(requirement)
        if not name:
            skipped.append(f"{requirement}: cannot determine package name")
        elif name in {"python", "pip", "setuptools", "wheel"}:
            skipped.append(f"{requirement}: excluded Conda/bootstrap package")
        elif name not in existing:
            imported.append(requirement)
        elif existing[name].strip().lower() == requirement.strip().lower():
            skipped.append(f"{requirement}: already present in pyproject.toml")
        else:
            action = conflict_decisions.get(name, "keep").lower()
            if action == "replace":
                imported.append(requirement)
                conflicts.append(
                    f"{name}: existing {existing[name]}, replaced by {requirement}"
                )
            else:
                skipped.append(
                    f"{name}: existing {existing[name]}, skipped exported {requirement}"
                )
                conflicts.append(
                    f"{name}: existing {existing[name]}, exported {requirement}"
                )
    return imported, skipped, conflicts


def replace_manifest_dependency(
    project_folder: Path,
    replacements: List[str],
) -> None:
    if not replacements:
        return
    manifest = project_folder / "pyproject.toml"
    text = manifest.read_text(encoding="utf-8")
    for requirement in replacements:
        name = parse_dependency_name(requirement)
        lines = text.splitlines()
        updated = []
        for line in lines:
            quoted = []
            for quote in ('"', "'"):
                start = 0
                while True:
                    first = line.find(quote, start)
                    if first < 0:
                        break
                    second = line.find(quote, first + 1)
                    if second < 0:
                        break
                    quoted.append(line[first + 1 : second])
                    start = second + 1
            updated_line = line
            for item in quoted:
                if parse_dependency_name(item) == name:
                    updated_line = updated_line.replace(
                        f'"{item}"',
                        f'"{requirement}"',
                    )
                    updated_line = updated_line.replace(
                        f"'{item}'",
                        f'"{requirement}"',
                    )
            updated.append(updated_line)
        text = "\n".join(updated)
    if text and not text.endswith("\n"):
        text += "\n"
    manifest.write_text(text, encoding="utf-8")


def port_project(
    project_folder: Path,
    exported_requirements: Optional[List[str]] = None,
    conflict_decisions: Optional[Dict[str, str]] = None,
) -> CondaPortingResult:
    project_folder = project_folder.expanduser().resolve()
    exported = (
        list(exported_requirements)
        if exported_requirements is not None
        else export_conda_dependencies()
    )
    imported, skipped, conflicts = plan_conda_import(
        project_folder,
        exported,
        conflict_decisions,
    )

    replacements = [
        requirement
        for requirement in imported
        if parse_dependency_name(requirement) in (conflict_decisions or {})
        and (conflict_decisions or {})
        .get(
            parse_dependency_name(requirement),
            "keep",
        )
        .lower()
        == "replace"
    ]
    replace_manifest_dependency(project_folder, replacements)

    from .project_management import (
        create_advisory_snapshot,
        update_project,
        uv_available,
    )

    if not uv_available():
        raise RuntimeError(
            "uv is required; install uv before porting Conda dependencies"
        )

    snapshot = None
    snapshot_warning = None
    try:
        snapshot = create_advisory_snapshot(project_folder)
    except (OSError, subprocess.SubprocessError) as error:
        snapshot_warning = f"Advisory migration snapshot failed: {error}"
    else:
        if snapshot is not None:
            snapshot_warning = f"Advisory migration snapshot created: {snapshot}"

    missing = [
        requirement for requirement in imported if requirement not in replacements
    ]
    if missing:
        subprocess.run(
            ["uv", "add", *missing],
            cwd=str(project_folder),
            text=True,
            capture_output=True,
            check=True,
        )
    if replacements:
        subprocess.run(
            ["uv", "add", *replacements],
            cwd=str(project_folder),
            text=True,
            capture_output=True,
            check=True,
        )

    updated = update_project(project_folder)
    warnings = list(updated.warnings)
    if snapshot_warning:
        warnings.append(snapshot_warning)

    return CondaPortingResult(
        project_folder=project_folder,
        imported=imported,
        skipped=skipped,
        conflicts=conflicts,
        warnings=warnings,
        snapshot=snapshot,
    )
