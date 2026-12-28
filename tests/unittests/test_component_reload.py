import unittest
import inspect
from types import SimpleNamespace
from unittest.mock import Mock, patch

from ScopeFoundry.base_app.base_microscope_app import BaseMicroscopeApp
from ScopeFoundry.base_app.component_reload import stop
from ScopeFoundry.component_collection import ComponentCollection
from ScopeFoundry.presentations import Presentation
from ScopeFoundry.helper_funcs import OrderedAttrDict


class _HardwareSettings(dict):
    def __setitem__(self, key, value):
        super().__setitem__(key, value)


class _Hardware:
    def __init__(self):
        self.settings = _HardwareSettings(connected=True)
        self.is_connected = True


class _Measurement:
    def __init__(self, measuring=True):
        self._measuring = measuring
        self.activation = _MeasurementActivation()
        self.terminate_called = False

    def is_measuring(self):
        return self._measuring

    def terminate(self):
        self.terminate_called = True
        self._measuring = False


class _MeasurementActivation:
    def __init__(self):
        self.value = None

    def update_value(self, value):
        self.value = value


class _MeasurementSettings(dict):
    def __init__(self):
        super().__init__(hidden=False)
        self.hidden_lq = _HiddenLQ()

    def get_lq(self, _name):
        return self.hidden_lq


class _HiddenLQ:
    def __init__(self):
        self.updated_value = {bool: _HiddenSignal()}


class _HiddenSignal:
    def connect(self, _callback):
        pass

    def disconnect(self, _callback):
        pass


class OrderedAttrDictCompatibilityTests(unittest.TestCase):
    def test_backward_compatible_none_and_attributes(self):
        collection = OrderedAttrDict()
        collection.add("component", None)

        self.assertIs(collection["component"], None)
        self.assertIs(collection.component, None)


class ComponentCollectionTests(unittest.TestCase):
    def test_item_assignment_updates_mapping_and_attribute_access(self):
        collection = ComponentCollection()
        component = object()

        collection["component"] = component

        self.assertIs(collection["component"], component)
        self.assertIs(collection.component, component)

    def test_tombstone_is_hidden_and_replacement_preserves_position(self):
        collection = ComponentCollection()
        first = object()
        third = object()
        collection.add("first", first)
        collection.add("second", object())
        collection.add("third", third)

        collection.tombstone("second")

        self.assertEqual(list(collection.keys()), ["first", "third"])
        self.assertEqual(list(collection.values()), [first, third])
        self.assertEqual(dict(collection), {"first": first, "third": third})
        self.assertEqual(len(collection), 2)
        self.assertNotIn("second", collection)
        with self.assertRaises(KeyError):
            collection["second"]
        with self.assertRaises(AttributeError):
            getattr(collection, "second")

        replacement = object()
        collection.restore("second", replacement)
        self.assertEqual(list(collection.keys()), ["first", "second", "third"])
        self.assertIs(collection["second"], replacement)

    def test_none_assignment_is_rejected(self):
        collection = ComponentCollection()
        collection.add("component", object())

        with self.assertRaises(TypeError):
            collection["component"] = None

    def test_backing_store_is_regular_dict(self):
        collection = ComponentCollection()

        self.assertIsInstance(collection._components, dict)


class ReloadStopTests(unittest.TestCase):
    def test_measurement_stop_updates_activation_when_measuring(self):
        measurement = _Measurement(measuring=True)

        stopped = stop(measurement, "measurement")

        self.assertTrue(stopped)
        self.assertFalse(measurement.activation.value)


class ReloadAppTests(unittest.TestCase):
    def test_reload_returns_replacement_component(self):
        app = SimpleNamespace(dynamic_components=SimpleNamespace(reload=Mock()))
        old_component = SimpleNamespace(name="test_component")
        replacement = object()
        app.dynamic_components.reload.return_value = replacement

        result = BaseMicroscopeApp._reload_component(app, old_component, "measurement")

        self.assertIs(result, replacement)
        app.dynamic_components.reload.assert_called_once_with(
            "measurement", "test_component"
        )

    def test_hardware_removal_is_permanent_by_default(self):
        signature = inspect.signature(BaseMicroscopeApp.remove_hardware)

        self.assertIs(signature.parameters["del_entry"].default, True)

    def test_add_hardware_replaces_placeholder_without_duplicate_error(self):
        app = SimpleNamespace(
            hardware=ComponentCollection(),
            add_lq_collection_to_settings_path=lambda _settings: None,
            status_actions={},
        )
        app.hardware.add("test_hw", object())
        app.hardware.tombstone("test_hw")
        replacement = SimpleNamespace(name="test_hw", settings=object())

        with patch(
            "ScopeFoundry.base_app.base_microscope_app.auto_color",
            return_value=None,
        ):
            result = BaseMicroscopeApp.add_hardware(app, replacement)

        self.assertIs(result, replacement)
        self.assertIs(app.hardware["test_hw"], replacement)

    def test_measurement_removal_is_permanent_by_default(self):
        signature = inspect.signature(BaseMicroscopeApp.remove_measurement)

        self.assertIs(signature.parameters["del_entry"].default, True)

    def test_add_measurement_replaces_placeholder_without_duplicate_error(self):
        app = SimpleNamespace(
            measurements=ComponentCollection(),
            presentation=Presentation.DETACHED,
            ui=SimpleNamespace(),
            set_measurement_connection_visibility=lambda _measure, _hardware: None,
            add_lq_collection_to_settings_path=lambda _settings: None,
            _on_measure_hidden_changed=lambda _measure, _hidden: None,
            load_measure_ui=Mock(),
        )
        app.measurements.add("test_measure", object())
        app.measurements.tombstone("test_measure")
        replacement = SimpleNamespace(
            name="test_measure",
            settings=_MeasurementSettings(),
            color=None,
        )

        with patch(
            "ScopeFoundry.base_app.base_microscope_app.auto_color",
            return_value=None,
        ):
            result = BaseMicroscopeApp.add_measurement(
                app,
                replacement,
            )

        self.assertIs(result, replacement)
        self.assertIs(app.measurements["test_measure"], replacement)
        app.load_measure_ui.assert_called_once_with(replacement)


if __name__ == "__main__":
    unittest.main()
