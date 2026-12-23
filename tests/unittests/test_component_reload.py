import unittest
from typing import Type, Union, get_type_hints
from unittest.mock import Mock, patch

from ScopeFoundry import HardwareComponent, Measurement
from ScopeFoundry.base_app.component_reload import recompile_class, reload_component
from ScopeFoundry.component_construction import ComponentConstruction


class _Component(ComponentConstruction):
    name = "test_component"


class ComponentReloadTest(unittest.TestCase):
    def test_recompile_class_return_annotation(self):
        self.assertEqual(
            get_type_hints(recompile_class)["return"],
            Union[Type[Measurement], Type[HardwareComponent]],
        )

    def test_reload_selects_component_base(self):
        for kind, base in (("hardware", HardwareComponent), ("measurement", Measurement)):
            with self.subTest(kind=kind):
                component = _Component()
                with patch(
                    "ScopeFoundry.base_app.component_reload.recompile_class",
                    side_effect=ValueError("test"),
                ) as recompile:
                    with self.assertRaisesRegex(RuntimeError, "Failed to reload component"):
                        reload_component(Mock(), component, kind)
                recompile.assert_called_once_with(component, base)


if __name__ == "__main__":
    unittest.main()
