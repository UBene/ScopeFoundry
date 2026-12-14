import configparser
import os
import sys
from pathlib import Path

from ScopeFoundry.base_app.skill_sync import sync_shipped_skills

from .new_app import new_app


HARDWARE_FOLDER_SETTING = "new hardware/ScopeFoundryHW_dir"
PUBLISH_FOLDER_SETTING = "publish HW on GitHub/ScopeFoundryHW_dir"
LEGACY_HARDWARE_FOLDER_SETTING = "new hardware/ScopeFoundryHW folder"

DEFAULT_TOOLS_SETTINGS = {
    "new hardware/authors": "",
    HARDWARE_FOLDER_SETTING: "",
    PUBLISH_FOLDER_SETTING: "",
    "publish HW on GitHub/gh_username": "",
    "publish HW on GitHub/private_or_public": "--public",
}

PROJECT_MARKER_DIRECTORY = ".scopefoundry"
PROJECT_MARKER_FILE = "tools.ini"


def project_marker_path(project_folder: Path) -> Path:
    project_folder = Path(project_folder).expanduser().resolve()
    return project_folder / PROJECT_MARKER_DIRECTORY / PROJECT_MARKER_FILE


def prepare_project_marker(project_folder: Path) -> Path:
    project_folder = Path(project_folder).expanduser().resolve()
    project_folder.mkdir(parents=True, exist_ok=True)
    marker_path = project_marker_path(project_folder)
    marker_path.parent.mkdir(parents=True, exist_ok=True)

    config = configparser.ConfigParser(interpolation=None)
    config.optionxform = str
    if marker_path.is_file():
        config.read(marker_path)

    folder = "ScopeFoundryHW"
    for path in (
        HARDWARE_FOLDER_SETTING,
        LEGACY_HARDWARE_FOLDER_SETTING,
        PUBLISH_FOLDER_SETTING,
    ):
        section, name = path.rsplit("/", 1)
        if config.has_option(section, name):
            saved_folder = Path(config.get(section, name)).expanduser()
            if saved_folder.is_absolute():
                try:
                    folder = saved_folder.resolve().relative_to(project_folder).as_posix()
                except ValueError:
                    folder = os.path.relpath(
                        saved_folder.resolve(),
                        project_folder,
                    ).replace(os.sep, "/")
            else:
                folder = Path(os.path.normpath(str(saved_folder))).as_posix()
            break
    old_section, old_name = LEGACY_HARDWARE_FOLDER_SETTING.rsplit("/", 1)
    if config.has_option(old_section, old_name):
        config.remove_option(old_section, old_name)

    for flat_path, value in DEFAULT_TOOLS_SETTINGS.items():
        section, name = flat_path.rsplit("/", 1)
        if not config.has_section(section):
            config.add_section(section)
        if flat_path in (HARDWARE_FOLDER_SETTING, PUBLISH_FOLDER_SETTING):
            value = folder
            config.set(section, name, value)
        elif not config.has_option(section, name):
            config.set(section, name, str(value))

    with marker_path.open("w", encoding="utf-8") as file:
        config.write(file)
    return marker_path


def prepare_tools_defaults(project_folder: Path) -> Path:
    return prepare_project_marker(project_folder)


def create_project_launcher(project_folder: Path) -> Path:
    project_folder = Path(project_folder).expanduser().resolve()
    project_folder.mkdir(parents=True, exist_ok=True)

    if os.name == "nt" or sys.platform.startswith("win"):
        launcher = project_folder / "ScopeFoundryTools.bat"
        content = (
            "@echo off\r\n"
            'cd /d "%~dp0"\r\n'
            "uv run python -m ScopeFoundry tools\r\n"
        )
    elif sys.platform == "darwin":
        launcher = project_folder / "ScopeFoundryTools.command"
        content = (
            "#!/bin/sh\n"
            'cd "$(dirname "$0")" || exit 1\n'
            "uv run python -m ScopeFoundry tools\n"
        )
    else:
        launcher = project_folder / "ScopeFoundryTools.sh"
        content = (
            "#!/bin/sh\n"
            'cd "$(dirname "$0")" || exit 1\n'
            "uv run python -m ScopeFoundry tools\n"
        )

    with launcher.open("w", encoding="utf-8", newline="") as file:
        file.write(content)
    if hasattr(launcher, "chmod") and not os.name == "nt":
        launcher.chmod(0o755)
    return launcher


def init_project_folder(project_folder=None, app_name=None) -> dict:
    project_folder = Path(project_folder or Path.cwd()).expanduser().resolve()
    project_folder.mkdir(parents=True, exist_ok=True)
    settings_path = prepare_tools_defaults(project_folder)
    launcher_path = create_project_launcher(project_folder)

    launch_command = None
    if app_name:
        launch_command = new_app(project_folder, app_name)

    try:
        sync_result = sync_shipped_skills(project_folder)
    except Exception as err:
        sync_result = None
        print(f"ScopeFoundry Skills synchronization failed: {err}")
        skill_sync_error = str(err)
    else:
        skill_sync_error = None

    return {
        "project_folder": project_folder,
        "settings_path": settings_path,
        "launcher_path": launcher_path,
        "launch_command": launch_command,
        "skill_sync_result": sync_result,
        "skill_sync_error": skill_sync_error,
    }
