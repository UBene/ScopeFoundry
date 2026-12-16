import json
import os
import re
from pathlib import Path
from string import Template
from typing import Iterable, Tuple


def normalized_project_folder(project_folder: Path, implementation_path: Path) -> str:
    relative = os.path.relpath(
        Path(project_folder).expanduser().resolve(),
        Path(implementation_path).expanduser().resolve(),
    )
    return Path(relative).as_posix()


def application_name_to_class_name(app_name: str) -> str:
    class_name = re.sub(r"[_\W]+", " ", app_name).title().replace(" ", "")
    if not class_name:
        raise ValueError("Application name must contain at least one letter or digit")
    if class_name[0].isdigit():
        class_name = "App" + class_name
    return class_name


def validate_app_name(app_name: str) -> str:
    name = app_name.strip()
    if not name or Path(name).name != name or name in (".", ".."):
        raise ValueError("Application name must be a single directory name")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        raise ValueError(
            "Application name may contain only letters, digits, underscores, and hyphens"
        )
    return name


def discover_applications(project_folder: Path) -> Tuple[Path, ...]:
    project_folder = Path(project_folder).expanduser().resolve()
    if not project_folder.is_dir():
        return ()
    applications = []
    for candidate in sorted(project_folder.iterdir(), key=lambda path: path.name):
        if candidate.is_dir() and any(candidate.glob("*.scopefoundry")):
            applications.append(candidate.resolve())
    if any(project_folder.glob("*.scopefoundry")):
        applications.insert(0, project_folder.resolve())
    return tuple(applications)


def new_app(
    project_folder=None,
    app_name=None,
) -> str:

    print(f"Creating new application in project folder: {project_folder}")
    print(f"Application name: {app_name}")

    project_folder = Path(project_folder or Path.cwd()).expanduser().resolve()
    app_name = validate_app_name(app_name or "fancy_app")
    implementation_path = project_folder / app_name

    if implementation_path.exists():
        raise FileExistsError(
            f"Application '{app_name}' already exists at {implementation_path}"
        )

    implementation_path.mkdir(parents=True)
    from .project import prepare_project_marker

    prepare_project_marker(project_folder)
    (project_folder / "ScopeFoundryHW").mkdir(exist_ok=True)
    for directory in (
        "data",
        "docs",
        "measurements",
        "py_analysis_scripts",
    ):
        (implementation_path / directory).mkdir()

    class_name = application_name_to_class_name(app_name)
    display_name = app_name.replace("_", " ").replace("-", " ").strip()
    display_name = display_name.title() if display_name else app_name
    substitutions = {
        "APP_CLASS_NAME": class_name,
        "APP_NAME": display_name,
        "PROJECT_FOLDER": normalized_project_folder(
            project_folder,
            implementation_path,
        ),
    }

    templates = Path(__file__).resolve().parent.parent / "templates"
    app_template = Template((templates / "_bare_app.py").read_text(encoding="utf-8"))
    config_template = Template(
        (templates / "_bare_app.scopefoundry").read_text(encoding="utf-8")
    )
    (implementation_path / "app.py").write_text(
        app_template.substitute(**substitutions),
        encoding="utf-8",
    )
    (implementation_path / "app.scopefoundry").write_text(
        config_template.substitute(**substitutions),
        encoding="utf-8",
    )

    launch_command = f"uv run python {app_name}/app.py"
    print(f"Created application '{app_name}' at {implementation_path}")
    print(f"Test it with:\n\n {launch_command}\n")
    return launch_command


if __name__ == "__main__":
    new_app()
