import configparser
import os
import sys
from pathlib import Path

from ScopeFoundry.base_app.skill_sync import sync_shipped_skills

from .new_app import new_app


DEFAULT_TOOLS_SETTINGS = {
    "new hardware/authors": "",
    "publish HW on GitHub/gh_username": "",
    "publish HW on GitHub/ScopeFoundryHW_dir": "",
    "publish HW on GitHub/private_or_public": "--public",
}


def prepare_tools_defaults(project_folder: Path) -> Path:
    project_folder = Path(project_folder).expanduser().resolve()
    project_folder.mkdir(parents=True, exist_ok=True)
    path = project_folder / "tools_defaults.ini"

    config = configparser.ConfigParser(interpolation=None)
    config.optionxform = str
    if path.is_file():
        config.read(path)

    for flat_path, value in DEFAULT_TOOLS_SETTINGS.items():
        section, name = flat_path.rsplit("/", 1)
        if not config.has_section(section):
            config.add_section(section)
        if name == "ScopeFoundryHW_dir":
            value = str(project_folder / "ScopeFoundryHW")
        if not config.has_option(section, name):
            config.set(section, name, str(value))

    with path.open("w", encoding="utf-8") as file:
        config.write(file)
    return path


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

    implementation_path = None
    launch_command = None
    if app_name:
        launch_command = new_app(project_folder, app_name)
        implementation_path = (project_folder / app_name).resolve()
        try:
            sync_result = sync_shipped_skills(implementation_path)
        except Exception as err:
            sync_result = None
            print(f"ScopeFoundry Skills synchronization failed: {err}")
    else:
        try:
            sync_result = sync_shipped_skills(project_folder)
        except Exception as err:
            sync_result = None
            print(f"ScopeFoundry Skills synchronization failed: {err}")

    return {
        "project_folder": project_folder,
        "implementation_path": implementation_path,
        "settings_path": settings_path,
        "launcher_path": launcher_path,
        "launch_command": launch_command,
        "skill_sync_result": sync_result,
    }
