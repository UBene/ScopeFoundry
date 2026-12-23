import json
import os
import shutil
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple


DEFAULT_PROFILE_METADATA = {
    "load_window_positions": True,
    "adjust_main_window_size": False,
    "favorite": False,
}


class ProfileError(RuntimeError):
    pass


class ProfileDuplicateError(ProfileError):
    pass


class ProfileNotFoundError(ProfileError):
    pass


class InvalidProfileNameError(ProfileError):
    pass


@dataclass(frozen=True)
class ProfileLoadResult:
    name: str
    success: bool
    error: Optional[Exception] = None


@dataclass(frozen=True)
class ProfileStartupPlan:
    action: str
    profile_name: str = ""
    legacy_ini_files: Tuple[Path, ...] = ()


class ProfileStore:
    def __init__(self, profiles_dir: Path, application=None):
        self.profiles_dir = Path(profiles_dir)
        self.application = application

    def set_profiles_dir(self, profiles_dir: Path) -> None:
        self.profiles_dir = Path(profiles_dir)

    def profile_names(self) -> List[str]:
        if not self.profiles_dir.is_dir():
            return []
        return sorted(
            profile_dir.name
            for profile_dir in self.profiles_dir.iterdir()
            if profile_dir.is_dir()
            and (profile_dir / "settings.ini").is_file()
        )

    def exists(self, name: str) -> bool:
        return (self.profiles_dir / name / "settings.ini").is_file()

    def profile_dir(self, name: str) -> Path:
        return self.profiles_dir / name

    @staticmethod
    def _validate_name(name: str) -> str:
        name = name.strip()
        if not name or Path(name).name != name or name in (".", ".."):
            raise InvalidProfileNameError(
                "Profile name must be a non-empty directory name."
            )
        return name

    def _load_settings(self, path: Path) -> Dict[str, Any]:
        if self.application is not None:
            return dict(self.application.read_settings_file(path))
        raise RuntimeError("ProfileStore requires an application adapter.")

    def _save_settings(self, path: Path, settings: Mapping[str, Any]) -> None:
        if self.application is None:
            raise RuntimeError("ProfileStore requires an application adapter.")
        self.application.save_settings_file(path, settings)

    def read_settings(self, name: str) -> Dict[str, Any]:
        path = self.profile_dir(name) / "settings.ini"
        if not path.is_file():
            raise ProfileNotFoundError(
                f"Could not find the settings file for Profile '{name}'."
            )
        return self._load_settings(path)

    def read_positions(self, name: str) -> Dict[str, Any]:
        path = self.profile_dir(name) / "window_positions.json"
        if not path.is_file():
            return {}
        try:
            if self.application is not None:
                return dict(
                    self.application.read_window_positions_file(path)
                )
            return {}
        except (OSError, json.JSONDecodeError):
            return {}

    def read_metadata(self, name: str) -> Dict[str, Any]:
        metadata = dict(DEFAULT_PROFILE_METADATA)
        if not name:
            return metadata
        path = self.profile_dir(name) / "metadata.json"
        if not path.is_file():
            return metadata
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return metadata
        if not isinstance(saved, dict):
            return metadata
        for key in metadata:
            if isinstance(saved.get(key), bool):
                metadata[key] = saved[key]
        return metadata

    def write_metadata(self, name: str, metadata: Mapping[str, Any]) -> None:
        profile_dir = self.profile_dir(name)
        profile_dir.mkdir(parents=True, exist_ok=True)
        path = profile_dir / "metadata.json"
        existing = {}
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                existing = saved
        except (OSError, json.JSONDecodeError):
            pass
        existing.update(metadata)
        path.write_text(json.dumps(existing, indent=2) + "\n", encoding="utf-8")

    def create(
        self,
        name: str,
        settings: Mapping[str, Any],
        positions: Mapping[str, Any],
        metadata: Optional[Mapping[str, Any]] = None,
    ) -> None:
        name = self._validate_name(name)
        if self.exists(name):
            raise ProfileDuplicateError(
                f"A Profile named '{name}' already exists."
            )
        self._replace_directory(
            name=name,
            settings=settings,
            positions=positions,
            metadata=metadata or dict(DEFAULT_PROFILE_METADATA),
            replacing=False,
        )

    def update(
        self,
        name: str,
        settings: Mapping[str, Any],
        positions: Mapping[str, Any],
        metadata: Optional[Mapping[str, Any]] = None,
    ) -> None:
        name = self._validate_name(name)
        if not self.exists(name):
            raise ProfileNotFoundError(
                f"Could not find Profile '{name}'."
            )
        self._replace_directory(
            name=name,
            settings=settings,
            positions=positions,
            metadata=metadata or self.read_metadata(name),
            replacing=True,
        )

    def _replace_directory(
        self,
        name: str,
        settings: Mapping[str, Any],
        positions: Mapping[str, Any],
        metadata: Mapping[str, Any],
        replacing: bool,
    ) -> None:
        self.profiles_dir.mkdir(parents=True, exist_ok=True)
        target = self.profile_dir(name)
        staged = Path(
            tempfile.mkdtemp(
                prefix=f".{name}.",
                dir=self.profiles_dir,
            )
        )
        backup = self.profiles_dir / f".{name}.{uuid.uuid4().hex}.old"
        try:
            self._save_settings(staged / "settings.ini", settings)
            if self.application is None:
                raise RuntimeError("ProfileStore requires an application adapter.")
            self.application.save_window_positions_file(
                staged / "window_positions.json",
                positions,
            )
            (staged / "metadata.json").write_text(
                json.dumps(metadata, indent=2) + "\n",
                encoding="utf-8",
            )
            if replacing:
                os.replace(target, backup)
            os.replace(staged, target)
            if replacing:
                shutil.rmtree(backup)
        except Exception as error:
            if replacing and backup.is_dir() and not target.exists():
                os.replace(backup, target)
            raise ProfileError(f"Could not save Profile '{name}'.") from error
        finally:
            if staged.is_dir():
                shutil.rmtree(staged, ignore_errors=True)
            if backup.is_dir():
                shutil.rmtree(backup, ignore_errors=True)

    def delete(self, name: str) -> None:
        name = self._validate_name(name)
        profile_dir = self.profile_dir(name)
        if not profile_dir.is_dir():
            raise ProfileNotFoundError(
                f"Could not find Profile '{name}'."
            )
        shutil.rmtree(profile_dir)

    def read_legacy_settings(self, path: Path) -> Dict[str, Any]:
        return self._load_settings(Path(path))


class ProfileApplicationAdapter:
    def __init__(self, app):
        self.app = app

    def get_setting_paths(self) -> Iterable[str]:
        return self.app.get_setting_paths()

    def setting_is_read_only(self, path: str) -> bool:
        return bool(self.app._setting_paths[path].ro)

    def read_settings(
        self,
        paths: Iterable[str],
        ini_string_value: bool = True,
    ) -> Dict[str, Any]:
        return self.app.read_settings(paths, ini_string_value=ini_string_value)

    def read_settings_file(self, path: Path) -> Dict[str, Any]:
        return self.app.read_settings_file(path)

    def save_settings_file(
        self,
        path: Path,
        settings: Mapping[str, Any],
    ) -> None:
        self.app.settings_save_dict(path, settings)

    def load_settings(self, path: Path) -> None:
        if getattr(self.app, "no_ui", False):
            self.app.settings_load_ini(path, show_report=False)
        else:
            self.app.settings_load_ini(path)

    def get_window_positions(self) -> Dict[str, Any]:
        if getattr(self.app, "no_ui", False):
            return {}
        return self.app.get_window_positions()

    def read_window_positions_file(self, path: Path) -> Dict[str, Any]:
        return self.app.read_window_positions_file(path)

    def save_window_positions_file(
        self,
        path: Path,
        positions: Mapping[str, Any],
    ) -> None:
        self.app.save_window_positions_file(path, positions)

    def load_window_positions(
        self,
        path: Path,
        adjust_main_window_size: bool = True,
    ) -> None:
        self.app.load_window_positions_json(
            path,
            adjust_main_window_size,
        )


class ProfileConfigurationAdapter:
    def __init__(self, app):
        self.app = app

    def read_startup_profile(self) -> str:
        return self.app.configuration_handler.get_config_value(
            "startup_profile",
            "",
        )

    def set_startup_profile(self, name: str) -> None:
        self.app.configuration_handler.set_config_value(
            "startup_profile",
            name,
        )


class ProfileManager:
    def __init__(
        self,
        app,
        profiles_dir: Path,
        application=None,
        configuration=None,
        store=None,
    ):
        self.app = app
        self.application = application or ProfileApplicationAdapter(app)
        self.configuration = configuration or ProfileConfigurationAdapter(app)
        self.store = store or ProfileStore(profiles_dir, self.application)
        self.store.set_profiles_dir(profiles_dir)
        self.startup_profile_name = self.configuration.read_startup_profile()
        self.selected_profile_name = self.startup_profile_name

    def set_profiles_dir(self, profiles_dir: Path) -> None:
        self.store.set_profiles_dir(profiles_dir)

    def profile_names(self) -> List[str]:
        return self.store.profile_names()

    def read_metadata(self, name: str) -> Dict[str, Any]:
        return self.store.read_metadata(name)

    def write_metadata(
        self,
        name: str,
        metadata: Mapping[str, Any],
    ) -> None:
        self.store.write_metadata(name, metadata)

    def set_selected_profile(self, name: str) -> None:
        self.selected_profile_name = name

    def set_startup_profile(self, name: str) -> None:
        self.configuration.set_startup_profile(name)
        self.startup_profile_name = name

    def read_settings(self, name: str) -> Dict[str, Any]:
        return self.store.read_settings(name)

    def set_setting(self, name: str, path: str, value: Any) -> None:
        name = ProfileStore._validate_name(name)
        settings = self.store.read_settings(name)
        settings[path] = value
        self.store.update(
            name,
            settings,
            self.store.read_positions(name),
            self.store.read_metadata(name),
        )

    def remove_setting(self, name: str, path: str) -> None:
        name = ProfileStore._validate_name(name)
        settings = self.store.read_settings(name)
        settings.pop(path, None)
        self.store.update(
            name,
            settings,
            self.store.read_positions(name),
            self.store.read_metadata(name),
        )

    def _resolve_setting_paths(
        self,
        include_app: bool,
        hardware_names,
        measurement_names,
        setting_paths,
    ) -> List[str]:
        if setting_paths is not None:
            return [
                path
                for path in setting_paths
                if path in set(self.application.get_setting_paths())
                and not self.application.setting_is_read_only(path)
            ]

        prefixes = []
        if include_app:
            prefixes.append("app/")
        prefixes.extend(f"hw/{name}/" for name in hardware_names)
        prefixes.extend(f"mm/{name}/" for name in measurement_names)
        return [
            path
            for path in self.application.get_setting_paths()
            if any(path.startswith(prefix) for prefix in prefixes)
            and not self.application.setting_is_read_only(path)
        ]

    def save(
        self,
        name: str,
        include_app: bool = True,
        hardware_names=(),
        measurement_names=(),
        setting_paths=None,
        select_profile: bool = True,
        setting_values=None,
        metadata=None,
        include_window_positions: bool = True,
    ) -> None:
        name = ProfileStore._validate_name(name)
        paths = self._resolve_setting_paths(
            include_app,
            hardware_names,
            measurement_names,
            setting_paths,
        )
        if setting_values is None:
            settings = self.application.read_settings(
                paths,
                ini_string_value=True,
            )
        else:
            settings = {
                path: setting_values[path]
                for path in paths
                if path in setting_values
            }
        positions = (
            self.application.get_window_positions()
            if include_window_positions
            else {}
        )
        self.store.create(
            name,
            settings,
            positions,
            metadata or dict(DEFAULT_PROFILE_METADATA),
        )
        if select_profile:
            self.set_selected_profile(name)

    def update(
        self,
        name: str,
        include_app: bool = True,
        hardware_names=(),
        measurement_names=(),
        setting_paths=None,
        select_profile: bool = True,
        setting_values=None,
        metadata=None,
        include_window_positions: bool = True,
    ) -> None:
        name = ProfileStore._validate_name(name)
        paths = self._resolve_setting_paths(
            include_app,
            hardware_names,
            measurement_names,
            setting_paths,
        )
        if setting_values is None:
            settings = self.application.read_settings(
                paths,
                ini_string_value=True,
            )
        else:
            settings = {
                path: setting_values[path]
                for path in paths
                if path in setting_values
            }
        positions = (
            self.application.get_window_positions()
            if include_window_positions
            else {}
        )
        self.store.update(
            name,
            settings,
            positions,
            metadata or self.store.read_metadata(name),
        )
        if select_profile:
            self.set_selected_profile(name)

    def load(
        self,
        name: str,
        load_window_positions: bool = True,
    ) -> ProfileLoadResult:
        name = ProfileStore._validate_name(name)
        try:
            settings_path = self.store.profile_dir(name) / "settings.ini"
            if not settings_path.is_file():
                raise ProfileNotFoundError(
                    f"Could not find the settings file for Profile '{name}'."
                )
            self.application.load_settings(settings_path)
        except Exception as error:
            return ProfileLoadResult(name=name, success=False, error=error)

        self.set_selected_profile(name)
        metadata = self.store.read_metadata(name)
        if load_window_positions and metadata["load_window_positions"]:
            positions_path = self.store.profile_dir(name) / "window_positions.json"
            if positions_path.is_file():
                try:
                    self.application.load_window_positions(
                        positions_path,
                        metadata["adjust_main_window_size"],
                    )
                except Exception:
                    pass
        return ProfileLoadResult(name=name, success=True)

    def delete(self, name: str) -> None:
        name = ProfileStore._validate_name(name)
        names_before = self.store.profile_names()
        try:
            deleted_index = names_before.index(name)
        except ValueError:
            deleted_index = -1
        self.store.delete(name)
        remaining = self.store.profile_names()
        fallback = ""
        if deleted_index >= 0:
            if deleted_index + 1 < len(names_before):
                candidate = names_before[deleted_index + 1]
                fallback = candidate if candidate in remaining else ""
            if not fallback and deleted_index > 0:
                candidate = names_before[deleted_index - 1]
                fallback = candidate if candidate in remaining else ""
        elif remaining:
            fallback = remaining[0]

        if self.selected_profile_name == name:
            self.set_selected_profile(fallback)

        if self.startup_profile_name == name:
            if fallback:
                self.set_startup_profile(fallback)
            else:
                positions = self.application.get_window_positions()
                self.store.create(
                    "start_up",
                    {},
                    positions,
                    dict(DEFAULT_PROFILE_METADATA),
                )
                self.set_startup_profile("start_up")

    def startup_plan(
        self,
        legacy_ini_files: Iterable[Path],
    ) -> ProfileStartupPlan:
        legacy_files = tuple(sorted(
            (Path(path) for path in legacy_ini_files),
            key=lambda path: str(path),
        ))

        if self.startup_profile_name:
            startup_path = (
                self.store.profile_dir(self.startup_profile_name)
                / "settings.ini"
            )
            if startup_path.is_file():
                return ProfileStartupPlan(
                    action="load",
                    profile_name=self.startup_profile_name,
                )
            self.set_startup_profile("")

        start_up_path = self.store.profile_dir("start_up") / "settings.ini"
        if start_up_path.is_file():
            self.set_startup_profile("start_up")
            return ProfileStartupPlan(action="load", profile_name="start_up")

        if legacy_files:
            return ProfileStartupPlan(
                action="migrate",
                legacy_ini_files=legacy_files,
            )

        return ProfileStartupPlan(action="create_blank")

    def initialize_startup_profile_non_interactively(
        self,
        legacy_ini_files: Iterable[Path],
    ) -> ProfileLoadResult:
        plan = self.startup_plan(legacy_ini_files)
        if plan.action == "load":
            return self.load(
                plan.profile_name,
                load_window_positions=False,
            )

        if plan.action == "migrate":
            legacy_files = list(plan.legacy_ini_files)
            if len(legacy_files) == 1:
                try:
                    setting_values = self.read_legacy_settings(legacy_files[0])
                except Exception as error:
                    self.app.log.warning(
                        "Could not migrate startup settings from %s without UI: %s",
                        legacy_files[0],
                        error,
                    )
                else:
                    self.save(
                        "start_up",
                        setting_paths=list(setting_values),
                        setting_values=setting_values,
                        include_window_positions=False,
                    )
                    self.set_startup_profile("start_up")
                    return self.load(
                        "start_up",
                        load_window_positions=False,
                    )
            else:
                self.app.log.warning(
                    "Multiple legacy startup Settings files are available; "
                    "an empty start_up Profile will be used without UI."
                )

        self.save(
            "start_up",
            setting_paths=[],
            include_window_positions=False,
        )
        self.set_startup_profile("start_up")
        return self.load(
            "start_up",
            load_window_positions=False,
        )

    def read_legacy_settings(self, path: Path) -> Dict[str, Any]:
        return self.store.read_legacy_settings(path)
