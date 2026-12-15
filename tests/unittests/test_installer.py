import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ScopeFoundry.tools.features import installer


class TestInstaller(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.project_folder = Path(self.temp_dir.name) / "project"

    def tearDown(self):
        self.temp_dir.cleanup()

    @patch("ScopeFoundry.tools.features.installer._run")
    @patch("ScopeFoundry.tools.features.installer.uv_available", return_value=True)
    @patch("ScopeFoundry.tools.features.installer._init_uv", return_value=True)
    @patch("ScopeFoundry.tools.features.project.init_project_folder")
    def test_create_project_initializes_environment_and_reconciles(
        self,
        init_project_folder,
        init_uv,
        uv_available,
        run,
    ):
        init_project_folder.return_value = {"skill_sync_result": None}

        result = installer.create_project(
            self.project_folder,
            app_name="fancy_app",
            python="3.14",
        )

        self.assertTrue(result.manifest_created)
        init_uv.assert_called_once_with(self.project_folder, "3.14")
        init_project_folder.assert_called_once_with(
            self.project_folder,
            "fancy_app",
        )
        self.assertIn(
            unittest.mock.call(
                ["uv", "add", "ScopeFoundry"],
                self.project_folder,
            ),
            run.call_args_list,
        )

    @patch("ScopeFoundry.tools.features.installer._run")
    @patch("ScopeFoundry.tools.features.installer.uv_available", return_value=True)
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
            "ScopeFoundry.tools.features.installer._init_uv",
            return_value=False,
        ) as init_uv:
            result = installer.update_project(
                self.project_folder,
                python="3.13",
            )

        init_uv.assert_called_once_with(self.project_folder, "3.13")
        self.assertTrue(result.manifest_created)

    @patch("ScopeFoundry.tools.features.installer._run")
    @patch("ScopeFoundry.tools.features.installer.uv_available", return_value=True)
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

        result = installer.update_project(self.project_folder)

        self.assertFalse(result.manifest_created)
        self.assertFalse((self.project_folder / ".python-version").exists())
        commands = [call.args[0] for call in run.call_args_list]
        self.assertIn(["uv", "remove", "ScopeFoundry"], commands)
        self.assertIn(["uv", "add", "ScopeFoundry"], commands)

    @patch("ScopeFoundry.tools.features.installer._run")
    @patch("ScopeFoundry.tools.features.installer.uv_available", return_value=True)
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

        result = installer.upgrade_scopefoundry(self.project_folder)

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
        self.assertTrue(installer._has_scopefoundry_requirement(self.project_folder))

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


if __name__ == "__main__":
    unittest.main()
