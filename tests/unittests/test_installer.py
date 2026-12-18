import tempfile
import unittest
import os
import json
import subprocess
from pathlib import Path
from unittest.mock import patch
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from ScopeFoundry.tools.features import conda_porting, project_management


class TestInstaller(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.project_folder = Path(self.temp_dir.name) / "project"

    def tearDown(self):
        self.temp_dir.cleanup()

    @patch("ScopeFoundry.tools.features.project_management._run")
    def test_init_uv_pins_and_creates_selected_python_environment(self, run):
        self.project_folder.mkdir()

        git_initialized = project_management._init_uv(self.project_folder, "3.14")

        self.assertTrue((self.project_folder / ".python-version").is_file())
        self.assertEqual(
            (self.project_folder / ".python-version").read_text(encoding="utf-8"),
            "3.14\n",
        )
        self.assertIn(
            unittest.mock.call(
                ["uv", "venv", "--python", "3.14"],
                self.project_folder.resolve(),
            ),
            run.call_args_list,
        )

    @patch("ScopeFoundry.tools.features.conda_porting.shutil.which", return_value="/conda")
    @patch("ScopeFoundry.tools.features.conda_porting.subprocess.run")
    def test_list_conda_environments_uses_conda_json(self, run, which):
        run.return_value = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout=json.dumps({"envs": ["/opt/conda", "/opt/conda/envs/demo"]}),
            stderr="",
        )

        environments = conda_porting.list_conda_environments()

        self.assertEqual(
            environments,
            ["/opt/conda", "/opt/conda/envs/demo"],
        )
        run.assert_called_once()
        self.assertIn("env", run.call_args.args[0])
        self.assertIn("list", run.call_args.args[0])
        self.assertIn("--json", run.call_args.args[0])

    @patch("ScopeFoundry.tools.features.conda_porting.shutil.which", return_value="/conda")
    @patch("ScopeFoundry.tools.features.conda_porting.subprocess.run")
    def test_extract_conda_environment_writes_migration_files(self, run, which):
        self.project_folder.mkdir()
        run.side_effect = [
            subprocess.CompletedProcess(
                args=[],
                returncode=0,
                stdout="name: demo\ndependencies:\n  - python=3.14\n",
                stderr="",
            ),
            subprocess.CompletedProcess(
                args=[],
                returncode=0,
                stdout="# conda list export\nnumpy=2.0=py\nh5py=3.10=py\n",
                stderr="",
            ),
        ]

        snapshot = conda_porting.extract_conda_environment(
            self.project_folder,
            "/opt/conda/envs/demo",
        )

        self.assertTrue((snapshot / "environment.yml").is_file())
        self.assertTrue((snapshot / "requirements.txt").is_file())
        self.assertTrue((snapshot / "manifest.txt").is_file())
        self.assertIn(
            "numpy==2.0",
            (snapshot / "requirements.txt").read_text(encoding="utf-8"),
        )

    @patch("ScopeFoundry.tools.features.project_management._run")
    @patch("ScopeFoundry.tools.features.project_management.uv_available", return_value=True)
    @patch("ScopeFoundry.tools.features.project_management._init_uv", return_value=True)
    @patch("ScopeFoundry.tools.features.project.init_project_folder")
    def test_create_project_initializes_environment_and_reconciles(
        self,
        init_project_folder,
        init_uv,
        uv_available,
        run,
    ):
        init_project_folder.return_value = {"skill_sync_result": None}

        result = project_management.create_project(
            self.project_folder,
            app_name="fancy_app",
            python="3.14",
        )

        self.assertTrue(result.manifest_created)
        init_uv.assert_called_once_with(self.project_folder.resolve(), "3.14")
        init_project_folder.assert_called_once_with(
            self.project_folder.resolve(),
            "fancy_app",
        )
        self.assertIn(
            unittest.mock.call(
                ["uv", "add", "ScopeFoundry"],
                self.project_folder.resolve(),
            ),
            run.call_args_list,
        )

    @patch("ScopeFoundry.tools.features.project_management._run")
    @patch("ScopeFoundry.tools.features.project_management.uv_available", return_value=True)
    @patch("ScopeFoundry.tools.features.project_management._init_uv", return_value=True)
    @patch(
        "ScopeFoundry.tools.features.project.sync_shipped_skills",
        return_value=None,
    )
    def test_create_project_creates_marker_and_application(
        self,
        sync_skipped,
        init_uv,
        uv_available,
        run,
    ):
        result = project_management.create_project(
            self.project_folder,
            app_name="widget_app",
            python="3.14",
        )

        marker = self.project_folder / ".scopefoundry" / "tools.ini"
        app_file = self.project_folder / "widget_app" / "app.py"
        config_file = self.project_folder / "widget_app" / "app.scopefoundry"
        self.assertTrue(marker.is_file())
        self.assertTrue(app_file.is_file())
        self.assertTrue(config_file.is_file())
        self.assertEqual(result.project_folder, self.project_folder.resolve())

    @patch("ScopeFoundry.tools.features.project_management._run")
    @patch("ScopeFoundry.tools.features.project_management.uv_available", return_value=True)
    @patch("ScopeFoundry.tools.features.project.init_project_folder")
    def test_update_missing_manifest_initializes_uv(
        self,
        init_project_folder,
        uv_available,
        run,
    ):
        self.project_folder.mkdir()
        init_project_folder.return_value = {"skill_sync_result": None}

        with patch(
            "ScopeFoundry.tools.features.project_management._init_uv",
            return_value=False,
        ) as init_uv:
            result = project_management.update_project(
                self.project_folder,
                python="3.13",
            )

        init_uv.assert_called_once_with(self.project_folder.resolve(), "3.13")
        self.assertTrue(result.manifest_created)

    @patch("ScopeFoundry.tools.features.project_management._run")
    @patch("ScopeFoundry.tools.features.project_management.uv_available", return_value=True)
    @patch("ScopeFoundry.tools.features.project.init_project_folder")
    def test_update_existing_manifest_preserves_python_and_replaces_dependency(
        self,
        init_project_folder,
        uv_available,
        run,
    ):
        self.project_folder.mkdir()
        (self.project_folder / "pyproject.toml").write_text(
            '[project]\ndependencies = ["ScopeFoundry==2.0", "PyQt6"]\n',
            encoding="utf-8",
        )
        init_project_folder.return_value = {"skill_sync_result": None}

        result = project_management.update_project(self.project_folder)

        self.assertFalse(result.manifest_created)
        self.assertFalse((self.project_folder / ".python-version").exists())
        commands = [call.args[0] for call in run.call_args_list]
        self.assertIn(["uv", "remove", "ScopeFoundry"], commands)
        self.assertIn(["uv", "add", "ScopeFoundry"], commands)

    @patch("ScopeFoundry.tools.features.project_management._run")
    @patch("ScopeFoundry.tools.features.project_management.uv_available", return_value=True)
    @patch("ScopeFoundry.tools.features.project.init_project_folder")
    def test_upgrade_scopefoundry_runs_uv_sync_upgrade(
        self,
        init_project_folder,
        uv_available,
        run,
    ):
        self.project_folder.mkdir()
        (self.project_folder / "pyproject.toml").write_text(
            '[project]\ndependencies = ["ScopeFoundry"]\n',
            encoding="utf-8",
        )
        init_project_folder.return_value = {"skill_sync_result": None}

        result = project_management.upgrade_scopefoundry(self.project_folder)

        run.assert_called_once_with(
            ["uv", "sync", "--upgrade-package", "ScopeFoundry"],
            self.project_folder.resolve(),
        )
        self.assertEqual(
            result["project_folder"],
            self.project_folder.resolve(),
        )

    def test_scopefoundry_requirement_detection_is_case_insensitive(self):
        self.project_folder.mkdir()
        (self.project_folder / "pyproject.toml").write_text(
            '[project]\ndependencies = ["scopefoundry>=3.0"]\n',
            encoding="utf-8",
        )
        self.assertTrue(project_management._has_scopefoundry_requirement(self.project_folder))

    def test_python_policy_warns_for_python_3_12_and_below(self):
        warnings = project_management.validate_python_policy("3.12")
        self.assertTrue(warnings)
        self.assertIn("3.12", warnings[0])

    def test_update_rejects_python_conflicting_with_python_version(self):
        self.project_folder.mkdir()
        (self.project_folder / "pyproject.toml").write_text(
            '[project]\nrequires-python = ">=3.13"\n',
            encoding="utf-8",
        )
        (self.project_folder / ".python-version").write_text(
            "3.13\n",
            encoding="utf-8",
        )

        with patch(
            "ScopeFoundry.tools.features.project_management.uv_available",
            return_value=True,
        ):
            with self.assertRaisesRegex(ValueError, "conflicts"):
                project_management.update_project(
                    self.project_folder,
                    python="3.14",
                )

    @patch("ScopeFoundry.tools.features.project_management.uv_available", return_value=True)
    @patch("ScopeFoundry.tools.features.conda_porting.shutil.which", return_value=None)
    @patch("ScopeFoundry.tools.features.project_management._run")
    @patch("ScopeFoundry.tools.features.project.init_project_folder")
    def test_update_creates_advisory_manifest_snapshot(
        self,
        init_project_folder,
        run,
        which,
        uv_available,
    ):
        self.project_folder.mkdir()
        manifest = self.project_folder / "pyproject.toml"
        manifest.write_text(
            '[project]\ndependencies = ["ScopeFoundry", "PyQt6"]\n',
            encoding="utf-8",
        )
        requirements = self.project_folder / "requirements.txt"
        requirements.write_text("numpy\n", encoding="utf-8")
        init_project_folder.return_value = {"skill_sync_result": None}

        result = project_management.update_project(self.project_folder)

        snapshot_warnings = [
            warning for warning in result.warnings
            if "Advisory migration snapshot created" in warning
        ]
        self.assertEqual(len(snapshot_warnings), 1)
        snapshot = Path(snapshot_warnings[0].rsplit(": ", 1)[1])
        self.assertTrue((snapshot / "pyproject.toml").is_file())
        self.assertTrue((snapshot / "requirements.txt").is_file())
        self.assertTrue((snapshot / "manifest.txt").is_file())

    def test_conda_import_preserves_conflicting_manifest_requirement(self):
        self.project_folder.mkdir()
        (self.project_folder / "pyproject.toml").write_text(
            '[project]\ndependencies = ["numpy>=1.20", "PyQt6"]\n',
            encoding="utf-8",
        )

        imported, skipped, conflicts = conda_porting.plan_conda_import(
            self.project_folder,
            ["numpy==2.0", "h5py==3.10"],
        )

        self.assertIn("h5py==3.10", imported)
        self.assertTrue(any("numpy" in item for item in skipped))
        self.assertTrue(any("numpy" in item for item in conflicts))

    def test_conda_import_can_replace_one_manifest_requirement(self):
        self.project_folder.mkdir()
        manifest = self.project_folder / "pyproject.toml"
        manifest.write_text(
            '[project]\ndependencies = ["numpy>=1.20", "PyQt6"]\n',
            encoding="utf-8",
        )

        imported, skipped, conflicts = conda_porting.plan_conda_import(
            self.project_folder,
            ["numpy==2.0"],
            {"numpy": "replace"},
        )

        self.assertEqual(imported, ["numpy==2.0"])
        conda_porting.replace_manifest_dependency(
            self.project_folder,
            imported,
        )
        self.assertIn(
            '"numpy==2.0"',
            manifest.read_text(encoding="utf-8"),
        )
        self.assertIn('"PyQt6"', manifest.read_text(encoding="utf-8"))

    def test_detect_conda_environment_requires_conda_prefix(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(conda_porting.detect_conda_environment())
        with patch.dict(
            os.environ,
            {"CONDA_PREFIX": str(self.project_folder)},
            clear=True,
        ):
            self.assertEqual(
                conda_porting.detect_conda_environment(),
                self.project_folder.resolve(),
            )

    def test_create_project_cli_parser_has_no_conda_option(self):
        from ScopeFoundry import __main__

        create_parser = __main__.build_create_project_parser()
        options = create_parser.parse_args([])
        self.assertFalse(hasattr(options, "conda_import"))

    def test_update_project_cli_parser_has_conda_option(self):
        from ScopeFoundry import __main__

        update_parser = __main__.build_project_parser(
            "python -m ScopeFoundry update-project"
        )
        update_parser.add_argument(
            "--conda-import",
            choices=("import", "skip"),
            default="skip",
        )
        options = update_parser.parse_args(["--conda-import", "import"])
        self.assertEqual(options.conda_import, "import")

    def test_create_tools_page_has_no_conda_controls(self):
        from ScopeFoundry import LQCollection
        from ScopeFoundry.tools.pages.create_project import CreateProject

        class DummyApp:
            settings = LQCollection()

        DummyApp.settings.New(
            "project folder",
            str,
            initial=str(self.project_folder),
        )
        page = CreateProject(DummyApp())
        page.setup()

        self.assertNotIn("conda import", page.settings.as_dict())
        self.assertNotIn("replace conflicts", page.settings.as_dict())

    def test_create_tools_page_select_project_folder_updates_setting(self):
        from qtpy import QtWidgets
        from ScopeFoundry import LQCollection
        from ScopeFoundry.tools.pages.create_project import CreateProject

        application = QtWidgets.QApplication.instance()
        if application is None:
            application = QtWidgets.QApplication([])

        class DummyApp:
            settings = LQCollection()

        page = CreateProject(DummyApp())
        page.setup()
        page.setup_figure()

        selected = str(self.project_folder)
        with patch.object(
            QtWidgets.QFileDialog,
            "getExistingDirectory",
            return_value=selected,
        ):
            page.select_project_folder()

        self.assertEqual(
            page.settings["project folder"],
            str(self.project_folder.resolve()),
        )
        self.assertEqual(
            page.project_folder_widget.text(),
            str(self.project_folder.resolve()),
        )

    def test_create_tools_page_switches_to_open_project_after_creation(self):
        from ScopeFoundry import LQCollection
        from ScopeFoundry.tools.pages.create_project import CreateProject

        class DummyApp:
            settings = LQCollection()

            def __init__(self):
                self.switch_calls = []

            def switch_mode(self, *args, **kwargs):
                self.switch_calls.append((args, kwargs))

        dummy_app = DummyApp()
        page = CreateProject(dummy_app)
        page.setup()
        page.settings["project folder"] = str(self.project_folder)
        page.settings["application name"] = "widget_app"
        with patch(
            "ScopeFoundry.tools.pages.create_project.create_project",
        ) as create_project, patch(
            "ScopeFoundry.tools.pages.create_project.run_app_detached",
        ) as run_app_detached:
            create_project.return_value = project_management.InstallerResult(
                project_folder=self.project_folder,
                python="3.14",
                created=True,
            )
            run_app_detached.return_value.pid = 4242
            run_app_detached.return_value.poll.return_value = None
            page.create_project()

        create_project.assert_called_once_with(
            self.project_folder.resolve(),
            "widget_app",
            python="3.14",
        )
        run_command = page.settings["run"]
        self.assertIn(
            "uv run python -m widget_app.app",
            run_command,
        )
        self.assertIn("cd ", run_command)
        self.assertIn("Application started (PID 4242)", page.settings["status"])

    def test_update_tools_page_has_no_porting_controls(self):
        from ScopeFoundry import LQCollection
        from ScopeFoundry.tools.pages.update_project import UpdateProject

        class DummyApp:
            settings = LQCollection()

        DummyApp.settings.New(
            "project folder",
            str,
            initial=str(self.project_folder),
        )
        page = UpdateProject(DummyApp())
        page.setup()

        self.assertNotIn("conda import", page.settings.as_dict())
        self.assertNotIn("replace conflicts", page.settings.as_dict())
        self.assertNotIn("conda environment", page.settings.as_dict())
        self.assertNotIn("migration snapshot", page.settings.as_dict())

    def test_platform_wrappers_do_not_mutate_uv_project_state(self):
        repository = Path(__file__).resolve().parents[2]
        for relative in (
            "uv_installers/install_mac.sh",
            "uv_installers/install_windows.bat",
        ):
            text = (repository / relative).read_text(encoding="utf-8")
            self.assertNotIn(" uv init ", text)
            self.assertNotIn(" uv add ", text)
            self.assertNotIn(" uv remove ", text)
            self.assertNotIn(" uv sync ", text)

    def test_windows_installer_is_thin_and_offers_optional_vscode(self):
        repository = Path(__file__).resolve().parents[2]
        iss = (repository / "uv_installers" / "scopefoundry.iss").read_text(
            encoding="utf-8",
        )

        self.assertNotIn("Source: \"staging", iss)
        self.assertNotIn("ScopeFoundry\\uv_installers", iss)
        self.assertIn("Name: \"vscode\"", iss)
        self.assertIn("Source: \"install_windows.bat\"", iss)
        self.assertIn("GetInstallVSCode", iss)

    def test_windows_installer_prerequisites_and_launch_are_versioned(self):
        repository = Path(__file__).resolve().parents[2]
        bat = (repository / "uv_installers" / "install_windows.bat").read_text(
            encoding="utf-8",
        )

        self.assertIn("astral.sh/uv/install.ps1", bat)
        self.assertIn("uv.exe", bat)
        self.assertIn("python install 3.14", bat)
        self.assertIn("/InstallVSCode", bat)
        self.assertIn("Microsoft.VisualStudioCode", bat)
        self.assertIn("ScopeFoundry==$version", bat)
        self.assertIn("python -m ScopeFoundry tools", bat)

    def test_windows_build_workflows_do_not_stage_repository(self):
        repository = Path(__file__).resolve().parents[2]
        workflows = (
            repository / ".github" / "workflows" / "build-windows-installer.yml",
            repository / ".github" / "workflows" / "release.yml",
        )

        for workflow in workflows:
            text = workflow.read_text(encoding="utf-8")
            self.assertNotIn("Stage installer files", text)
            self.assertNotIn("uv_installers/staging", text)


if __name__ == "__main__":
    unittest.main()
