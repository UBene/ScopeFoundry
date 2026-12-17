import json
import os
import shutil
import subprocess
import sys
import tempfile
import re
from urllib.request import urlopen
from urllib.error import URLError
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable, Dict, Optional


@dataclass(frozen=True)
class RecommendationAction:
    id: str
    label: str
    description: str = ""


@dataclass(frozen=True)
class Recommendation:
    id: str
    title: str
    message: str
    severity: str
    scope: str
    state: str = "active"
    blocked_features: tuple = ()
    blocked_operations: tuple = ()
    actions: tuple = ()
    reason: str = ""

    def to_dict(self) -> dict:
        data = asdict(self)
        data["blocked_features"] = list(self.blocked_features)
        data["blocked_operations"] = list(self.blocked_operations)
        data["actions"] = [asdict(action) if hasattr(action, "__dataclass_fields__") else action for action in self.actions]
        return data


@dataclass(frozen=True)
class FeatureQueryResult:
    feature_id: str
    available: bool
    reasons: tuple = ()
    actions: tuple = ()

    def to_dict(self) -> dict:
        return {
            "feature_id": self.feature_id,
            "available": self.available,
            "reasons": list(self.reasons),
            "actions": [asdict(action) for action in self.actions],
        }


@dataclass(frozen=True)
class ResolutionResult:
    changed: bool
    recommendations: tuple = ()
    capabilities: tuple = ()

    def to_dict(self) -> dict:
        return {
            "changed": self.changed,
            "recommendations": [item.to_dict() for item in self.recommendations],
            "capabilities": [item.to_dict() for item in self.capabilities],
        }


@dataclass
class RecommendationContext:
    project_folder: Optional[Path] = None
    implementation_path: Optional[Path] = None
    application_config_path: Optional[Path] = None
    application_entry_path: Optional[Path] = None
    application_name: Optional[str] = None
    update_probe_result: Optional[dict] = None


Check = Callable[[RecommendationContext], Optional[Recommendation]]
Action = Callable[[RecommendationContext, dict], bool]


def _atomic_json_write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(data, file, indent=2)
            file.write("\n")
        if path.exists():
            os.chmod(temporary, stat_mode(path))
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def stat_mode(path: Path) -> int:
    import stat
    return stat.S_IMODE(path.stat().st_mode)


class RecommendationEngine:
    def __init__(
        self,
        project_folder=None,
        implementation_path=None,
        application_config_path=None,
        application_entry_path=None,
        application_name=None,
    ) -> None:
        self.context = RecommendationContext(
            project_folder=Path(project_folder).expanduser().resolve()
            if project_folder
            else None,
            implementation_path=Path(implementation_path).expanduser().resolve()
            if implementation_path
            else None,
            application_config_path=Path(application_config_path).expanduser().resolve()
            if application_config_path
            else None,
            application_entry_path=Path(application_entry_path).expanduser().resolve()
            if application_entry_path
            else None,
            application_name=application_name or None,
            update_probe_result=None,
        )
        self._checks: Dict[str, Check] = {}
        self._actions: Dict[str, Action] = {}
        self._register_builtin_recommendations()

    def register_check(self, recommendation_id: str, check: Check) -> None:
        self._checks[recommendation_id] = check

    def register_action(self, action_id: str, action: Action) -> None:
        self._actions[action_id] = action

    def _register_builtin_recommendations(self) -> None:
        self.register_check("project-association", _check_project_association)
        self.register_check("legacy-tools-config", _check_legacy_tools_config)
        self.register_check("git-availability", _check_git_availability)
        self.register_check("application-launcher", _check_application_launcher)
        self.register_check("windows-desktop-shortcut", _check_windows_desktop_shortcut)
        self.register_check("scopefoundry-update", _check_scopefoundry_update)

        self.register_action("open-project-folder", _open_project_folder)
        self.register_action("create-project-marker", _create_project_marker)
        self.register_action("select-project-folder", _select_project_folder)
        self.register_action("migrate-tools-config", _migrate_tools_config)
        self.register_action("delete-legacy-tools-config", _delete_legacy_tools_config)
        self.register_action("install-git-guidance", _git_guidance)
        self.register_action("create-app-launcher", _create_application_launcher)
        self.register_action("create-desktop-shortcut", _create_desktop_shortcut)
        self.register_action("update-scopefoundry", _update_scopefoundry)
        self.register_action("dismiss", self.dismiss)
        self.register_action("restore-dismissed", self.restore_dismissed)

    def refresh(self, check_ids=None) -> tuple:
        recommendations = []
        selected_ids = set(check_ids) if check_ids is not None else None
        for recommendation_id, check in self._checks.items():
            if selected_ids is not None and recommendation_id not in selected_ids:
                continue
            try:
                recommendation = check(self.context)
            except Exception as err:
                recommendation = Recommendation(
                    id=recommendation_id,
                    title="Recommendation could not be verified",
                    message=str(err),
                    severity="red",
                    scope="application",
                    state="stale",
                    reason="Verification failed",
                )
            if recommendation is not None:
                recommendation = self._apply_dismissal(recommendation)
                recommendations.append(recommendation)
        return tuple(recommendations)

    def get_recommendations(self) -> tuple:
        return self.refresh()

    def refresh_lightweight(self) -> tuple:
        return self.refresh(
            (
                "project-association",
                "legacy-tools-config",
                "git-availability",
                "application-launcher",
                "windows-desktop-shortcut",
            )
        )

    def set_update_probe_result(self, result: dict) -> tuple:
        self.context.update_probe_result = dict(result)
        return self.refresh()

    def top_severity(self) -> Optional[str]:
        active = [
            recommendation
            for recommendation in self.refresh()
            if recommendation.state == "active"
        ]
        if not active:
            return None
        for severity in ("red", "orange", "blue"):
            if any(
                recommendation.severity == severity
                for recommendation in active
            ):
                return severity
        return None

    def query_feature(self, feature_id: str) -> FeatureQueryResult:
        reasons = []
        actions = []
        for recommendation in self.refresh():
            if recommendation.state != "active":
                continue
            if feature_id not in recommendation.blocked_features:
                continue
            if recommendation.severity not in ("orange", "red"):
                continue
            reasons.append(recommendation.id)
            actions.extend(recommendation.actions)
        available = not reasons
        return FeatureQueryResult(feature_id, available, tuple(reasons), tuple(dict((action.id, action) for action in actions).values()))

    def resolve(self, recommendation_id: str, action_id: str, parameters=None) -> ResolutionResult:
        action = self._actions.get(action_id)
        if action is None:
            raise ValueError(f"Unknown recommendation action: {action_id}")
        before = {item.id: item.to_dict() for item in self.refresh()}
        changed = bool(action(self.context, dict(parameters or {})))
        recommendations = self.refresh()
        after = {item.id: item.to_dict() for item in recommendations}
        feature_ids = set()
        for record in before.values():
            feature_ids.update(record["blocked_features"])
        for record in after.values():
            feature_ids.update(record["blocked_features"])
        affected = tuple(
            self.query_feature(feature_id)
            for feature_id in sorted(feature_ids)
        )
        if action_id in ("dismiss", "restore-dismissed"):
            affected = tuple()
        return ResolutionResult(changed, recommendations, affected)

    def dismiss(self, context: RecommendationContext, parameters=None) -> bool:
        recommendation_id = (parameters or {}).get("recommendation_id")
        if not recommendation_id:
            return False
        scope = self._recommendation_scope(recommendation_id)
        if scope == "application":
            app_state = self._read_application_state()
            app_state.setdefault("recommendations", {})[recommendation_id] = {
                "decision": "dismissed"
            }
            self._write_application_state(app_state)
        else:
            state = self._read_project_state()
            state.setdefault("recommendations", {})[recommendation_id] = {
                "decision": "dismissed"
            }
            self._write_project_state(state)
        return True

    def restore_dismissed(self, context: RecommendationContext, parameters=None) -> bool:
        recommendation_id = (parameters or {}).get("recommendation_id")
        if not recommendation_id:
            return False
        removed = False
        scope = self._recommendation_scope(recommendation_id)
        if scope == "application":
            app_state = self._read_application_state()
            entries = app_state.setdefault("recommendations", {})
            if recommendation_id in entries:
                entries.pop(recommendation_id)
                removed = True
            self._write_application_state(app_state)
        else:
            state = self._read_project_state()
            entries = state.setdefault("recommendations", {})
            if recommendation_id in entries:
                entries.pop(recommendation_id)
                removed = True
            self._write_project_state(state)
        return removed

    def _recommendation_scope(self, recommendation_id: str) -> str:
        for recommendation in self.refresh():
            if recommendation.id == recommendation_id:
                return recommendation.scope
        check = self._checks.get(recommendation_id)
        if check is not None:
            recommendation = check(self.context)
            if recommendation is not None:
                return recommendation.scope
        return "project"

    def _read_project_state(self) -> dict:
        if self.context.project_folder is None:
            return {}
        path = self.context.project_folder / ".scopefoundry" / "recommendations.json"
        return _read_json(path)

    def _write_project_state(self, state: dict) -> None:
        if self.context.project_folder is None:
            raise ValueError("No Project Folder is associated")
        path = self.context.project_folder / ".scopefoundry" / "recommendations.json"
        _atomic_json_write(path, state)

    def _read_application_state(self) -> dict:
        path = self.context.application_config_path
        if path is None:
            return {}
        return _read_json(path)

    def _write_application_state(self, state: dict) -> None:
        path = self.context.application_config_path
        if path is None:
            raise ValueError("No Application configuration path is available")
        _atomic_json_write(path, state)

    def _apply_dismissal(self, recommendation: Recommendation) -> Recommendation:
        if recommendation.scope == "application":
            state = self._read_application_state()
        else:
            state = self._read_project_state()
        decision = state.get("recommendations", {}).get(recommendation.id, {})
        if decision.get("decision") == "dismissed":
            return Recommendation(
                id=recommendation.id,
                title=recommendation.title,
                message=recommendation.message,
                severity=recommendation.severity,
                scope=recommendation.scope,
                state="dismissed",
                blocked_features=recommendation.blocked_features,
                blocked_operations=recommendation.blocked_operations,
                actions=(
                    RecommendationAction(
                        "restore-dismissed",
                        "Restore recommendation",
                        "Stop hiding this recommendation.",
                    ),
                ),
                reason=recommendation.reason,
            )
        return recommendation


def _read_json(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _resolve_project_folder(context: RecommendationContext) -> Optional[Path]:
    if context.application_config_path is not None:
        config = _read_json(context.application_config_path)
        value = config.get("project_folder")
        if isinstance(value, str) and value.strip() and context.implementation_path:
            direct = (context.implementation_path / value).expanduser().resolve()
            if direct.is_dir() and (direct / ".scopefoundry" / "tools.ini").is_file():
                return direct
            marker = Path(".scopefoundry") / "tools.ini"
            for ancestor in (context.implementation_path, *context.implementation_path.parents):
                candidate = (ancestor / value).expanduser().resolve()
                if candidate.is_dir() and (candidate / marker).is_file():
                    return candidate
    return None


def _check_project_association(context: RecommendationContext) -> Optional[Recommendation]:
    if context.application_config_path is None:
        return None
    project_folder = _resolve_project_folder(context)
    if project_folder is not None:
        return None
    return Recommendation(
        id="project-association",
        title="Project Folder association unresolved",
        message="This Application is not associated with a valid Project Folder.",
        severity="orange",
        scope="application",
        blocked_features=("github-publish", "project-management"),
        actions=(
            RecommendationAction("select-project-folder", "Select Project Folder"),
        ),
        reason="The Application cannot resolve project_folder to a marked Project Folder.",
    )


def _legacy_tools_config_path(
    context: RecommendationContext,
) -> Optional[Path]:
    project_folder = _resolve_project_folder(context)
    if project_folder is None:
        project_folder = context.project_folder
    candidates = []
    if project_folder is not None:
        candidates.append(project_folder / "tools_defaults.ini")
    if context.implementation_path is not None:
        candidates.append(context.implementation_path / "tools_defaults.ini")
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def _check_legacy_tools_config(context: RecommendationContext) -> Optional[Recommendation]:
    legacy = _legacy_tools_config_path(context)
    if legacy is None:
        return None
    return Recommendation(
        id="legacy-tools-config",
        title="Legacy Tools configuration found",
        message="tools_defaults.ini should be migrated to .scopefoundry/tools.ini or removed.",
        severity="blue",
        scope="project",
        blocked_features=(),
        actions=(
            RecommendationAction("migrate-tools-config", "Migrate settings"),
            RecommendationAction("delete-legacy-tools-config", "Delete legacy file"),
        ),
        reason="A deprecated tools_defaults.ini file is present.",
    )


def _check_git_availability(context: RecommendationContext) -> Optional[Recommendation]:
    git_available = shutil.which("git") is not None
    if git_available:
        return None
    feature_ids = ("github-publish", "component-subtree-import", "component-subtree-update")
    return Recommendation(
        id="git-availability",
        title="Git is unavailable",
        message="Git is optional for normal Project Folder updates, but required for GitHub publishing and Component subtree workflows.",
        severity="orange",
        scope="project",
        blocked_features=feature_ids,
        actions=(
            RecommendationAction("install-git-guidance", "Show Git installation guidance"),
            RecommendationAction("dismiss", "Do not show again"),
        ),
        reason="Git is not available on PATH.",
    )


def _application_launcher_path(context: RecommendationContext) -> Optional[Path]:
    project_folder = _resolve_project_folder(context)
    entry_path = context.application_entry_path
    if project_folder is None or entry_path is None or not entry_path.is_file():
        return None
    if os.name == "nt" or sys.platform.startswith("win"):
        return (
            project_folder
            / ".scopefoundry"
            / f"{entry_path.stem}.bat"
        )
    elif sys.platform == "darwin":
        suffix = ".command"
    else:
        suffix = ".sh"
    return entry_path.parent / f"{entry_path.stem}{suffix}"


_INVALID_FILENAME_CHARS = re.compile(r'[\\/:*?"<>|]')


def _sanitize_filename(name: str) -> str:
    return _INVALID_FILENAME_CHARS.sub("_", name).strip() or "Application"


def _shortcut_name(context: RecommendationContext) -> Optional[str]:
    if context.application_name:
        return _sanitize_filename(context.application_name)
    if context.application_entry_path is not None:
        return context.application_entry_path.stem
    return None


def _scopefoundry_icon_path() -> Path:
    return (
        Path(__file__).resolve().parent
        / "base_app"
        / "icons"
        / "scopefoundry_logo2_1024.ico"
    )


def _windows_desktop_shortcut_path(
    context: RecommendationContext,
) -> Optional[Path]:
    name = _shortcut_name(context)
    if name is None:
        return None
    return Path.home() / "Desktop" / f"{name}.lnk"


def _application_launcher_location_message(
    context: RecommendationContext,
) -> str:
    launcher = _application_launcher_path(context)
    if launcher is None:
        return "A platform launcher will be created for this Application."
    if os.name == "nt" or sys.platform.startswith("win"):
        shortcut = _windows_desktop_shortcut_path(context)
        return (
            f"Windows: create {launcher} and a desktop shortcut at "
            f"{shortcut}."
        )
    if sys.platform == "darwin":
        return f"macOS: create the launcher beside the Application entry file at {launcher}."
    return f"Linux: create the launcher beside the Application entry file at {launcher}."


def _check_application_launcher(
    context: RecommendationContext,
) -> Optional[Recommendation]:
    launcher = _application_launcher_path(context)
    if launcher is None or launcher.is_file():
        return None
    if os.name == "nt" or sys.platform.startswith("win"):
        action_label = "Create launcher and desktop shortcut"
    else:
        action_label = "Create Application launcher"
    return Recommendation(
        id="application-launcher",
        title="Create a launcher for this Application",
        message=_application_launcher_location_message(context),
        severity="blue",
        scope="application",
        blocked_features=(),
        actions=(
            RecommendationAction(
                "create-app-launcher",
                action_label,
                "Create a launcher file for the currently running Application.",
            ),
        ),
        reason="The running Application has no launcher file in its resolved Project Folder.",
    )


def _check_windows_desktop_shortcut(
    context: RecommendationContext,
) -> Optional[Recommendation]:
    if not (os.name == "nt" or sys.platform.startswith("win")):
        return None
    launcher = _application_launcher_path(context)
    if launcher is None or not launcher.is_file():
        return None
    shortcut = _windows_desktop_shortcut_path(context)
    if shortcut is None or shortcut.is_file():
        return None
    return Recommendation(
        id="windows-desktop-shortcut",
        title="Create a desktop shortcut for this Application",
        message=(
            f"A Windows launcher exists at {launcher}, but no desktop "
            f"shortcut was found at {shortcut}."
        ),
        severity="blue",
        scope="application",
        blocked_features=(),
        actions=(
            RecommendationAction(
                "create-desktop-shortcut",
                "Create desktop shortcut",
                "Create a Windows desktop shortcut that launches this Application.",
            ),
        ),
        reason="The Windows launcher is present, but its desktop shortcut is missing.",
    )


def _is_newer_version(latest: str, installed: str) -> bool:
    try:
        from packaging.version import Version
        return Version(latest) > Version(installed)
    except ImportError:
        latest_numbers = tuple(
            int(part)
            for part in re.match(r"^(\d+(?:\.\d+)*)", latest).group(1).split(".")
        )
        installed_numbers = tuple(
            int(part)
            for part in re.match(r"^(\d+(?:\.\d+)*)", installed).group(1).split(".")
        )
        width = max(len(latest_numbers), len(installed_numbers))
        return latest_numbers + (0,) * (width - len(latest_numbers)) > installed_numbers + (0,) * (width - len(installed_numbers))
    except (AttributeError, ValueError):
        return False


def _probe_scopefoundry_update(project_folder: Path) -> dict:
    uv = shutil.which("uv")
    if uv is None:
        return {"error": "uv is unavailable, so the installed ScopeFoundry version could not be determined."}
    try:
        installed_result = subprocess.run(
            [
                "uv",
                "run",
                "--no-sync",
                "python",
                "-c",
                "import importlib.metadata as m; print(m.version('ScopeFoundry'))",
            ],
            cwd=str(project_folder),
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as error:
        return {"error": f"Could not determine the installed ScopeFoundry version: {error}"}
    if installed_result.returncode != 0:
        detail = installed_result.stderr.strip() or "uv could not resolve ScopeFoundry."
        return {"error": detail}
    installed = installed_result.stdout.strip()
    if not installed:
        return {"error": "uv did not report an installed ScopeFoundry version."}

    try:
        with urlopen(
            "https://pypi.org/pypi/ScopeFoundry/json",
            timeout=5,
        ) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (OSError, URLError, json.JSONDecodeError) as error:
        return {"error": f"Could not reach the ScopeFoundry package index: {error}"}
    latest = payload.get("info", {}).get("version")
    if not isinstance(latest, str) or not latest:
        return {"error": "The package index returned no ScopeFoundry version."}
    return {
        "installed": installed,
        "latest": latest,
        "update_available": _is_newer_version(latest, installed),
    }


def _check_scopefoundry_update(
    context: RecommendationContext,
) -> Optional[Recommendation]:
    project_folder = _resolve_project_folder(context)
    if project_folder is None:
        project_folder = context.project_folder
    if project_folder is None:
        return None
    if not (project_folder / "pyproject.toml").is_file():
        return None
    probe = context.update_probe_result
    if probe is None:
        return None

    error = probe.get("error")
    if error:
        return Recommendation(
            id="scopefoundry-update-check",
            title="Could not check for ScopeFoundry updates",
            message=f"Update availability could not be determined: {error}",
            severity="blue",
            scope="project",
            blocked_features=(),
            actions=(
                RecommendationAction(
                    "dismiss",
                    "Do not show again",
                ),
            ),
            reason=error,
        )
    if not probe.get("update_available"):
        return None
    installed = probe.get("installed", "unknown")
    latest = probe.get("latest", "unknown")
    return Recommendation(
        id="scopefoundry-update",
        title="Update ScopeFoundry",
        message=f"ScopeFoundry {latest} is available; this environment has {installed}.",
        severity="orange",
        scope="project",
        blocked_features=(),
        actions=(
            RecommendationAction(
                "update-scopefoundry",
                "Open ScopeFoundry update tools",
                "Open the update-project page in ScopeFoundry Tools.",
            ),
        ),
        reason=f"Latest release {latest} is newer than installed release {installed}.",
    )


def _open_project_folder(context: RecommendationContext, parameters: dict) -> bool:
    if context.project_folder is None:
        return False
    import subprocess
    try:
        if os.name == "nt":
            os.startfile(str(context.project_folder))
        elif shutil.which("open"):
            subprocess.Popen(["open", str(context.project_folder)])
        elif shutil.which("xdg-open"):
            subprocess.Popen(["xdg-open", str(context.project_folder)])
        else:
            return False
    except OSError:
        return False
    return True


def _create_project_marker(context: RecommendationContext, parameters: dict) -> bool:
    folder = Path(parameters["project_folder"]).expanduser().resolve() if parameters.get("project_folder") else context.project_folder
    if folder is None:
        return False
    from ScopeFoundry.tools.features.project import prepare_project_marker
    prepare_project_marker(folder)
    context.project_folder = folder
    if context.application_config_path and context.implementation_path:
        relative = os.path.relpath(folder, context.implementation_path).replace(os.sep, "/")
        config = _read_json(context.application_config_path)
        config["project_folder"] = relative
        _atomic_json_write(context.application_config_path, config)
    return True


def _select_project_folder(context: RecommendationContext, parameters: dict) -> bool:
    if not parameters.get("project_folder"):
        return False
    return _create_project_marker(context, parameters)


def _application_module_name(context: RecommendationContext) -> str:
    project_folder = _resolve_project_folder(context)
    entry_path = context.application_entry_path
    implementation_path = context.implementation_path
    if entry_path is None:
        return ""
    entry_module = entry_path.stem.replace("-", "_")
    if project_folder is None or implementation_path is None:
        return entry_module
    try:
        relative = implementation_path.resolve().relative_to(project_folder)
    except ValueError:
        return entry_module
    if not relative.parts:
        return entry_module
    folder = ".".join(
        part.replace("-", "_")
        for part in relative.parts
    )
    return f"{folder}.{entry_module}"


def _create_windows_desktop_shortcut(
    context: RecommendationContext,
    launcher: Path,
) -> bool:
    shortcut = _windows_desktop_shortcut_path(context)
    if shortcut is None:
        return False
    shortcut.parent.mkdir(parents=True, exist_ok=True)

    def ps_quote(value: Path) -> str:
        return str(value).replace("'", "''")

    icon_path = _scopefoundry_icon_path()
    icon_line = (
        f"$Shortcut.IconLocation = '{ps_quote(icon_path)},0'\n"
        if icon_path.is_file()
        else ""
    )
    script = (
        "$WshShell = New-Object -ComObject WScript.Shell\n"
        f"$Shortcut = $WshShell.CreateShortcut('{ps_quote(shortcut)}')\n"
        f"$Shortcut.TargetPath = '{ps_quote(launcher)}'\n"
        f"$Shortcut.WorkingDirectory = '{ps_quote(context.project_folder)}'\n"
        f"{icon_line}"
        "$Shortcut.Save()\n"
    )
    try:
        result = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                script,
            ],
            cwd=str(context.project_folder),
            capture_output=True,
            text=True,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0 and shortcut.is_file()


def _create_application_launcher(
    context: RecommendationContext,
    parameters: dict,
) -> bool:
    launcher = _application_launcher_path(context)
    project_folder = _resolve_project_folder(context)
    entry_path = context.application_entry_path
    if launcher is None or project_folder is None or entry_path is None:
        return False
    launcher.parent.mkdir(parents=True, exist_ok=True)
    module_name = _application_module_name(context)
    if launcher.suffix == ".bat":
        content = (
            "@echo off\r\n"
            f'cd /d "{project_folder}"\r\n'
            f"uv run python -m {module_name}\r\n"
        )
    else:
        content = (
            "#!/bin/sh\n"
            f'cd "{project_folder}" || exit 1\n'
            f"uv run python -m {module_name}\n"
        )
    launcher.write_text(content, encoding="utf-8", newline="")
    if launcher.suffix != ".bat":
        launcher.chmod(0o755)
    elif os.name == "nt" or sys.platform.startswith("win"):
        _create_windows_desktop_shortcut(context, launcher)
    return True


def _create_desktop_shortcut(
    context: RecommendationContext,
    parameters: dict,
) -> bool:
    launcher = _application_launcher_path(context)
    if launcher is None or not launcher.is_file():
        return False
    return _create_windows_desktop_shortcut(context, launcher)


def _migrate_tools_config(context: RecommendationContext, parameters: dict) -> bool:
    legacy = _legacy_tools_config_path(context)
    project_folder = _resolve_project_folder(context)
    if project_folder is None:
        project_folder = context.project_folder
    if legacy is None or project_folder is None:
        return False
    marker = project_folder / ".scopefoundry" / "tools.ini"
    import configparser

    legacy_config = configparser.ConfigParser(interpolation=None)
    legacy_config.optionxform = str
    legacy_config.read(legacy)
    marker_config = configparser.ConfigParser(interpolation=None)
    marker_config.optionxform = str
    if marker.is_file():
        marker_config.read(marker)
    marker.parent.mkdir(parents=True, exist_ok=True)
    for section in legacy_config.sections():
        if not marker_config.has_section(section):
            marker_config.add_section(section)
        for name, value in legacy_config.items(section):
            marker_config.set(section, name, value)
    with marker.open("w", encoding="utf-8") as file:
        marker_config.write(file)
    legacy.unlink()
    return True


def _delete_legacy_tools_config(context: RecommendationContext, parameters: dict) -> bool:
    legacy = _legacy_tools_config_path(context)
    if legacy is not None:
        legacy.unlink()
        return True
    return False


def _git_guidance(context: RecommendationContext, parameters: dict) -> bool:
    return shutil.which("git") is None


def _check_anaconda_to_uv_porting(
    context: RecommendationContext,
) -> Optional[Recommendation]:
    project_folder = context.project_folder
    if project_folder is None:
        return None
    marker = project_folder / ".scopefoundry" / "tools.ini"
    if not marker.is_file():
        return None
    from ScopeFoundry.tools.features.conda_porting import detect_conda_environment
    if detect_conda_environment() is None:
        return None
    return Recommendation(
        id="anaconda-to-uv-porting",
        title="Anaconda to uv Porting",
        message="A Conda environment is available. Open the dedicated porting workflow.",
        severity="blue",
        scope="project",
        blocked_features=(),
        blocked_operations=(),
        actions=(
            RecommendationAction(
                "open-port-conda-to-uv",
                "Open porting flow",
            ),
            RecommendationAction(
                "dismiss",
                "Dismiss",
                "Hide this recommendation for the Project Folder.",
            ),
        ),
        reason="An active Conda environment can be ported to uv separately.",
    )


def _open_port_conda_to_uv(
    context: RecommendationContext,
    parameters: dict,
) -> bool:
    project_folder = context.project_folder
    if project_folder is None:
        return False
    subprocess.Popen(
        [
            sys.executable,
            "-m",
            "ScopeFoundry",
            "tools",
            "--project-folder",
            str(project_folder),
            "--page",
            "port Conda to uv",
        ],
        cwd=str(project_folder),
    )
    return True


def register_tools_porting_recommendation(engine: RecommendationEngine) -> None:
    engine.register_check(
        "anaconda-to-uv-porting",
        _check_anaconda_to_uv_porting,
    )
    engine.register_action(
        "open-port-conda-to-uv",
        _open_port_conda_to_uv,
    )



def _update_scopefoundry(
    context: RecommendationContext,
    parameters: dict,
) -> bool:
    project_folder = _resolve_project_folder(context)
    if project_folder is None:
        project_folder = context.project_folder
    if project_folder is None:
        return False
    manifest = project_folder / "pyproject.toml"
    if not manifest.is_file():
        return False
    subprocess.Popen(
        [
            sys.executable,
            "-m",
            "ScopeFoundry",
            "tools",
            "--project-folder",
            str(project_folder),
            "--page",
            "update project",
        ],
        cwd=str(project_folder),
    )
    return True
