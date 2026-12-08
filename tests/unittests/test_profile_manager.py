import tempfile
import unittest
import importlib.util
import configparser
import json
from pathlib import Path

try:
    from ScopeFoundry.base_app.profile_manager import (
        DEFAULT_PROFILE_METADATA,
        ProfileApplicationAdapter,
        ProfileDuplicateError,
        ProfileManager,
    )
except ModuleNotFoundError:
    module_path = (
        Path(__file__).resolve().parents[2]
        / "base_app"
        / "profile_manager.py"
    )
    spec = importlib.util.spec_from_file_location("profile_manager", module_path)
    profile_manager = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(profile_manager)
    DEFAULT_PROFILE_METADATA = profile_manager.DEFAULT_PROFILE_METADATA
    ProfileApplicationAdapter = profile_manager.ProfileApplicationAdapter
    ProfileDuplicateError = profile_manager.ProfileDuplicateError
    ProfileManager = profile_manager.ProfileManager


class _FakeConfiguration:
    def __init__(self):
        self.values = {}

    def get_config_value(self, name, default):
        return self.values.get(name, default)

    def set_config_value(self, name, value):
        self.values[name] = value


class _FakeApp:
    def __init__(self):
        self._setting_paths = {
            "app/sample": type("Setting", (), {"ro": False})(),
            "app/protected": type("Setting", (), {"ro": True})(),
        }
        self.settings = {"app/sample": "one"}
        self.settings_load_error = None
        self.positions_load_error = None
        self.positions = {"main": {"geometry": [0, 0, 800, 600]}}
        self.configuration_handler = _FakeConfiguration()
        self.saved_settings_calls = []

    def get_setting_paths(self):
        return list(self._setting_paths)

    def read_settings(self, paths, ini_string_value=True):
        del ini_string_value
        return {
            path: self.settings.get(path, "")
            for path in paths
            if path in self.settings
        }

    def settings_load_ini(self, path):
        if self.settings_load_error:
            raise self.settings_load_error
        del path

    def get_window_positions(self):
        return dict(self.positions)

    def load_window_positions_json(self, path, adjust_main_window_size):
        del path
        del adjust_main_window_size
        if self.positions_load_error:
            raise self.positions_load_error

    def read_settings_file(self, path):
        config = configparser.ConfigParser(interpolation=None)
        config.optionxform = str
        config.read(path)
        settings = {}
        for section in config.sections():
            for key, value in config.items(section):
                settings[f"{section}/{key}"] = {
                    "True": True,
                    "False": False,
                }.get(value, value)
        return settings

    def settings_save_dict(self, path, settings):
        self.saved_settings_calls.append((Path(path), dict(settings)))
        config = configparser.ConfigParser(interpolation=None)
        config.optionxform = str
        for setting_path, value in settings.items():
            parts = str(setting_path).split("/")
            section = "/".join(parts[:-1])
            key = parts[-1]
            if section and not config.has_section(section):
                config.add_section(section)
            if section:
                config.set(section, key, str(value))
        with Path(path).open("w", encoding="utf-8") as file:
            config.write(file)

    def read_window_positions_file(self, path):
        del path
        return dict(self.positions)

    def save_window_positions_file(self, path, positions):
        Path(path).write_text(json.dumps(positions), encoding="utf-8")


class ProfileManagerTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.app = _FakeApp()
        self.module = ProfileManager(
            self.app,
            Path(self.temp_dir.name) / "profiles",
            application=ProfileApplicationAdapter(self.app),
        )

    def test_duplicate_profile_name_is_rejected(self):
        self.module.save("profile", setting_paths=["app/sample"])

        with self.assertRaises(ProfileDuplicateError):
            self.module.save("profile", setting_paths=["app/sample"])

    def test_start_up_save_uses_application_settings_adapter(self):
        self.module.save("start_up", setting_paths=["app/sample"])

        profile_dir = Path(self.temp_dir.name) / "profiles" / "start_up"
        self.assertTrue((profile_dir / "settings.ini").is_file())
        self.assertTrue((profile_dir / "window_positions.json").is_file())
        self.assertTrue(
            any(path.name == "settings.ini" for path, _settings in self.app.saved_settings_calls)
        )

    def test_update_preserves_existing_profile_metadata(self):
        self.module.save("profile", setting_paths=["app/sample"])
        metadata = {"favorite": True, "load_window_positions": False}
        self.module.update(
            "profile",
            setting_paths=["app/sample"],
            metadata=metadata,
        )
        self.app.settings["app/sample"] = "two"
        self.module.update(
            "profile",
            setting_paths=["app/sample"],
        )

        saved = self.module.read_settings("profile")
        metadata = self.module.read_metadata("profile")
        self.assertEqual(saved["app/sample"], "two")
        self.assertFalse(metadata["load_window_positions"])

    def test_failed_settings_load_does_not_change_selection(self):
        self.module.save("profile", setting_paths=["app/sample"])
        self.module.set_selected_profile("previous")
        self.app.settings_load_error = RuntimeError("broken profile")

        result = self.module.load("profile")

        self.assertFalse(result.success)
        self.assertEqual(self.module.selected_profile_name, "previous")

    def test_window_position_failure_does_not_warn_or_change_settings(self):
        self.module.save("profile", setting_paths=["app/sample"])
        self.app.positions_load_error = RuntimeError("broken layout")

        result = self.module.load("profile")

        self.assertTrue(result.success)
        self.assertEqual(self.module.selected_profile_name, "profile")

    def test_deleting_startup_profile_selects_next_profile(self):
        self.module.save("a", setting_paths=["app/sample"])
        self.module.save("b", setting_paths=["app/sample"])
        self.module.set_startup_profile("a")

        self.module.delete("a")

        self.assertEqual(self.module.startup_profile_name, "b")

    def test_deleting_last_startup_profile_creates_start_up(self):
        self.module.save("profile", setting_paths=["app/sample"])
        self.module.set_startup_profile("profile")

        self.module.delete("profile")

        self.assertEqual(self.module.startup_profile_name, "start_up")
        self.assertIn("start_up", self.module.profile_names())

    def test_default_metadata_is_used_when_corrupt(self):
        self.module.save("profile", setting_paths=["app/sample"])
        metadata_path = Path(self.temp_dir.name) / "profiles" / "profile" / "metadata.json"
        metadata_path.write_text("{broken", encoding="utf-8")

        self.assertEqual(
            self.module.read_metadata("profile"),
            DEFAULT_PROFILE_METADATA,
        )

    def test_default_metadata_is_used_when_profile_name_is_none(self):
        self.assertEqual(
            self.module.read_metadata(None),
            DEFAULT_PROFILE_METADATA,
        )

    def test_setting_update_and_removal_use_profile_store(self):
        self.module.save("profile", setting_paths=["app/sample"])

        self.module.set_setting("profile", "app/sample", "updated")
        self.module.remove_setting("profile", "app/sample")

        self.assertNotIn(
            "app/sample",
            self.module.read_settings("profile"),
        )

    def test_startup_plan_loads_configured_profile(self):
        self.module.save("profile", setting_paths=["app/sample"])
        self.module.set_startup_profile("profile")

        plan = self.module.startup_plan([])

        self.assertEqual(plan.action, "load")
        self.assertEqual(plan.profile_name, "profile")

    def test_startup_plan_clears_missing_profile_and_migrates(self):
        self.module.set_startup_profile("missing")
        legacy = Path(self.temp_dir.name) / "legacy.ini"

        plan = self.module.startup_plan([legacy])

        self.assertEqual(self.module.startup_profile_name, "")
        self.assertEqual(plan.action, "migrate")


if __name__ == "__main__":
    unittest.main()
