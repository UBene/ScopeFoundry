import copy
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from ScopeFoundry.base_app.component_picker import (
    ComponentRemovalError,
    DynamicComponents,
)
from ScopeFoundry.component_collection import ComponentCollection


class DynamicComponentRemovalTests(unittest.TestCase):
    def _manager_with_entries(self, entries):
        state = {"config": {"other": 1, "dynamic_components": copy.deepcopy(entries)}}
        app = SimpleNamespace(
            hardware=ComponentCollection(),
            measurements=ComponentCollection(),
            remove_hardware=Mock(),
            remove_measurement=Mock(),
        )
        manager = DynamicComponents.__new__(DynamicComponents)
        manager.app = app
        manager.added = {}
        manager.order = list(entries)
        manager.unresolved = []
        manager._read_config = Mock(side_effect=lambda: copy.deepcopy(state["config"]))

        def save_config(config):
            state["config"] = copy.deepcopy(config)

        manager._save_config = Mock(side_effect=save_config)
        for entry in entries:
            kind = entry["kind"]
            name = entry["arguments"]["kwargs"]["name"]
            component = SimpleNamespace(name=name)
            manager._collection(kind).add(name, component)
            manager.added[(kind, name)] = entry
        return manager, state

    @staticmethod
    def _entry(kind, name):
        return {
            "module": "test.components",
            "class_name": f"{name.title()}Component",
            "kind": kind,
            "arguments": {"kwargs": {"name": name}},
        }

    def test_linked_measurements_are_removed_before_selected_hardware(self):
        hardware = self._entry("hardware", "device")
        measurement = {
            **self._entry("measurement", "acquisition"),
            "measurement_options": {"unhide_on_connection": "device"},
        }
        manager, state = self._manager_with_entries([hardware, measurement])
        calls = []
        manager._remove_running = Mock(
            side_effect=lambda kind, name, **_kwargs: calls.append((kind, name))
        )

        manager.remove_saved([hardware, measurement], [hardware])

        self.assertEqual(
            calls,
            [("measurement", "acquisition"), ("hardware", "device")],
        )
        self.assertEqual(state["config"]["dynamic_components"], [])

    def test_save_failure_preserves_entry_and_continues_with_next_selection(self):
        first = self._entry("hardware", "first")
        second = self._entry("hardware", "second")
        manager, state = self._manager_with_entries([first, second])
        original_save = manager._save_config.side_effect

        def save_once(config):
            if config["dynamic_components"] == [second]:
                raise OSError("disk full")
            original_save(config)

        manager._save_config.side_effect = save_once
        manager._remove_running = Mock()

        with self.assertRaisesRegex(ComponentRemovalError, "disk full"):
            manager.remove_saved([first, second], [first, second])

        self.assertEqual(state["config"]["dynamic_components"], [first])
        manager._remove_running.assert_called_once_with(
            "hardware", "second", del_entry=True
        )

    def test_live_removal_failure_leaves_saved_entry_removed(self):
        hardware = self._entry("hardware", "device")
        manager, state = self._manager_with_entries([hardware])
        manager._remove_running = Mock(side_effect=RuntimeError("teardown failed"))

        with self.assertRaisesRegex(ComponentRemovalError, "teardown failed"):
            manager.remove_saved([hardware], [hardware])

        self.assertEqual(state["config"]["dynamic_components"], [])
        self.assertIn("device", manager.app.hardware)
        manager._remove_running.assert_called_once_with(
            "hardware", "device", del_entry=True
        )


if __name__ == "__main__":
    unittest.main()
