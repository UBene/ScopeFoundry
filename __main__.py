import argparse
import sys
from pathlib import Path


def invalid_input():
    print("----------------------------------------------------------")
    print("Invalid command. Please use one of the following commands:")
    print("----------------------------------------------------------")
    print_cmds()


def print_cmds():
    print("python -m ScopeFoundry init")
    print("python -m ScopeFoundry update-skills")
    print("python -m ScopeFoundry ipynb")
    print("python -m ScopeFoundry ipynb-XX (where XX is 'all', 'last' or 'remaining')")
    print("python -m ScopeFoundry tools")
    print("python -m ScopeFoundry new_hardware")
    print("python -m ScopeFoundry new_measurement")
    print("python -m ScopeFoundry publish_hardware")


def build_init_parser():
    parser = argparse.ArgumentParser(prog="python -m ScopeFoundry init")
    parser.add_argument("--project-folder", type=Path, default=None)
    parser.add_argument("--app-name", type=Path, default=None)
    parser.add_argument("app_name_positional", nargs="?", default=None)
    return parser


def main(argv=None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    cmd = arguments[0].lower() if arguments else None
    tail = arguments[1:]
    if cmd is None:
        invalid_input()
        return 2

    if cmd in ("init", "new_app"):
        parser = build_init_parser()
        options = parser.parse_args(tail)
        app_name = (
            str(options.app_name)
            if options.app_name is not None
            else options.app_name_positional
        )
        from pathlib import Path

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

    elif cmd == "ipynb" or cmd.startswith("ipynb-"):
        from ScopeFoundry.h5_analyze_with_ipynb import analyze_with_ipynb

        if cmd.startswith("ipynb-"):
            analyze_with_ipynb(option=cmd[6:])
        else:
            analyze_with_ipynb()

    elif cmd in ("tools",):
        from pathlib import Path
        from ScopeFoundry.tools.app import start_app

        start_app(project_folder=Path.cwd())
    elif cmd in ("update_skills", "update-skills"):
        from pathlib import Path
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
