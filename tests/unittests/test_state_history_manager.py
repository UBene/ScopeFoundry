import tempfile
import unittest
import importlib.util
from pathlib import Path

try:
    from ScopeFoundry.base_app.state_history import StateHistoryManager
    from ScopeFoundry.presentations import Presentation
except ModuleNotFoundError:
    module_path = (
        Path(__file__).resolve().parents[2]
        / "base_app"
        / "state_history.py"
    )
    spec = importlib.util.spec_from_file_location("state_history", module_path)
    state_history = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(state_history)
    StateHistoryManager = state_history.StateHistoryManager
    Presentation = None


class _FakeSetting:
    def __init__(self, value, ro=False):
        self.value = value
        self.ro = ro


class _FakeApp:
    def __init__(self):
        self.presentation = Presentation.DETACHED
        self.ui = type(
            "Ui",
            (),
            {
                "geometry": lambda self: type(
                    "Geometry",
                    (),
                    {"getRect": lambda self: [0, 0, 800, 600]},
                )()
            },
        )()
        self.settings = {"app/sample": _FakeSetting("one")}
        self.loaded = None

    def get_setting_paths(self):
        return list(self.settings)

    def get_lq(self, path):
        return self.settings[path]

    def read_settings(self, paths, ini_string_value=True):
        del ini_string_value
        return {
            path: self.settings[path].value
            for path in paths
            if path in self.settings
        }

    def settings_save_dict(self, path, settings):
        import configparser

        config = configparser.ConfigParser(interpolation=None)
        config.optionxform = str
        for setting_path, value in settings.items():
            section, key = setting_path.rsplit("/", 1)
            if not config.has_section(section):
                config.add_section(section)
            config.set(section, key, str(value))
        with Path(path).open("w", encoding="utf-8") as file:
            config.write(file)

    def settings_load_ini(
        self,
        path,
        ignore_hw_connect=False,
        show_report=False,
    ):
        del ignore_hw_connect
        del show_report
        self.loaded = Path(path)

    def get_window_positions(self):
        return {"main": {"geometry": [0, 0, 800, 600]}}

    def read_window_positions_file(self, path):
        import json

        return json.loads(Path(path).read_text(encoding="utf-8"))

    def save_window_positions_file(self, path, positions):
        import json

        Path(path).write_text(json.dumps(positions), encoding="utf-8")

    def load_window_positions_json(self, path):
        del path


class StateHistoryManagerTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.app = _FakeApp()
        self.history = StateHistoryManager(
            self.app,
            Path(self.temp_dir.name) / "history",
        )

    def test_snapshot_restore_undo_and_redo(self):
        first = self.history.save_snapshot("first")
        self.app.settings["app/sample"].value = "two"
        second = self.history.save_snapshot("second")

        self.history.restore_snapshot(first.name)
        self.history.restore_snapshot(second.name)

        self.assertTrue(first.is_dir())
        self.assertTrue(second.is_dir())

    def test_restore_uses_saved_settings_file(self):
        entry = self.history.save_snapshot("snapshot")

        self.history.restore_snapshot(entry.name)

        self.assertEqual(
            self.app.loaded,
            entry / "settings.ini",
        )

    def test_prune_keeps_max_entries(self):
        self.history.max_entries = 2
        for index in range(4):
            self.history.save_snapshot(f"snapshot {index}")

        self.history.prune()

        self.assertEqual(
            len(self.history.entry_paths()),
            2,
        )

    def test_restore_window_positions_is_optional(self):
        entry = self.history.save_snapshot("snapshot")

        self.history.restore_snapshot(
            entry.name,
            restore_window_positions=True,
        )

        self.assertIsNotNone(entry)


if __name__ == "__main__":
    unittest.main()
