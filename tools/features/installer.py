import shutil
import subprocess
import os
try:
    import tomllib
except ImportError:
    tomllib = None
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, List, Optional


@dataclass
class InstallerResult:
    project_folder: Path
    python: str
    created: bool
    manifest_created: bool = False
    git_initialized: bool = False
    warnings: List[str] = field(default_factory=list)


def detect_conda_environment() -> Optional[Path]:
    prefix = os.environ.get("CONDA_PREFIX")
    return Path(prefix).resolve() if prefix else None


def _run(command: Iterable[str], cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        list(command),
        cwd=str(cwd),
        text=True,
        capture_output=True,
        check=True,
    )


def uv_available() -> bool:
    return shutil.which("uv") is not None


def _init_uv(project_folder: Path, python: str) -> bool:
    git_available = shutil.which("git") is not None
    vcs = "git" if git_available else "none"
    _run(
        [
            "uv",
            "init",
            "--python",
            python,
            "--bare",
            "--no-readme",
            "--vcs",
            vcs,
        ],
        project_folder,
    )
    return git_available


def export_conda_dependencies() -> List[str]:
    conda = shutil.which("conda")
    if conda is None:
        raise RuntimeError("An active Conda environment was detected, but conda is unavailable")
    result = subprocess.run(
        [conda, "list", "--export"],
        text=True,
        capture_output=True,
        check=True,
    )
    dependencies = []
    for line in result.stdout.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line == "python": 
            continue
        parts = line.split("=")
        if len(parts) >= 2:
            name, version = parts[0], parts[1]
            if name and name.lower() not in {"pip", "setuptools", "wheel"}:
                dependencies.append(f"{name}=={version}")
    return dependencies


def _has_scopefoundry_requirement(project_folder: Path) -> bool:
    manifest = project_folder / "pyproject.toml"
    if not manifest.is_file():
        return False
    text = manifest.read_text(encoding="utf-8")
    if tomllib is not None:
        try:
            data = tomllib.loads(text)
        except tomllib.TOMLDecodeError:
            return True
        except OSError:
            return True
    else:
        data = {}
        if "scopefoundry" in text.lower():
            return True
    dependencies = data.get("project", {}).get("dependencies", [])
    return any(str(item).lower().startswith("scopefoundry") for item in dependencies)


def create_project(
    project_folder: Path,
    app_name: Optional[str],
    python: str = "3.14",
    conda_import: str = "skip",
) -> InstallerResult:
    project_folder = project_folder.expanduser().resolve()
    project_folder.mkdir(parents=True, exist_ok=True)
    if not uv_available():
        raise RuntimeError("uv is required; install uv before creating a Project Folder")

    manifest = project_folder / "pyproject.toml"
    manifest_created = not manifest.is_file()
    git_initialized = False
    warnings = []
    conda_dependencies = []
    if conda_import == "import":
        try:
            conda_dependencies = export_conda_dependencies()
        except RuntimeError as err:
            warnings.append(str(err))

    if manifest_created:
        git_initialized = _init_uv(project_folder, python)

    if conda_dependencies:
        _run(["uv", "add", *conda_dependencies], project_folder)
    elif conda_import == "import":
        if not warnings:
            warnings.append("No importable Conda dependencies were found")

    _run(["uv", "add", "ScopeFoundry"], project_folder)
    _run(["uv", "sync"], project_folder)

    from .project import init_project_folder

    reconciliation = init_project_folder(project_folder, app_name)
    skill_result = reconciliation.get("skill_sync_result")
    if skill_result is not None and getattr(skill_result, "errors", ()):
        warnings.append(
            "ScopeFoundry Skill synchronization warning: "
            + "; ".join(skill_result.errors)
        )
    skill_sync_error = reconciliation.get("skill_sync_error")
    if skill_sync_error:
        warnings.append(
            f"ScopeFoundry Skill synchronization warning: {skill_sync_error}"
        )

    return InstallerResult(
        project_folder=project_folder,
        python=python,
        created=True,
        manifest_created=manifest_created,
        git_initialized=git_initialized,
        warnings=warnings,
    )


def upgrade_scopefoundry(project_folder: Path) -> dict:
    project_folder = project_folder.expanduser().resolve()
    if not project_folder.is_dir():
        raise ValueError(f"Project Folder does not exist: {project_folder}")
    if not (project_folder / "pyproject.toml").is_file():
        raise ValueError("Project Folder has no pyproject.toml")
    if not uv_available():
        raise RuntimeError("uv is required; install uv before updating ScopeFoundry")

    _run(
        ["uv", "sync", "--upgrade-package", "ScopeFoundry"],
        project_folder,
    )

    from .project import init_project_folder

    reconciliation = init_project_folder(project_folder)
    return {
        "project_folder": project_folder,
        "reconciliation": reconciliation,
    }


def update_project(
    project_folder: Path,
    python: Optional[str] = None,
    conda_import: str = "skip",
) -> InstallerResult:
    project_folder = project_folder.expanduser().resolve()
    if not project_folder.is_dir():
        raise ValueError(f"Project Folder does not exist: {project_folder}")
    if not uv_available():
        raise RuntimeError("uv is required; install uv before updating a Project Folder")

    manifest = project_folder / "pyproject.toml"
    manifest_created = not manifest.is_file()
    git_initialized = False
    warnings = []
    conda_dependencies = []
    if manifest_created and conda_import == "import":
        try:
            conda_dependencies = export_conda_dependencies()
        except RuntimeError as err:
            warnings.append(str(err))

    if manifest_created:
        selected_python = python or "3.14"
        git_initialized = _init_uv(project_folder, selected_python)
        if conda_dependencies:
            _run(["uv", "add", *conda_dependencies], project_folder)
        elif conda_import == "import" and not warnings:
            warnings.append("No importable Conda dependencies were found")
    if _has_scopefoundry_requirement(project_folder):
        _run(["uv", "remove", "ScopeFoundry"], project_folder)

    _run(["uv", "add", "ScopeFoundry"], project_folder)
    _run(["uv", "sync", "--upgrade-package", "ScopeFoundry"], project_folder)

    from .project import init_project_folder

    reconciliation = init_project_folder(project_folder)
    skill_result = reconciliation.get("skill_sync_result")
    if skill_result is not None and getattr(skill_result, "errors", ()):
        warnings.append(
            "ScopeFoundry Skill synchronization warning: "
            + "; ".join(skill_result.errors)
        )
    skill_sync_error = reconciliation.get("skill_sync_error")
    if skill_sync_error:
        warnings.append(
            f"ScopeFoundry Skill synchronization warning: {skill_sync_error}"
        )

    return InstallerResult(
        project_folder=project_folder,
        python=python or "preserved",
        created=False,
        manifest_created=manifest_created,
        git_initialized=git_initialized,
        warnings=warnings,
    )
