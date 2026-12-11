import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ScopeFoundry import __main__ as scopefoundry_main
from ScopeFoundry.tools.features.new_app import (
    discover_applications,
    new_app,
)
from ScopeFoundry.tools.features.project import init_project_folder


class Tools0009Tests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.project_folder = Path(self.temporary_directory.name) / "project"

    def test_new_app_creates_bare_template_and_association(self):
        launch_command = new_app(self.project_folder, "demo-app")

        implementation = self.project_folder / "demo-app"
        module = implementation / "demo_app.py"
        config = implementation / "demo_app.scopefoundry"
        self.assertEqual(launch_command, "uv run python demo_app/demo_app.py")
        self.assertTrue(module.is_file())
        self.assertIn("class DemoApp", module.read_text(encoding="utf-8"))
        self.assertIn("pass", module.read_text(encoding="utf-8"))
        saved_config = json.loads(config.read_text(encoding="utf-8"))
        self.assertEqual(saved_config["project_folder"], "..")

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
        settings_path = self.project_folder / "tools_defaults.ini"
        self.assertTrue(settings_path.is_file())
        settings_text = settings_path.read_text(encoding="utf-8")
        self.assertIn("ScopeFoundryHW_dir", settings_text)

    def test_init_with_app_name_creates_app_and_launch_command(self):
        result = init_project_folder(self.project_folder, "my_app")
        implementation = (self.project_folder / "my_app").resolve()
        self.assertEqual(result["implementation_path"], implementation)
        self.assertEqual(result["launch_command"], "uv run python my_app/my_app.py")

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
        self.assertTrue((self.project_folder / "cli_app" / "cli_app.py").is_file())


if __name__ == "__main__":
    unittest.main()
