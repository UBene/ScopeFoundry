import json
import os
import sys
import subprocess
import tempfile
import unittest
import shutil
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import Mock, patch

from qtpy import QtCore, QtWidgets

from ScopeFoundry import __main__ as scopefoundry_main, ini_io
from ScopeFoundry.base_app.configuration_handler import ConfigurationHandler
from ScopeFoundry.tools.app import ToolsApp
from ScopeFoundry.tools.features.new_app import (
    discover_applications,
    new_app,
    run_app_detached,
)
from ScopeFoundry.tools.features.project import (
    init_project_folder,
    prepare_project_marker,
)
from ScopeFoundry.logged_quantity import LQCollection
from ScopeFoundry.tools.pages.new_app import NewApp
from ScopeFoundry.tools.pages.new_hardware import NewHardware
from ScopeFoundry.tools.pages.new_measurement import NewMeasurement
from ScopeFoundry.tools.pages.publish_hw import PublishHW
from ScopeFoundry.tools.pages.recommendations import RecommendationsPage
from ScopeFoundry.tools.pages.publish_on_gh import PublishOnGH
from ScopeFoundry.tools.pages.ipynb import IPynbPage
from ScopeFoundry.tools.pages.create_project import CreateProject
from ScopeFoundry.tools.pages.update_project import UpdateProject
from ScopeFoundry.tools.features.project_management import (
    OFFICIAL_LATEST_SOURCE,
    create_project,
    ensure_uv_venv,
    scopefoundry_dependency_spec,
    update_project,
)


class Tools0009Tests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.project_folder = Path(self.temporary_directory.name) / "project"

    def test_new_app_creates_bare_template_and_association(self):
        launch_command = new_app(self.project_folder, "demo-app")

        implementation = self.project_folder / "demo-app"
        module = implementation / "app.py"
        config = implementation / "app.scopefoundry"
        self.assertEqual(
            launch_command,
            f'cd "{self.project_folder.resolve()}" '
            "&& uv run python -m demo_app.app",
        )
        self.assertTrue(module.is_file())
        self.assertIn("class DemoApp", module.read_text(encoding="utf-8"))
        self.assertIn("pass", module.read_text(encoding="utf-8"))
        saved_config = json.loads(config.read_text(encoding="utf-8"))
        self.assertEqual(saved_config["project_folder"], "..")

    def test_new_app_places_scopefoundryhw_at_project_root(self):
        new_app(self.project_folder, "demo-app")

        self.assertTrue((self.project_folder / "ScopeFoundryHW").is_dir())
        self.assertFalse(
            (self.project_folder / "demo-app" / "ScopeFoundryHW").exists()
        )

    def test_new_app_creates_platform_launcher(self):
        new_app(self.project_folder, "demo-app")

        if os.name == "nt" or sys.platform.startswith("win"):
            launcher = self.project_folder / ".scopefoundry" / "demo_app.bat"
        elif sys.platform == "darwin":
            launcher = self.project_folder / "demo-app" / "app.command"
        else:
            launcher = self.project_folder / "demo-app" / "app.sh"

        self.assertTrue(launcher.is_file())
        self.assertIn("demo_app.app", launcher.read_text(encoding="utf-8"))

    @patch("ScopeFoundry.recommendations._create_windows_desktop_shortcut")
    @patch("ScopeFoundry.tools.features.new_app.sys.platform", "win32")
    def test_windows_launcher_uses_normalized_unique_name(
        self,
        create_shortcut,
    ):
        launcher = new_app(self.project_folder, "demo-app")

        bat = self.project_folder / ".scopefoundry" / "demo_app.bat"
        self.assertTrue(bat.is_file())
        self.assertIn("uv run python -m demo_app.app", bat.read_text(encoding="utf-8"))
        self.assertIn("demo_app.app", launcher)
        create_shortcut.assert_called_once()

    @patch("ScopeFoundry.tools.features.new_app.time.sleep")
    @patch("ScopeFoundry.tools.features.new_app.subprocess.Popen")
    def test_run_app_detached_starts_and_remains_running(self, popen, sleep):
        popen.return_value.pid = 4242
        popen.return_value.poll.return_value = None

        process = run_app_detached(self.project_folder, "demo-app")

        self.assertEqual(process.pid, 4242)
        popen.assert_called_once()
        args, kwargs = popen.call_args
        expected_command = (
            f'cd "{self.project_folder.resolve()}" && '
            "uv run python -m demo_app.app"
        )
        self.assertEqual(args[0], expected_command)
        self.assertTrue(kwargs["shell"])
        self.assertEqual(kwargs["cwd"], str(self.project_folder.resolve()))
        self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
        self.assertEqual(kwargs["stdout"], subprocess.DEVNULL)
        self.assertEqual(kwargs["stderr"], subprocess.DEVNULL)
        self.assertTrue(kwargs["start_new_session"])

    @patch("ScopeFoundry.logged_quantity.logged_quantity.subprocess.Popen")
    def test_logged_quantity_detached_command_preserves_all_arguments(self, popen):
        settings = LQCollection()
        settings.New(
            "run",
            str,
            initial="cd \"/tmp/project\" && uv run python -m demo_app.app",
            is_cmd=True,
            cwd=str(self.project_folder),
        )
        lq = settings.get_lq("run")

        lq.run_subprocess_detached()

        popen.assert_called_once_with(
            ["uv", "run", "python", "-m", "demo_app.app"],
            shell=False,
            cwd=str(Path("/tmp/project").resolve()),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )

    def test_new_app_does_not_overwrite_existing_application(self):
        new_app(self.project_folder, "demo")
        with self.assertRaises(FileExistsError):
            new_app(self.project_folder, "demo")

    def test_init_is_idempotent_and_updates_managed_defaults(self):
        first = init_project_folder(self.project_folder)
        first_launcher = first["launcher_path"]
        first_launcher_content = first_launcher.read_text(encoding="utf-8")

        second = init_project_folder(self.project_folder)

        self.assertEqual(second["launcher_path"], first_launcher)
        self.assertEqual(
            second["launcher_path"].read_text(encoding="utf-8"),
            first_launcher_content,
        )
        settings_path = self.project_folder / ".scopefoundry" / "tools.ini"
        self.assertTrue(settings_path.is_file())
        settings_text = settings_path.read_text(encoding="utf-8")
        self.assertIn("ScopeFoundryHW_dir", settings_text)

    def test_new_app_creates_project_marker(self):
        new_app(self.project_folder, "marker-app")

        marker = self.project_folder / ".scopefoundry" / "tools.ini"
        self.assertTrue(marker.is_file())

    def test_init_with_app_name_creates_app_and_launch_command(self):
        result = init_project_folder(self.project_folder, "my_app")
        self.assertEqual(
            result["launch_command"],
            f'cd "{self.project_folder.resolve()}" '
            "&& uv run python -m my_app.app",
        )

    def test_discovers_existing_application_directories(self):
        implementation = self.project_folder / "demo"
        implementation.mkdir(parents=True)
        (implementation / "demo.scopefoundry").write_text("{}", encoding="utf-8")

        discovered = discover_applications(self.project_folder)

        self.assertIn(implementation.resolve(), discovered)

    def test_cli_named_init_creates_named_app(self):
        exit_code = scopefoundry_main.main(
            [
                "init",
                "--project-folder",
                str(self.project_folder),
                "--app-name",
                "cli_app",
            ]
        )
        self.assertEqual(exit_code, 0)
        self.assertTrue((self.project_folder / "cli_app" / "app.py").is_file())

    def test_cli_named_new_app_creates_named_app(self):
        exit_code = scopefoundry_main.main(
            [
                "new_app",
                "--project-folder",
                str(self.project_folder),
                "--app-name",
                "cli_app",
            ]
        )
        self.assertEqual(exit_code, 0)
        self.assertTrue((self.project_folder / "cli_app" / "app.py").is_file())

    def test_create_project_cli_defaults_to_home_scopefoundry_and_my_app(self):
        parser = scopefoundry_main.build_create_project_parser()
        options = parser.parse_args([])

        self.assertEqual(
            options.project_folder,
            Path.home() / "my_scopefoundry",
        )
        self.assertEqual(options.app_name, None)
        self.assertEqual(options.app_name_positional, None)

    @patch(
        "ScopeFoundry.tools.features.project_management.create_project",
    )
    def test_create_project_cli_makes_project_when_folder_and_app_are_provided(
        self,
        create_project,
    ):
        create_project.return_value = SimpleNamespace(
            project_folder=self.project_folder,
            warnings=[],
        )
        exit_code = scopefoundry_main.main(
            [
                "create-project",
                "--project-folder",
                str(self.project_folder),
                "--app-name",
                "cli_app",
                "--python",
                "3.13",
            ]
        )

        self.assertEqual(exit_code, 0)
        create_project.assert_called_once_with(
            project_folder=self.project_folder,
            app_name="cli_app",
            python="3.13",
            source="official-latest",
        )

    @patch("ScopeFoundry.tools.app.start_app")
    def test_create_project_cli_opens_create_page_when_app_is_missing(
        self,
        start_app,
    ):
        exit_code = scopefoundry_main.main(
            [
                "create-project",
                "--project-folder",
                str(self.project_folder),
            ]
        )

        self.assertEqual(exit_code, 0)
        start_app.assert_called_once_with(
            page="create project",
            project_folder=self.project_folder,
            application_name=None,
            python="3.14",
            source="official-latest",
        )

    def test_source_defaults_to_official_latest(self):
        parser = scopefoundry_main.build_create_project_parser()
        options = parser.parse_args([])

        self.assertEqual(options.source, OFFICIAL_LATEST_SOURCE)
        self.assertEqual(
            scopefoundry_dependency_spec(OFFICIAL_LATEST_SOURCE),
            "ScopeFoundry",
        )

    @patch(
        "ScopeFoundry.tools.features.project_management._run",
    )
    def test_existing_venv_is_cleared_when_python_executable_is_missing(
        self,
        run,
    ):
        venv = self.project_folder / ".venv"
        venv.mkdir(parents=True)
        (venv / "pyvenv.cfg").write_text(
            "version_info = 3.14.0\n",
            encoding="utf-8",
        )

        recreated = ensure_uv_venv(self.project_folder, "3.14")

        self.assertTrue(recreated)
        run.assert_called_once_with(
            [
                "uv",
                "venv",
                "--clear",
                "--python",
                "3.14",
            ],
            self.project_folder.expanduser().resolve(),
        )

    @patch(
        "ScopeFoundry.tools.features.project_management._run",
    )
    def test_existing_venv_is_cleared_when_python_version_mismatches(
        self,
        run,
    ):
        venv = self.project_folder / ".venv"
        python_dir = venv / ("Scripts" if os.name == "nt" else "bin")
        python_dir.mkdir(parents=True)
        python_name = "python.exe" if os.name == "nt" else "python"
        (python_dir / python_name).write_text("", encoding="utf-8")
        (venv / "pyvenv.cfg").write_text(
            "version_info = 3.13.0\n",
            encoding="utf-8",
        )

        recreated = ensure_uv_venv(self.project_folder, "3.14")

        self.assertTrue(recreated)
        run.assert_called_once_with(
            [
                "uv",
                "venv",
                "--clear",
                "--python",
                "3.14",
            ],
            self.project_folder.expanduser().resolve(),
        )

    def test_real_uv_create_and_repeat_update_smoke(self):
        if shutil.which("uv") is None:
            self.skipTest("uv is not installed")
        try:
            python_check = subprocess.run(
                ["uv", "python", "find", "3.14"],
                capture_output=True,
                text=True,
                check=False,
            )
        except OSError:
            self.skipTest("uv cannot resolve Python 3.14")
        if python_check.returncode != 0:
            self.skipTest("Python 3.14 is unavailable")

        repository = Path(__file__).resolve().parents[2]
        create_project(
            self.project_folder,
            "smoke_app",
            python="3.14",
            source=str(repository),
        )
        self.assertTrue((self.project_folder / ".venv").is_dir())
        self.assertTrue((self.project_folder / "smoke_app" / "app.py").is_file())

        first_launcher = self.project_folder / ".scopefoundry" / "app.bat"
        if os.name == "nt" or sys.platform.startswith("win"):
            first_launcher = (
                self.project_folder / ".scopefoundry" / "smoke_app.bat"
            )
        elif sys.platform == "darwin":
            first_launcher = self.project_folder / "smoke_app" / "app.command"
        else:
            first_launcher = self.project_folder / "smoke_app" / "app.sh"
        self.assertTrue(first_launcher.is_file())

        update_project(
            self.project_folder,
            python="3.14",
            source=str(repository),
        )
        update_project(
            self.project_folder,
            python="3.14",
            source=str(repository),
        )

        self.assertTrue(first_launcher.is_file())
        applications = list(self.project_folder.glob("smoke_app"))
        self.assertEqual(applications, [self.project_folder / "smoke_app"])

    def test_git_source_builds_uv_dependency_spec(self):
        spec = scopefoundry_dependency_spec(
            "https://github.com/UBene/ScopeFoundry.git"
        )

        self.assertEqual(
            spec,
            "ScopeFoundry @ git+https://github.com/UBene/ScopeFoundry.git",
        )

    def test_release_tags_pin_pypi_versions(self):
        self.assertEqual(
            scopefoundry_dependency_spec("v2.5.0"),
            "ScopeFoundry==2.5.0",
        )
        self.assertEqual(
            scopefoundry_dependency_spec("2.5.0.dev2"),
            "ScopeFoundry==2.5.0.dev2",
        )

    def test_git_tag_reference_is_preserved(self):
        spec = scopefoundry_dependency_spec(
            "git+https://github.com/UBene/ScopeFoundry.git@v2.5.0"
        )

        self.assertEqual(
            spec,
            "ScopeFoundry @ git+https://github.com/UBene/ScopeFoundry.git@v2.5.0",
        )

    def test_github_release_wheel_is_used_as_packaged_artifact(self):
        wheel_url = (
            "https://github.com/UBene/ScopeFoundry/releases/download/"
            "v2.5.0.dev2/scopefoundry-2.5.0.dev2-py3-none-any.whl"
        )

        self.assertEqual(
            scopefoundry_dependency_spec(wheel_url),
            f"ScopeFoundry @ {wheel_url}",
        )

    def test_github_wheel_requires_release_asset_path(self):
        with self.assertRaisesRegex(ValueError, "/releases/download/"):
            scopefoundry_dependency_spec(
                "https://github.com/UBene/ScopeFoundry/raw/main/"
                "scopefoundry-2.5.0-py3-none-any.whl"
            )

    def test_create_project_page_defaults_to_home_scopefoundry_and_my_app(self):
        app = type(
            "ToolsAppContext",
            (),
            {
                "settings": LQCollection(),
            },
        )()
        app.settings.new_file(
            "project folder",
            initial=str(self.project_folder),
            is_dir=True,
        )

        page = CreateProject(app)
        page.setup()

        self.assertEqual(
            page.settings["project folder"],
            str(Path.home() / "my_scopefoundry"),
        )
        self.assertEqual(page.settings["source"], OFFICIAL_LATEST_SOURCE)
        self.assertEqual(page.settings["application name"], "my_app")

    @patch("ScopeFoundry.base_app.base_microscope_app.subprocess.Popen")
    def test_base_app_can_start_project_tools(self, popen):
        from ScopeFoundry.base_app.base_microscope_app import BaseMicroscopeApp

        marker = self.project_folder / ".scopefoundry"
        marker.mkdir(parents=True)
        (marker / "tools.ini").write_text("[tools]\n", encoding="utf-8")

        app = type(
            "DummyMicroscopeApp",
            (),
            {
                "implementation_path": self.project_folder / "demo",
                "configuration_handler": type(
                    "ConfigurationHandler",
                    (),
                    {"get_project_folder": lambda self: marker.parent},
                )(),
            },
        )()
        app.implementation_path.mkdir(parents=True)

        BaseMicroscopeApp.start_tools(app, "Project Management")

        popen.assert_called_once_with(
            [
                sys.executable,
                "-m",
                "ScopeFoundry",
                "tools",
                "--project-folder",
                str(self.project_folder.resolve()),
                "--page",
                "Project Management",
            ],
            cwd=str(self.project_folder.resolve()),
            close_fds=True,
            start_new_session=True,
        )

    @patch("ScopeFoundry.base_app.base_microscope_app.subprocess.Popen")
    def test_base_app_tools_actions_use_supported_page_names(self, popen):
        from ScopeFoundry.base_app.base_microscope_app import BaseMicroscopeApp
        app = type(
            "DummyMicroscopeApp",
            (),
            {
                "implementation_path": self.project_folder,
                "configuration_handler": type(
                    "ConfigurationHandler",
                    (),
                    {"get_project_folder": lambda self: self.project_folder},
                )(),
            },
        )()
        app.configuration_handler.project_folder = self.project_folder

        for page_name in (
            "new app",
            "new hardware",
            "new measurement",
            "publish HW on GitHub",
        ):
            BaseMicroscopeApp.start_tools(app, page_name)

        self.assertEqual(
            [call.kwargs["cwd"] for call in popen.call_args_list],
            [str(self.project_folder.resolve())] * 4,
        )
        self.assertEqual(
            [
                call.args[0][-1]
                for call in popen.call_args_list
            ],
            [
                "new app",
                "new hardware",
                "new measurement",
                "publish HW on GitHub",
            ],
        )

    def test_create_project_status_is_not_runnable(self):
        app = type(
            "ToolsAppContext",
            (),
            {
                "settings": LQCollection(),
            },
        )()
        app.settings.new_file(
            "project folder",
            initial=str(self.project_folder),
            is_dir=True,
        )

        page = CreateProject(app)
        page.setup()

        status = page.settings.get_lq("status")
        self.assertFalse(status.is_cmd)
        self.assertFalse(status.is_clipboardable)

    def test_update_project_status_is_not_runnable(self):
        app = type(
            "ToolsAppContext",
            (),
            {
                "settings": LQCollection(),
            },
        )()
        app.settings.new_file(
            "project folder",
            initial=str(self.project_folder),
            is_dir=True,
        )

        page = UpdateProject(app)
        page.setup()

        status = page.settings.get_lq("status")
        self.assertFalse(status.is_cmd)
        self.assertFalse(status.is_clipboardable)

    def test_cli_new_app_defaults_to_cwd_and_fancy_app(self):
        with patch("pathlib.Path.cwd", return_value=self.project_folder):
            exit_code = scopefoundry_main.main(["new_app"])
        self.assertEqual(exit_code, 0)
        self.assertTrue(
            (self.project_folder / "fancy_app" / "app.py").is_file()
        )

    def test_new_app_page_syncs_widget_values_before_creation(self):
        application = QtWidgets.QApplication.instance()
        if application is None:
            application = QtWidgets.QApplication([])

        app = type(
            "ToolsAppContext",
            (),
            {
                "implementation_path": self.project_folder,
            },
        )()
        app_settings = LQCollection()
        app_settings.new_file(
            "project folder",
            initial=str(self.project_folder),
            is_dir=True,
        )
        app.settings = app_settings
        page = NewApp(app)
        page.setup()
        page.setup_figure()

        page.app_name_widget.setText("widget_app")
        page.new_app()

        self.assertEqual(page.settings["app name"], "widget_app")
        self.assertTrue(
            (self.project_folder / "widget_app" / "app.py").is_file()
        )

    def test_cli_tools_accepts_named_project_folder(self):
        with patch("ScopeFoundry.tools.app.start_app") as start_app:
            exit_code = scopefoundry_main.main(
                [
                    "tools",
                    "--project_folder",
                    str(self.project_folder),
                ]
            )
        self.assertEqual(exit_code, 0)
        start_app.assert_called_once_with(project_folder=self.project_folder)

    def test_ipynb_is_separate_project_independent_page(self):
        application = QtWidgets.QApplication.instance()
        if application is None:
            application = QtWidgets.QApplication([])

        app = type(
            "ToolsAppContext",
            (),
            {
                "implementation_path": self.project_folder,
            },
        )()
        app_settings = LQCollection()
        app_settings.new_file(
            "project folder",
            initial=str(self.project_folder),
            is_dir=True,
        )
        app.settings = app_settings

        ipynb = IPynbPage(app)
        ipynb.setup()
        self.assertEqual(ipynb.name, "ipynb")
        self.assertIn("ipynb_folder", ipynb.settings)

    def test_open_project_switch_rebuilds_recommendation_context_for_app(self):
        application = QtWidgets.QApplication.instance()
        if application is None:
            application = QtWidgets.QApplication([])

        app = ToolsApp(project_folder=self.project_folder)
        self.project_folder.mkdir(parents=True)
        (self.project_folder / "pyproject.toml").write_text(
            "[project]\nname = \"demo-project\"\n",
            encoding="utf-8",
        )
        marker = self.project_folder / ".scopefoundry" / "tools.ini"
        marker.parent.mkdir(parents=True)
        marker.write_text("", encoding="utf-8")
        app.add_page(RecommendationsPage(app))
        implementation = self.project_folder / "demo_app"
        implementation.mkdir(parents=True)
        entry = implementation / "app.py"
        entry.write_text("pass", encoding="utf-8")

        app.switch_mode(
            "Project Management",
            self.project_folder,
            implementation_path=implementation,
            application_entry_path=entry,
            application_name="demo_app",
        )

        context = app.recommendation_engine.context
        self.assertEqual(context.project_folder, self.project_folder.resolve())
        self.assertEqual(context.implementation_path, implementation.resolve())
        self.assertEqual(context.application_entry_path, entry.resolve())
        self.assertEqual(context.application_name, "demo_app")

    def test_recommendations_is_first_open_project_tab(self):
        application = QtWidgets.QApplication.instance()
        if application is None:
            application = QtWidgets.QApplication([])

        app = ToolsApp(project_folder=self.project_folder)
        app.add_page(RecommendationsPage(app))
        app.add_page(NewApp(app))

        self.project_folder.mkdir(parents=True)
        (self.project_folder / "pyproject.toml").write_text(
            "[project]\nname = \"demo-project\"\n",
            encoding="utf-8",
        )
        marker = self.project_folder / ".scopefoundry" / "tools.ini"
        marker.parent.mkdir(parents=True)
        marker.write_text("", encoding="utf-8")
        app.apply_mode("Project Management")

        self.assertEqual(app.tab_widget.tabText(0), "recommendations")

    def test_open_project_includes_recommendations_tab(self):
        application = QtWidgets.QApplication.instance()
        if application is None:
            application = QtWidgets.QApplication([])

        app = ToolsApp(project_folder=self.project_folder)
        self.project_folder.mkdir(parents=True)
        (self.project_folder / "pyproject.toml").write_text(
            "[project]\nname = \"demo-project\"\n",
            encoding="utf-8",
        )
        marker = self.project_folder / ".scopefoundry" / "tools.ini"
        marker.parent.mkdir(parents=True)
        marker.write_text("", encoding="utf-8")
        app.add_page(RecommendationsPage(app))

        app.apply_mode("Project Management")

        tab_names = [
            app.tab_widget.tabText(index)
            for index in range(app.tab_widget.count())
        ]
        self.assertIn("recommendations", tab_names)

    def test_tools_modes_include_create_open_and_ipynb(self):
        application = QtWidgets.QApplication.instance()
        if application is None:
            application = QtWidgets.QApplication([])

        app = ToolsApp(project_folder=self.project_folder)
        app.add_page(CreateProject(app))
        app.add_page(UpdateProject(app))
        app.add_page(IPynbPage(app))

        app.apply_mode("Create Project")
        self.assertEqual(app.settings["mode"], "Create Project")
        self.assertEqual(app.tab_widget.count(), 1)
        self.assertEqual(app.tab_widget.tabText(0), "create project")
        self.assertEqual(app.mode_list.count(), 3)
        self.assertEqual(app.mode_list.currentRow(), 0)
        self.assertTrue(app.mode_actions["Create Project"].isChecked())
        self.assertEqual(app.statusBar().currentMessage(), "Mode: Create Project")

        app.apply_mode("IPYNB")
        self.assertEqual(app.settings["mode"], "IPYNB")
        self.assertEqual(app.tab_widget.count(), 1)
        self.assertEqual(app.tab_widget.tabText(0), "ipynb")

    def test_create_project_mode_does_not_reconcile_missing_marker(self):
        application = QtWidgets.QApplication.instance()
        if application is None:
            application = QtWidgets.QApplication([])

        app = ToolsApp(project_folder=self.project_folder)
        app.add_page(CreateProject(app))
        app.apply_mode("Create Project")

        with patch.object(app, "_missing_settings_choice") as missing_choice:
            app.read_and_set_settings()

        missing_choice.assert_not_called()
        self.assertFalse(
            (self.project_folder / ".scopefoundry" / "tools.ini").exists()
        )

    def test_open_project_requires_existing_or_reconciled_project(self):
        application = QtWidgets.QApplication.instance()
        if application is None:
            application = QtWidgets.QApplication([])

        app = ToolsApp(project_folder=self.project_folder)
        app.add_page(NewApp(app))
        with patch.object(app, "_missing_settings_choice", return_value="cancel"):
            app.apply_mode("Project Management")

        self.assertFalse(app.project_valid)
        self.assertEqual(app.tab_widget.count(), 0)

    def test_project_folder_is_app_level_setting(self):
        application = QtWidgets.QApplication.instance()
        if application is None:
            application = QtWidgets.QApplication([])

        app = ToolsApp(project_folder=self.project_folder)

        self.assertIn("project folder", app.settings)
        self.assertEqual(
            app.settings["project folder"],
            str(self.project_folder.resolve()),
        )

    def test_tools_save_excludes_selected_transient_settings(self):
        application = QtWidgets.QApplication.instance()
        if application is None:
            application = QtWidgets.QApplication([])

        app = ToolsApp(project_folder=self.project_folder)
        app.settings_path = (
            self.project_folder / ".scopefoundry" / "tools.ini"
        )
        app.settings_path.parent.mkdir(parents=True)
        app.settings_path.write_text("[tools]\n", encoding="utf-8")

        app.add_page(CreateProject(app))
        app.add_page(UpdateProject(app))
        app.add_page(NewApp(app))
        app.add_page(NewHardware(app))
        app.add_page(NewMeasurement(app))
        app.save_settings()

        saved = ini_io.load_settings(str(app.settings_path))
        excluded = (
            "create project/project folder",
            "create project/application name",
            "create project/status",
            "create project/run",
            "update project/status",
            "new app/app name",
            "new app/status",
            "new app/run",
            "new hardware/company",
            "new hardware/series or model",
            "new hardware/pretty name",
            "new hardware/communication type",
            "new hardware/import",
            "new hardware/run",
            "new measurement/name",
            "new measurement/import",
        )
        for path in excluded:
            self.assertNotIn(path, saved)

        with patch.object(app, "_missing_settings_choice", return_value="cancel"):
            app.settings["project folder"] = str(self.project_folder / "next")
        self.assertEqual(
            app.settings["project folder"],
            str(self.project_folder / "next"),
        )
        self.assertNotIn(
            "publish HW on GitHub/ScopeFoundryHW_dir",
            app.settings,
        )

    def test_missing_project_settings_can_be_created(self):
        application = QtWidgets.QApplication.instance()
        if application is None:
            application = QtWidgets.QApplication([])

        app = ToolsApp(project_folder=self.project_folder)
        app.add_page(NewHardware(app))
        app.add_page(PublishHW(app))

        with patch.object(app, "_missing_settings_choice", return_value="create"):
            settings = app.load_project_settings()

        self.assertTrue(app.settings_path.is_file())
        self.assertEqual(
            settings["new hardware/ScopeFoundryHW_dir"],
            "ScopeFoundryHW",
        )
        self.assertEqual(
            settings["publish HW on GitHub/ScopeFoundryHW_dir"],
            settings["new hardware/ScopeFoundryHW_dir"],
        )

    def test_publishing_uses_new_hardware_folder_and_clears_old_selection(self):
        application = QtWidgets.QApplication.instance()
        if application is None:
            application = QtWidgets.QApplication([])

        first = self.project_folder / "first"
        second = self.project_folder / "second"
        (first / "old_hw").mkdir(parents=True)
        (second / "new_hw").mkdir(parents=True)
        app = ToolsApp(project_folder=self.project_folder)
        app.add_page(NewHardware(app))
        app.add_page(PublishHW(app))
        hardware = app.pages["new hardware"]
        publish = app.pages["publish HW on GitHub"]
        widget = publish.ui

        self.assertIsNot(
            hardware.settings.get_lq("ScopeFoundryHW_dir"),
            publish.settings.get_lq("ScopeFoundryHW_dir"),
        )
        hardware.settings["ScopeFoundryHW_dir"] = str(first)
        self.assertEqual(publish.settings["ScopeFoundryHW_dir"], "first")
        self.assertEqual(widget.available_list.item(0).text(), "old_hw")
        widget.available_list.item(0).setSelected(True)
        widget.move_to_selected()
        publish.settings["ScopeFoundryHW_dir"] = str(second)
        self.assertEqual(hardware.settings["ScopeFoundryHW_dir"], "second")
        self.assertEqual(widget.selected_list.count(), 0)
        self.assertEqual(widget.available_list.item(0).text(), "new_hw")
        widget.available_list.item(0).setSelected(True)
        widget.move_to_selected()
        with patch("ScopeFoundry.tools.pages.publish_hw.publish_hw") as publish_hw:
            widget.publish_selected()
        self.assertEqual(
            publish_hw.call_args.args[2],
            str((second / "new_hw").resolve()),
        )
        with patch(
            "ScopeFoundry.tools.pages.new_hardware.new_hw",
            return_value={
                "MODULE_NAME": "test_hw",
                "ADD_TO_APP": "import test_hw",
                "TEST_APP_FILE_NAME": "test_app.py",
            },
        ) as new_hw:
            hardware.new_hardware()
        self.assertEqual(
            new_hw.call_args.kwargs["scopefoundryhw_dir"],
            second.resolve(),
        )

        app.settings_path.parent.mkdir(parents=True)
        ini_io.save_settings(str(app.settings_path), {})
        app.save_settings()
        saved = ini_io.load_settings(str(app.settings_path))
        self.assertEqual(saved["new hardware/ScopeFoundryHW_dir"], "second")
        self.assertEqual(saved["publish HW on GitHub/ScopeFoundryHW_dir"], "second")

    def test_legacy_hardware_folder_is_migrated_and_new_value_takes_precedence(self):
        application = QtWidgets.QApplication.instance()
        if application is None:
            application = QtWidgets.QApplication([])

        app = ToolsApp(project_folder=self.project_folder)
        app.add_page(NewHardware(app))
        app.add_page(PublishHW(app))
        app.settings_path.parent.mkdir(parents=True)
        legacy = "new hardware/ScopeFoundryHW folder"
        current = "new hardware/ScopeFoundryHW_dir"
        publish = "publish HW on GitHub/ScopeFoundryHW_dir"
        old_folder = str(self.project_folder / "old")
        new_folder = str(self.project_folder / "new")
        ini_io.save_settings(str(app.settings_path), {legacy: old_folder})

        app.load_project_settings()
        self.assertEqual(
            app.pages["new hardware"].settings["ScopeFoundryHW_dir"], "old"
        )
        app.save_settings()
        saved = ini_io.load_settings(str(app.settings_path))
        self.assertNotIn(legacy, saved)
        self.assertEqual(saved[current], "old")
        self.assertEqual(saved[publish], "old")

        ini_io.save_settings(
            str(app.settings_path),
            {legacy: old_folder, current: new_folder, publish: old_folder},
        )
        app.load_project_settings()
        self.assertEqual(
            app.pages["new hardware"].settings["ScopeFoundryHW_dir"], "new"
        )
        self.assertEqual(
            app.pages["publish HW on GitHub"].settings["ScopeFoundryHW_dir"],
            "new",
        )
        prepare_project_marker(self.project_folder)
        saved = ini_io.load_settings(str(app.settings_path))
        self.assertNotIn(legacy, saved)
        self.assertEqual(saved[current], "new")

        ini_io.save_settings(str(app.settings_path), {publish: old_folder})
        prepare_project_marker(self.project_folder)
        saved = ini_io.load_settings(str(app.settings_path))
        self.assertNotIn(legacy, saved)
        self.assertEqual(saved[current], "old")
        self.assertEqual(saved[publish], "old")

    def test_legacy_publish_page_uses_new_hardware_folder(self):
        application = QtWidgets.QApplication.instance()
        if application is None:
            application = QtWidgets.QApplication([])

        first = self.project_folder / "ScopeFoundryHW"
        second = self.project_folder / "other-hardware"
        (first / "old_hw").mkdir(parents=True)
        (second / "new_hw").mkdir(parents=True)
        app = ToolsApp(project_folder=self.project_folder)
        app.add_page(NewHardware(app))
        app.add_page(PublishOnGH(app))
        page = app.pages["publish on gh"]
        self.assertIn("ScopeFoundryHW_dir", page.settings)
        page.ui.available_list.item(0).setSelected(True)
        page.ui.move_to_selected()
        page.settings["ScopeFoundryHW_dir"] = str(second)
        self.assertEqual(
            app.pages["new hardware"].settings["ScopeFoundryHW_dir"], "other-hardware"
        )
        self.assertEqual(page.ui.selected_list.count(), 0)
        self.assertEqual(page.ui.available_list.item(0).text(), "new_hw")

    def test_project_switch_restores_each_hardware_folder(self):
        application = QtWidgets.QApplication.instance()
        if application is None:
            application = QtWidgets.QApplication([])

        other_project = self.project_folder.parent / "other-project"
        setting = "new hardware/ScopeFoundryHW_dir"
        first_folder = str(self.project_folder / "custom-hardware")
        for project, folder in (
            (self.project_folder, first_folder),
            (other_project, str(other_project / "ScopeFoundryHW")),
        ):
            marker = project / ".scopefoundry" / "tools.ini"
            marker.parent.mkdir(parents=True)
            ini_io.save_settings(str(marker), {setting: folder})

        app = ToolsApp(project_folder=self.project_folder)
        app.add_page(NewHardware(app))
        app.add_page(PublishHW(app))
        app.load_project_settings()
        app.set_project_folder(other_project)
        self.assertEqual(
            app.pages["publish HW on GitHub"].ui.parent_dir,
            str((other_project / "ScopeFoundryHW").resolve()),
        )
        app.set_project_folder(self.project_folder)
        self.assertEqual(
            app.pages["publish HW on GitHub"].ui.parent_dir,
            str((self.project_folder / "custom-hardware").resolve()),
        )

    def test_project_folder_change_selects_another_project_folder(self):
        application = QtWidgets.QApplication.instance()
        if application is None:
            application = QtWidgets.QApplication([])

        app = ToolsApp(project_folder=self.project_folder)
        app.add_page(NewHardware(app))
        app.add_page(PublishHW(app))
        other_project = self.project_folder.parent / "other-project"

        with patch.object(app, "_missing_settings_choice", return_value="select"), \
             patch.object(
                 QtWidgets.QFileDialog,
                 "getExistingDirectory",
                 return_value=str(other_project),
             ):
            app.settings["project folder"] = str(self.project_folder / "missing")

        self.assertEqual(
            app.settings["project folder"],
            str(other_project.resolve()),
        )

    def test_new_measurement_and_hardware_have_selectable_folders(self):
        application = QtWidgets.QApplication.instance()
        if application is None:
            application = QtWidgets.QApplication([])

        app = ToolsApp(project_folder=self.project_folder)
        measurement = NewMeasurement(app)
        measurement.setup()
        hardware = NewHardware(app)
        hardware.setup()

        self.assertIn("measurement folder", measurement.settings)
        self.assertEqual(
            measurement.settings["measurement folder"],
            "measurements",
        )
        self.assertIn("ScopeFoundryHW_dir", hardware.settings)
        self.assertEqual(
            hardware.settings["ScopeFoundryHW_dir"],
            "ScopeFoundryHW",
        )

    def test_project_folder_resolves_directly_and_upward(self):
        implementation = self.project_folder / "nested" / "demo"
        implementation.mkdir(parents=True)

        class ResolutionApp(QtCore.QObject):
            pass

        app = ResolutionApp()
        app.implementation_path = implementation
        app.microscope_config_path = implementation / "demo.scopefoundry"
        app.log = Mock()
        handler = ConfigurationHandler(app)

        marker = self.project_folder / ".scopefoundry" / "tools.ini"
        marker.parent.mkdir(parents=True)
        marker.write_text("[tools]\n", encoding="utf-8")
        handler.set_project_folder(self.project_folder)

        resolved = handler.get_project_folder()
        self.assertEqual(resolved, self.project_folder.resolve())

        moved_implementation = self.project_folder.parent / "elsewhere" / "nested" / "demo"
        moved_implementation.mkdir(parents=True)
        app.implementation_path = moved_implementation
        handler.set_config_value("project_folder", "../project")

        self.assertEqual(handler.get_project_folder(), self.project_folder.resolve())

    def test_project_folder_missing_and_invalid_associations(self):
        implementation = self.project_folder / "demo"
        implementation.mkdir(parents=True)

        class ResolutionApp(QtCore.QObject):
            pass

        app = ResolutionApp()
        app.implementation_path = implementation
        app.microscope_config_path = implementation / "demo.scopefoundry"
        app.log = Mock()
        handler = ConfigurationHandler(app)

        self.assertIsNone(handler.get_project_folder())
        with self.assertRaises(ValueError):
            handler.set_project_folder(self.project_folder)
        handler.set_config_value("project_folder", "../missing-project")
        with self.assertRaises(ValueError):
            handler.get_project_folder()

    def test_project_folder_direct_resolution_requires_marker(self):
        implementation = self.project_folder / "demo"
        implementation.mkdir(parents=True)
        self.project_folder.mkdir(exist_ok=True)

        class ResolutionApp(QtCore.QObject):
            pass

        app = ResolutionApp()
        app.implementation_path = implementation
        app.microscope_config_path = implementation / "demo.scopefoundry"
        app.log = Mock()
        handler = ConfigurationHandler(app)
        handler.set_config_value("project_folder", "..")

        with self.assertRaises(ValueError):
            handler.get_project_folder()


if __name__ == "__main__":
    unittest.main()
