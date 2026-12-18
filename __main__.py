import argparse
import sys
import subprocess
from pathlib import Path


def invalid_input():
    print("----------------------------------------------------------")
    print("Invalid command. Please use one of the following commands:")
    print("----------------------------------------------------------")
    print_cmds()


def print_cmds():
    print(
        "python -m ScopeFoundry init "
        "[--project-folder PATH] [--app-name NAME]"
    )
    print(
        "python -m ScopeFoundry new_app "
        "[--project-folder PATH] [--app-name NAME]"
    )
    print("python -m ScopeFoundry update-skills")
    print("python -m ScopeFoundry ipynb")
    print("python -m ScopeFoundry ipynb-XX (where XX is 'all', 'last' or 'remaining')")
    print("python -m ScopeFoundry tools")
    print("python -m ScopeFoundry new_hardware")
    print("python -m ScopeFoundry new_measurement")
    print("python -m ScopeFoundry publish_hardware")
    print(
        "python -m ScopeFoundry create-project "
        "[--project-folder PATH] [--app-name NAME] [--python VERSION]"
    )
    print(
        "python -m ScopeFoundry update-project "
        "[--project-folder PATH] [--python VERSION]"
    )
    print(
        "python -m ScopeFoundry update-scopefoundry "
        "[--project-folder PATH]"
    )


def build_init_parser():
    parser = argparse.ArgumentParser(prog="python -m ScopeFoundry init")
    parser.add_argument("--project-folder", type=Path, default=None)
    parser.add_argument("--app-name", default=None)
    parser.add_argument("app_name_positional", nargs="?", default=None)
    return parser


def build_new_app_parser():
    parser = argparse.ArgumentParser(prog="python -m ScopeFoundry new_app")
    parser.add_argument("--project-folder", type=Path, default=None)
    parser.add_argument("--app-name", default=None)
    parser.add_argument("app_name_positional", nargs="?", default=None)
    return parser


def build_tools_parser():
    parser = argparse.ArgumentParser(prog="python -m ScopeFoundry tools")
    parser.add_argument("--project-folder", "--project_folder", type=Path, default=None)
    parser.add_argument("--page", default=None)
    return parser


def build_project_parser(prog):
    parser = argparse.ArgumentParser(prog=prog)
    parser.add_argument("--project-folder", "--project_folder", type=Path, default=Path.cwd())
    parser.add_argument("--python", default=None)
    return parser


def build_create_project_parser():
    parser = build_project_parser("python -m ScopeFoundry create-project")
    parser.add_argument("--app-name", "--app_name", default=None)
    parser.add_argument("app_name_positional", nargs="?", default=None)
    return parser


def prompt_conda_conflicts(project_folder):
    from ScopeFoundry.tools.features.conda_porting import (
        export_conda_dependencies,
        get_manifest_dependencies,
        plan_conda_import,
    )

    try:
        exported = export_conda_dependencies()
    except RuntimeError as error:
        print(f"Conda import warning: {error}", file=sys.stderr)
        return {}

    imported, skipped, conflicts = plan_conda_import(project_folder, exported)
    decisions = {}
    for conflict in conflicts:
        name = conflict.split(":", 1)[0].strip()
        answer = input(
            f"{conflict}. Replace existing direct requirement? [y/N]: "
        ).strip().lower()
        if answer in {"y", "yes"}:
            decisions[name] = "replace"
    for item in skipped:
        print(f"Conda import skipped: {item}")
    for item in imported:
        print(f"Conda import approved: {item}")
    return decisions


def main(argv=None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    cmd = arguments[0].lower() if arguments else None
    tail = arguments[1:]
    if cmd is None:
        invalid_input()
        return 2

    if cmd in ("init",):
        parser = build_init_parser()
        options = parser.parse_args(tail)
        app_name = (
            str(options.app_name)
            if options.app_name is not None
            else options.app_name_positional
        )
        project_folder = (
            options.project_folder if options.project_folder is not None else Path.cwd()
        )
        from ScopeFoundry.tools.features.project import init_project_folder

        result = init_project_folder(project_folder, app_name)
        if app_name:
            print("")
            print("To run your app, use the following command:")
            print(result["launch_command"])
            print("")
        else:
            from ScopeFoundry.tools.app import start_app

            start_app(project_folder=result["project_folder"])
        return 0

    elif cmd in ("create-project", "create_project"):
        parser = build_create_project_parser()
        options = parser.parse_args(tail)
        app_name = (
            options.app_name
            if options.app_name is not None
            else options.app_name_positional
        )

        from ScopeFoundry.tools.features.project_management import (
            create_project,
        )

        try:
            result = create_project(
                project_folder=options.project_folder,
                app_name=app_name,
                python=options.python or "3.14",
            )
        except (OSError, RuntimeError, subprocess.SubprocessError) as err:
            print(f"Project creation failed: {err}", file=sys.stderr)
            return 1

        if app_name is None:
            app_name = input("Application name: ").strip()
        if not app_name:
            print("Application name is required", file=sys.stderr)
            return 2
        if app_name and not options.app_name and not options.app_name_positional:
            from ScopeFoundry.tools.features.new_app import new_app

            new_app(result.project_folder, app_name)

        for warning in result.warnings:
            print(f"WARNING: {warning}")
        for item in result.imported:
            print(f"Conda dependency imported: {item}")
        for item in result.skipped:
            print(f"Conda dependency skipped: {item}")
        for item in result.conflicts:
            print(f"Conda dependency conflict: {item}")
        print(f"Created Project Folder: {result.project_folder}")
        print(f"Created Application: {app_name}")
        return 0

    elif cmd in ("update-scopefoundry", "update_scopefoundry"):
        parser = argparse.ArgumentParser(
            prog="python -m ScopeFoundry update-scopefoundry"
        )
        parser.add_argument(
            "--project-folder",
            "--project_folder",
            type=Path,
            default=Path.cwd(),
        )
        options = parser.parse_args(tail)
        from ScopeFoundry.tools.features.project_management import upgrade_scopefoundry

        try:
            result = upgrade_scopefoundry(options.project_folder)
        except (OSError, RuntimeError, subprocess.SubprocessError, ValueError) as err:
            print(
                f"ScopeFoundry update failed: {err}",
                file=sys.stderr,
            )
            return 1
        print(f"Updated ScopeFoundry in: {result['project_folder']}")
        return 0

    elif cmd in ("port-conda", "port_conda", "port-conda-to-uv"):
        parser = argparse.ArgumentParser(
            prog="python -m ScopeFoundry port-conda",
        )
        parser.add_argument(
            "--project-folder",
            "--project_folder",
            type=Path,
            default=Path.cwd(),
        )
        parser.add_argument(
            "--replace-conflicts",
            default="",
        )
        options = parser.parse_args(tail)
        from ScopeFoundry.tools.features.conda_porting import port_project

        conflict_decisions = {
            name.strip().lower(): "replace"
            for name in options.replace_conflicts.split(",")
            if name.strip()
        }
        try:
            result = port_project(
                options.project_folder.expanduser().resolve(),
                conflict_decisions=conflict_decisions,
            )
        except (OSError, RuntimeError, subprocess.SubprocessError, ValueError) as err:
            print(f"Conda porting failed: {err}", file=sys.stderr)
            return 1
        for warning in result.warnings:
            print(f"WARNING: {warning}")
        for item in result.imported:
            print(f"Conda dependency imported: {item}")
        for item in result.skipped:
            print(f"Conda dependency skipped: {item}")
        for item in result.conflicts:
            print(f"Conda dependency conflict: {item}")
        print(f"Ported Conda dependencies in: {result.project_folder}")
        return 0

    elif cmd in ("update-project", "update_project"):
        parser = build_project_parser("python -m ScopeFoundry update-project")
        parser.add_argument("--conda-import", choices=("import", "skip"), default="skip")
        options = parser.parse_args(tail)

        from ScopeFoundry.tools.features.conda_porting import detect_conda_environment
        from ScopeFoundry.tools.features.project_management import update_project

        conda_import = options.conda_import
        project_folder = options.project_folder.expanduser().resolve()
        manifest = project_folder / "pyproject.toml"
        conflict_decisions = {}
        if (
            conda_import == "skip"
            and detect_conda_environment() is not None
        ):
            answer = input(
                "Import dependencies from the active Conda environment? "
                "[y/N/manual]: "
            ).strip().lower()
            if answer in {"y", "yes"}:
                conda_import = "import"
            elif answer in {"manual", "m"}:
                print(
                    "Manual migration: export the Conda environment with "
                    "`conda env export --from-history --no-builds` and rerun "
                    "update-project.",
                    file=sys.stderr,
                )
                return 1
        if conda_import == "import" and detect_conda_environment() is not None:
            conflict_decisions = prompt_conda_conflicts(project_folder)

        try:
            if conda_import == "import":
                from ScopeFoundry.tools.features.conda_porting import (
                    export_conda_dependencies,
                    port_project,
                )
                result = port_project(
                    project_folder,
                    exported_requirements=export_conda_dependencies(),
                    conflict_decisions=conflict_decisions,
                )
            else:
                result = update_project(
                    project_folder=project_folder,
                    python=options.python,
                )
        except (OSError, RuntimeError, subprocess.SubprocessError, ValueError) as err:
            print(f"Project update failed: {err}", file=sys.stderr)
            return 1

        for warning in result.warnings:
            print(f"WARNING: {warning}")
        for item in result.imported:
            print(f"Conda dependency imported: {item}")
        for item in result.skipped:
            print(f"Conda dependency skipped: {item}")
        for item in result.conflicts:
            print(f"Conda dependency conflict: {item}")
        print(f"Updated Project Folder: {result.project_folder}")
        return 0

    elif cmd in ("new_app",):
        from ScopeFoundry.tools.features.new_app import new_app

        parser = build_new_app_parser()
        options = parser.parse_args(tail)
        project_folder = (
            options.project_folder if options.project_folder is not None else Path.cwd()
        )
        app_name = (
            options.app_name
            if options.app_name is not None
            else options.app_name_positional
        )
        launch_command = new_app(project_folder, app_name)
        print("")
        print("To run your app, use the following command:")
        print(f"cd {project_folder}")
        print(launch_command)
        print("")
        return 0

    elif cmd == "ipynb" or cmd.startswith("ipynb-"):
        from ScopeFoundry.h5_analyze_with_ipynb import analyze_with_ipynb

        if cmd.startswith("ipynb-"):
            analyze_with_ipynb(option=cmd[6:])
        else:
            analyze_with_ipynb()

    elif cmd in ("tools",):
        from ScopeFoundry.tools.app import start_app

        parser = build_tools_parser()
        options = parser.parse_args(tail)
        project_folder = (
            options.project_folder if options.project_folder is not None else Path.cwd()
        )
        if options.page:
            start_app(page=options.page, project_folder=project_folder)
        else:
            start_app(project_folder=project_folder)
        return 0
    elif cmd in ("update_skills", "update-skills"):
        from ScopeFoundry.base_app.skill_sync import sync_shipped_skills

        result = sync_shipped_skills(Path.cwd())
        print(
            "ScopeFoundry Skills: "
            f"installed={','.join(result.installed) or 'none'}, "
            f"updated={','.join(result.updated) or 'none'}, "
            f"removed={','.join(result.removed) or 'none'}"
        )
    elif cmd in ("new_hw", "new_hardware"):
        from ScopeFoundry.tools.app import start_app

        start_app("new hardware")
    elif cmd in ("new_mm", "new_measurement"):
        from ScopeFoundry.tools.features.new_measurement import main

        main()

    elif cmd in ("publish_hw", "publish_hardware"):
        from ScopeFoundry.tools.app import start_app

        start_app("publish HW on GitHub")

    else:
        invalid_input()
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
