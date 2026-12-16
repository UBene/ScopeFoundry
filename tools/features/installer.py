import subprocess
import os
import shutil
import json
from datetime import datetime
try:
    import tomllib
except ImportError:
    tomllib = None
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional


DEFAULT_PYTHON = "3.14"
MINIMUM_PYTHON_WITHOUT_WARNING = (3, 13)


@dataclass
class InstallerResult:
    project_folder: Path
    python: str
    created: bool
    manifest_created: bool = False
    git_initialized: bool = False
    warnings: List[str] = field(default_factory=list)
    imported: List[str] = field(default_factory=list)
    skipped: List[str] = field(default_factory=list)
    conflicts: List[str] = field(default_factory=list)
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
    return [str(Path(environment).expanduser().resolve()) for environment in environments]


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
        if not line or line.startswith("#"):
            continue
        if line == "python":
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
        ) + "\n",
        encoding="utf-8",
    )
    return snapshot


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
    _run(["uv", "venv", "--python", python], project_folder)
    print(f"Initialized uv in project folder: {project_folder}")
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
    if tomllib is None:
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
            continue
        if name in {"python", "pip", "setuptools", "wheel"}:
            skipped.append(f"{requirement}: excluded Conda/bootstrap package")
            continue
        if name not in existing:
            imported.append(requirement)
            continue
        if existing[name].strip().lower() == requirement.strip().lower():
            skipped.append(f"{requirement}: already present in pyproject.toml")
            continue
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
        pattern = r'"([^"]*(?:^|[\s<>=!~])?)"'
        lines = text.splitlines()
        updated = []
        replaced = False
        for line in lines:
            stripped = line.strip()
            if '"' not in stripped:
                updated.append(line)
                continue
            quoted = []
            start = 0
            while True:
                first = stripped.find('"', start)
                if first < 0:
                    break
                second = stripped.find('"', first + 1)
                if second < 0:
                    break
                quoted.append(stripped[first + 1:second])
                start = second + 1
            start = 0
            while True:
                first = stripped.find("'", start)
                if first < 0:
                    break
                second = stripped.find("'", first + 1)
                if second < 0:
                    break
                quoted.append(stripped[first + 1:second])
                start = second + 1
            if any(parse_dependency_name(item) == name for item in quoted):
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
                        replaced = True
                updated.append(updated_line)
            else:
                updated.append(line)
        text = "\n".join(updated)
        if text and not text.endswith("\n"):
            text += "\n"
    manifest.write_text(text, encoding="utf-8")


def create_advisory_snapshot(project_folder: Path) -> Optional[Path]:
    project_folder = project_folder.expanduser().resolve()
    project_folder.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    snapshot = project_folder / ".scopefoundry" / "migration" / timestamp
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

    conda = shutil.which("conda")
    if conda is not None:
        try:
            result = subprocess.run(
                [conda, "env", "export", "--from-history", "--no-builds"],
                cwd=str(project_folder),
                text=True,
                capture_output=True,
                check=True,
            )
        except subprocess.SubprocessError:
            result = None
        if result is not None:
            (snapshot / "conda-environment.yml").write_text(
                result.stdout,
                encoding="utf-8",
            )
            copied = True

    (snapshot / "manifest.txt").write_text(
        "\n".join(
            (
                f"timestamp={timestamp}",
                f"project_folder={project_folder}",
                f"pyproject.toml={'captured' if (snapshot / 'pyproject.toml').is_file() else 'none'}",
                f"requirements.txt={'captured' if (snapshot / 'requirements.txt').is_file() else 'none'}",
                f"conda-environment.yml={'captured' if (snapshot / 'conda-environment.yml').is_file() else 'none'}",
            )
        ) + "\n",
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
    if tomllib is None:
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


def create_project(
    project_folder: Path,
    app_name: Optional[str],
    python: str = DEFAULT_PYTHON,
) -> InstallerResult:
    project_folder = project_folder.expanduser().resolve()
    project_folder.mkdir(parents=True, exist_ok=True)
    if not uv_available():
        raise RuntimeError("uv is required; install uv before creating a Project Folder")
    policy_warnings = validate_python_policy(python)
    if any("incompatible" in warning.lower() or "unsupported" in warning.lower()
           for warning in policy_warnings):
        raise RuntimeError("; ".join(policy_warnings))

    manifest = project_folder / "pyproject.toml"
    manifest_created = not manifest.is_file()
    git_initialized = False
    warnings = policy_warnings
    imported = []
    skipped = []
    conflicts = []
    snapshot = None

    try:
        snapshot = create_advisory_snapshot(project_folder)
    except (OSError, subprocess.SubprocessError) as err:
        warnings.append(f"Advisory migration snapshot failed: {err}")
    if snapshot is not None:
        warnings.append(f"Advisory migration snapshot created: {snapshot}")

    if manifest_created:
        git_initialized = _init_uv(project_folder, python)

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
        imported=imported,
        skipped=skipped,
        conflicts=conflicts,
        snapshot=snapshot,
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
    conflict_decisions: Optional[Dict[str, str]] = None,
    conda_requirements: Optional[List[str]] = None,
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
    imported = []
    skipped = []
    conflicts = []
    snapshot = None
    if conda_import == "import":
        try:
            exported = (
                list(conda_requirements)
                if conda_requirements is not None
                else export_conda_dependencies()
            )
            conda_dependencies, skipped, conflicts = plan_conda_import(
                project_folder,
                exported,
                conflict_decisions,
            )
            imported = list(conda_dependencies)
        except RuntimeError as err:
            warnings.append(str(err))

    try:
        snapshot = create_advisory_snapshot(project_folder)
    except (OSError, subprocess.SubprocessError) as err:
        warnings.append(f"Advisory migration snapshot failed: {err}")
    if snapshot is not None:
        warnings.append(
            f"Advisory migration snapshot created: {snapshot}"
        )

    if manifest_created:
        selected_python = python or DEFAULT_PYTHON
        policy_warnings = validate_python_policy(selected_python)
        if any("incompatible" in warning.lower() or "unsupported" in warning.lower()
               for warning in policy_warnings):
            raise RuntimeError("; ".join(policy_warnings))
        warnings.extend(policy_warnings)
        git_initialized = _init_uv(project_folder, selected_python)
        if conda_dependencies:
            _run(["uv", "add", *conda_dependencies], project_folder)
        elif conda_import == "import" and not warnings:
            warnings.append("No importable Conda dependencies were found")
    else:
        selected_python = python
        if selected_python:
            policy_warnings = validate_python_policy(selected_python)
            if any("incompatible" in warning.lower() or "unsupported" in warning.lower()
                   for warning in policy_warnings):
                raise RuntimeError("; ".join(policy_warnings))
            warnings.extend(policy_warnings)
        constraint_error = validate_existing_python_constraints(
            project_folder,
            selected_python,
        )
        if constraint_error:
            raise ValueError(constraint_error)
        if conda_dependencies:
            replacements = [
                requirement
                for requirement in conda_dependencies
                if parse_dependency_name(requirement)
                in (conflict_decisions or {})
                and (conflict_decisions or {}).get(
                    parse_dependency_name(requirement),
                    "keep",
                ).lower() == "replace"
            ]
            replace_manifest_dependency(project_folder, replacements)
            missing = [
                requirement
                for requirement in conda_dependencies
                if requirement not in replacements
            ]
            if missing:
                _run(["uv", "add", *missing], project_folder)
            if replacements:
                _run(["uv", "add", *replacements], project_folder)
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
        imported=imported,
        skipped=skipped,
        conflicts=conflicts,
        snapshot=snapshot,
    )
