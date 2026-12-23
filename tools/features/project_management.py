import subprocess
import shutil
import re
import os
from datetime import datetime

from dataclasses import dataclass, field
from pathlib import Path
import sys
from typing import Dict, Iterable, List, Optional

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

DEFAULT_PYTHON = "3.14"
OFFICIAL_LATEST_SOURCE = "official-latest"
MINIMUM_PYTHON_WITHOUT_WARNING = (3, 13)


@dataclass
class InstallerResult:
    project_folder: Path
    python: str
    created: bool
    source: str = OFFICIAL_LATEST_SOURCE
    manifest_created: bool = False
    git_initialized: bool = False
    warnings: List[str] = field(default_factory=list)
    snapshot: Optional[Path] = None


def _run(command: Iterable[str], cwd: Path) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            list(command),
            cwd=str(cwd),
            text=True,
            capture_output=True,
            check=True,
        )
    except subprocess.CalledProcessError as error:
        detail = (error.stderr or error.stdout or "").strip()
        if detail:
            raise RuntimeError(detail) from error
        raise


def uv_available() -> bool:
    return shutil.which("uv") is not None


def ensure_uv_project_name(project_folder: Path) -> None:
    project_folder = project_folder.expanduser().resolve()
    manifest = project_folder / "pyproject.toml"
    if not manifest.is_file():
        return

    text = manifest.read_text(encoding="utf-8")
    try:
        data = tomllib.loads(text)
    except (tomllib.TOMLDecodeError, OSError):
        return

    project = data.get("project")
    if not isinstance(project, dict):
        return
    name = str(project.get("name", "")).strip()
    if name and name.lower() != "scopefoundry":
        return

    if re.search(r'(?m)^name\s*=', text):
        updated = re.sub(
            r'(?m)^name\s*=.*$',
            'name = "my_scopefoundry"',
            text,
            count=1,
        )
    else:
        updated = re.sub(
            r'(?m)^(\[project\]\s*)$',
            r'\1\nname = "my_scopefoundry"',
            text,
            count=1,
        )
    manifest.write_text(updated, encoding="utf-8")


def _init_uv(project_folder: Path, python: str) -> bool:
    project_folder = project_folder.expanduser().resolve()
    git_available = shutil.which("git") is not None
    vcs = "git" if git_available else "none"
    (project_folder / ".python-version").write_text(
        f"{python}\n",
        encoding="utf-8",
    )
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
    ensure_uv_project_name(project_folder)
    _run(["uv", "venv", "--clear", "--python", python], project_folder)
    return git_available


def _venv_python_path(project_folder: Path) -> Optional[Path]:
    project_folder = project_folder.expanduser().resolve()
    if os.name == "nt" or sys.platform.startswith("win"):
        python = project_folder / ".venv" / "Scripts" / "python.exe"
    else:
        python = project_folder / ".venv" / "bin" / "python"
    return python if python.is_file() else None


def _venv_matches_python(project_folder: Path, python: str) -> bool:
    project_folder = project_folder.expanduser().resolve()
    if not python:
        return True
    try:
        requested = tuple(int(part) for part in python.strip().split(".")[:2])
    except ValueError:
        return True

    cfg = project_folder / ".venv" / "pyvenv.cfg"
    if not cfg.is_file():
        return False
    text = cfg.read_text(encoding="utf-8", errors="replace")
    match = re.search(
        r"(?im)^\s*(?:version\s*=|version_info\s*=)\s*([0-9]+(?:\.[0-9]+)+)",
        text,
    )
    if match is None:
        return False
    try:
        installed = tuple(int(part) for part in match.group(1).split(".")[:2])
    except ValueError:
        return False
    return installed == requested


def ensure_uv_venv(project_folder: Path, python: Optional[str]) -> bool:
    project_folder = project_folder.expanduser().resolve()
    python_version = project_folder / ".python-version"
    target = python
    if not target and python_version.is_file():
        target = python_version.read_text(encoding="utf-8").strip()
    if not target:
        target = DEFAULT_PYTHON

    venv = project_folder / ".venv"
    python_path = _venv_python_path(project_folder)
    if not venv.is_dir():
        _run(["uv", "venv", "--python", target], project_folder)
        return True
    if python_path is None or not _venv_matches_python(project_folder, target):
        _run(["uv", "venv", "--clear", "--python", target], project_folder)
        return True
    return False


def create_advisory_snapshot(project_folder: Path) -> Optional[Path]:
    project_folder = project_folder.expanduser().resolve()
    project_folder.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    snapshot = project_folder / ".scopefoundry" / "snapshots" / timestamp
    snapshot.mkdir(parents=True, exist_ok=True)

    copied = False
    manifest = project_folder / "pyproject.toml"
    if manifest.is_file():
        shutil.copy2(manifest, snapshot / "pyproject.toml")
        copied = True

    requirements = project_folder / "requirements.txt"
    if requirements.is_file():
        shutil.copy2(requirements, snapshot / "requirements.txt")
        copied = True

    (snapshot / "manifest.txt").write_text(
        "\n".join(
            (
                f"timestamp={timestamp}",
                f"project_folder={project_folder}",
                f"pyproject.toml={'captured' if (snapshot / 'pyproject.toml').is_file() else 'none'}",
                f"requirements.txt={'captured' if (snapshot / 'requirements.txt').is_file() else 'none'}",
            )
        )
        + "\n",
        encoding="utf-8",
    )

    return snapshot


def validate_python_policy(python: str) -> List[str]:
    try:
        parts = [int(part) for part in python.strip().split(".")]
    except ValueError:
        return [f"Unsupported Python version '{python}'"]
    if len(parts) < 2:
        return [f"Unsupported Python version '{python}'"]

    version = ".".join(str(part) for part in parts)
    warnings = []
    if tuple(parts[:2]) < MINIMUM_PYTHON_WITHOUT_WARNING:
        warnings.append(
            f"Python {version} is 3.12 or below and may have compatibility limitations"
        )
    return warnings


def validate_existing_python_constraints(
    project_folder: Path,
    selected_python: Optional[str],
) -> Optional[str]:
    project_folder = project_folder.expanduser().resolve()
    python_version = project_folder / ".python-version"
    if selected_python and python_version.is_file():
        existing = python_version.read_text(encoding="utf-8").strip()
        if existing and existing != selected_python:
            return (
                f"Selected Python {selected_python} conflicts with "
                f".python-version ({existing}); existing constraints were preserved"
            )
    manifest = project_folder / "pyproject.toml"
    if not manifest.is_file():
        return None
    try:
        data = tomllib.loads(manifest.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, OSError):
        return None
    constraint = data.get("project", {}).get("requires-python")
    if selected_python and constraint:
        try:
            from packaging.specifiers import SpecifierSet
            from packaging.version import Version

            if not SpecifierSet(str(constraint)).contains(Version(selected_python)):
                return (
                    f"Selected Python {selected_python} is outside "
                    f"requires-python '{constraint}'; existing constraints were preserved"
                )
        except ImportError:
            pass
    return None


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


def scopefoundry_dependency_spec(source: str) -> str:
    source = str(source).strip()
    if not source:
        raise ValueError("Source must not be empty")
    if source == OFFICIAL_LATEST_SOURCE:
        return "ScopeFoundry"

    release_match = re.fullmatch(
        r"v?(\d+\.\d+\.\d+(?:(?:a|b|rc|\.dev)\d+)?(?:\+[0-9A-Za-z.-]+)?)",
        source,
    )
    if release_match:
        return f"ScopeFoundry=={release_match.group(1)}"

    artifact_url = source.split("#", 1)[0].split("?", 1)[0].lower()
    if source.startswith(("http://", "https://")) and artifact_url.endswith(
        (".whl", ".tar.gz", ".tar.bz2", ".zip")
    ):
        if "github.com/" in source.lower() and "/releases/" not in source.lower():
            raise ValueError(
                "GitHub package sources must be release assets under "
                "/releases/download/"
            )
        return f"ScopeFoundry @ {source}"

    if source.startswith("git+"):
        git_url = source
    elif source.startswith("git@"):
        git_url = f"git+ssh://{source}"
    elif source.startswith(("http://", "https://", "ssh://")):
        git_url = f"git+{source}"
    else:
        repository = Path(source).expanduser()
        if repository.exists():
            git_url = f"git+file://{repository.resolve().as_posix()}"
        else:
            raise ValueError(
                "Source must be 'official-latest', a release tag/version "
                "(for example 'v2.5.0'), or a Git repository URL/path"
            )
    return f"ScopeFoundry @ {git_url}"


def reconcile_scopefoundry_dependency(
    project_folder: Path,
    source: str,
    upgrade: bool = False,
) -> None:
    if _has_scopefoundry_requirement(project_folder):
        _run(["uv", "remove", "ScopeFoundry"], project_folder)
    _run(
        ["uv", "add", scopefoundry_dependency_spec(source)],
        project_folder,
    )
    if upgrade:
        _run(["uv", "sync", "--upgrade-package", "ScopeFoundry"], project_folder)
    else:
        _run(["uv", "sync"], project_folder)


def create_project(
    project_folder: Path,
    app_name: Optional[str],
    python: str = DEFAULT_PYTHON,
    source: str = OFFICIAL_LATEST_SOURCE,
) -> InstallerResult:
    project_folder = project_folder.expanduser().resolve()
    project_folder.mkdir(parents=True, exist_ok=True)
    ensure_uv_project_name(project_folder)
    if not uv_available():
        raise RuntimeError(
            "uv is required; install uv before creating a Project Folder"
        )
    policy_warnings = validate_python_policy(python)
    if any(
        "incompatible" in warning.lower() or "unsupported" in warning.lower()
        for warning in policy_warnings
    ):
        raise RuntimeError("; ".join(policy_warnings))

    manifest = project_folder / "pyproject.toml"
    manifest_created = not manifest.is_file()
    git_initialized = False
    warnings = policy_warnings
    snapshot = None

    try:
        snapshot = create_advisory_snapshot(project_folder)
    except (OSError, subprocess.SubprocessError) as err:
        warnings.append(f"Advisory snapshot failed: {err}")
    if snapshot is not None:
        warnings.append(f"Advisory snapshot created: {snapshot}")

    if manifest_created:
        git_initialized = _init_uv(project_folder, python)

    ensure_uv_venv(project_folder, python)
    reconcile_scopefoundry_dependency(project_folder, source)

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
        source=source,
        manifest_created=manifest_created,
        git_initialized=git_initialized,
        warnings=warnings,
        snapshot=snapshot,
    )


def upgrade_scopefoundry(
    project_folder: Path,
    source: str = OFFICIAL_LATEST_SOURCE,
) -> dict:
    project_folder = project_folder.expanduser().resolve()
    if not project_folder.is_dir():
        raise ValueError(f"Project Folder does not exist: {project_folder}")
    if not (project_folder / "pyproject.toml").is_file():
        raise ValueError("Project Folder has no pyproject.toml")
    if not uv_available():
        raise RuntimeError("uv is required; install uv before updating ScopeFoundry")

    reconcile_scopefoundry_dependency(project_folder, source, upgrade=True)

    from .project import init_project_folder

    reconciliation = init_project_folder(project_folder)
    return {
        "project_folder": project_folder,
        "reconciliation": reconciliation,
    }


def update_project(
    project_folder: Path,
    python: Optional[str] = None,
    source: str = OFFICIAL_LATEST_SOURCE,
) -> InstallerResult:
    project_folder = project_folder.expanduser().resolve()
    if not project_folder.is_dir():
        raise ValueError(f"Project Folder does not exist: {project_folder}")
    ensure_uv_project_name(project_folder)
    if not uv_available():
        raise RuntimeError(
            "uv is required; install uv before updating a Project Folder"
        )

    manifest = project_folder / "pyproject.toml"
    manifest_created = not manifest.is_file()
    git_initialized = False
    warnings = []
    snapshot = None
    try:
        snapshot = create_advisory_snapshot(project_folder)
    except (OSError, subprocess.SubprocessError) as err:
        warnings.append(f"Advisory snapshot failed: {err}")
    if snapshot is not None:
        warnings.append(f"Advisory snapshot created: {snapshot}")

    if manifest_created:
        selected_python = python or DEFAULT_PYTHON
        policy_warnings = validate_python_policy(selected_python)
        if any(
            "incompatible" in warning.lower() or "unsupported" in warning.lower()
            for warning in policy_warnings
        ):
            raise RuntimeError("; ".join(policy_warnings))
        warnings.extend(policy_warnings)
        git_initialized = _init_uv(project_folder, selected_python)
    else:
        selected_python = python
        if selected_python:
            policy_warnings = validate_python_policy(selected_python)
            if any(
                "incompatible" in warning.lower() or "unsupported" in warning.lower()
                for warning in policy_warnings
            ):
                raise RuntimeError("; ".join(policy_warnings))
            warnings.extend(policy_warnings)
        constraint_error = validate_existing_python_constraints(
            project_folder,
            selected_python,
        )
        if constraint_error:
            raise ValueError(constraint_error)
    ensure_uv_venv(project_folder, selected_python)
    reconcile_scopefoundry_dependency(project_folder, source, upgrade=True)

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
        source=source,
        manifest_created=manifest_created,
        git_initialized=git_initialized,
        warnings=warnings,
        snapshot=snapshot,
    )
