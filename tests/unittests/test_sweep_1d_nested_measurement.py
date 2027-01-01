import time
import unittest
import tempfile
from pathlib import Path

import pyqtgraph as pg
from qtpy import QtCore, QtWidgets

from ScopeFoundry import BaseMicroscopeApp, Measurement, Sweep1D
from ScopeFoundry.tests.unittests.unittest_helpers import close_app_widgets


class QuickNestedMeasurement(Measurement):
    name = "quick_nested_measurement"

    def __init__(self, app):
        self.completed_runs = 0
        super().__init__(app)

    def run(self):
        time.sleep(0.1)
        self.completed_runs += 1


class NestedWaitSweep1D(Sweep1D):
    name = "nested_wait_sweep_1d"

    def __init__(self, app, nested_measurement, repetitions):
        self.nested_measurement = nested_measurement
        self.repetitions = repetitions
        self.nested_results = []
        super().__init__(
            app,
            actuator_names=("1", "2"),
            range_n_intervals=(1, 1),
            n_any_measurements=0,
            n_read_any_settings=0,
        )

    def run(self):
        for _ in range(self.repetitions):
            if self.interrupt_measurement_called:
                break
            self.nested_results.append(
                self.start_nested_measure_and_wait(self.nested_measurement)
            )


class TestSweep1DNestedMeasurement(unittest.TestCase):
    def test_setup_figure_uses_responsive_graph_and_control_scroll(self):
        working_dir = tempfile.TemporaryDirectory()
        self.addCleanup(working_dir.cleanup)
        app = BaseMicroscopeApp(
            [],
            headless=True,
            working_dir=Path(working_dir.name),
        )
        self.addCleanup(close_app_widgets, app)
        nested = QuickNestedMeasurement(app)
        sweep = NestedWaitSweep1D(app, nested, repetitions=1)

        sweep.setup_figure()
        sweep.ui.resize(400, 300)
        app.qtapp.processEvents()
        self.assertNotIn(
            sweep._compact_start_btn,
            sweep.run_widget.findChildren(QtWidgets.QPushButton),
        )
        sweep._compact_filter.update()
        self.assertFalse(sweep._controls_scroll.isHidden())
        for button in sweep._header_toggle_buttons.values():
            self.assertTrue(button.isChecked())
        self.assertFalse(sweep._compact_widget.isHidden())
        self.assertEqual(
            set(sweep._header_toggle_buttons),
            {"actuators", "collectors", "run"},
        )
        for button in sweep._header_toggle_buttons.values():
            self.assertEqual(button.minimumSize(), button.maximumSize())
            self.assertTrue(button.toolTip())
        self.assertEqual(sweep._header_toggle_buttons["actuators"].text(), "\u2699")
        self.assertEqual(sweep._header_toggle_buttons["collectors"].text(), "\U0001F4E1")
        self.assertEqual(sweep._header_toggle_buttons["run"].text(), "\u22ef")
        sweep._set_compact(False)
        self.assertFalse(sweep._compact_widget.isHidden())
        self.assertTrue(sweep._header_toggle_buttons["actuators"].isChecked())
        self.assertEqual(sweep._compact_layout.stretch(0), 1)
        self.assertLessEqual(sweep._controls_scroll.maximumHeight(), 400)
        sweep._set_header_widget_visible("actuators", False)
        sweep._set_header_widget_visible("collectors", False)
        visible_height = sweep._controls_scroll.height()
        self.assertLess(visible_height, 400)
        sweep._set_compact(True)
        self.assertEqual(sweep.ui.width(), 400)
        self.assertEqual(sweep.ui.height(), 300)
        top_widget = sweep.run_widget.parentWidget()
        self.assertIsInstance(top_widget.layout(), QtWidgets.QVBoxLayout)
        self.assertEqual(
            sweep.ui.sizePolicy().horizontalPolicy(),
            QtWidgets.QSizePolicy.Policy.Ignored,
        )
        self.assertEqual(
            sweep.ui.sizePolicy().verticalPolicy(),
            QtWidgets.QSizePolicy.Policy.Ignored,
        )

        graphs = sweep.ui.findChildren(pg.GraphicsLayoutWidget)
        self.assertEqual(len(graphs), 1)
        graph = graphs[0]
        self.assertGreater(graph.width(), 0)
        self.assertGreater(graph.height(), 0)
        self.assertEqual(graph.minimumWidth(), 1)
        self.assertEqual(graph.minimumHeight(), 1)
        self.assertEqual(
            graph.sizePolicy().horizontalPolicy(),
            QtWidgets.QSizePolicy.Policy.Ignored,
        )
        self.assertEqual(
            graph.sizePolicy().verticalPolicy(),
            QtWidgets.QSizePolicy.Policy.Ignored,
        )

        locator_widget = sweep.locator.widget
        self.assertIsNotNone(locator_widget)
        self.assertTrue(locator_widget.minimumWidth() <= 1)
        self.assertEqual(
            locator_widget.sizePolicy().horizontalPolicy(),
            QtWidgets.QSizePolicy.Policy.Maximum,
        )
        self.assertIsNotNone(sweep.locator.position_label)
        self.assertTrue(sweep.locator.position_label.wordWrap())
        for button in (
            sweep.locator.go_to_btn,
            sweep.locator.as_center_btn,
            sweep.locator.add_btn,
        ):
            self.assertEqual(button.minimumWidth(), 48)
            self.assertLessEqual(button.maximumHeight(), 16777215)
            self.assertTrue(button.toolTip())

        scrolls = sweep.ui.findChildren(QtWidgets.QScrollArea)
        controls_scroll = next(
            (
                scroll
                for scroll in scrolls
                if scroll.verticalScrollBarPolicy()
                == QtCore.Qt.ScrollBarPolicy.ScrollBarAsNeeded
            ),
            None,
        )
        self.assertIsNotNone(controls_scroll)
        self.assertEqual(
            controls_scroll.horizontalScrollBarPolicy(),
            QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff,
        )
        self.assertLessEqual(controls_scroll.maximumHeight(), 400)
        self.assertEqual(
            controls_scroll.sizePolicy().verticalPolicy(),
            QtWidgets.QSizePolicy.Policy.Minimum,
        )
        controls_scroll.widget().setMinimumHeight(796)
        controls_scroll.resize(400, 300)
        app.qtapp.processEvents()
        self.assertGreater(
            controls_scroll.verticalScrollBar().maximum(),
            0,
        )
        self.assertEqual(
            controls_scroll.horizontalScrollBarPolicy(),
            QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff,
        )
        for list_widget in sweep.ui.findChildren(QtWidgets.QListWidget):
            self.assertEqual(
                list_widget.horizontalScrollBarPolicy(),
                QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff,
            )
            self.assertEqual(
                list_widget.verticalScrollBarPolicy(),
                QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff,
            )

    def test_repeated_nested_start_and_wait(self):
        working_dir = tempfile.TemporaryDirectory()
        self.addCleanup(working_dir.cleanup)
        app = BaseMicroscopeApp(
            [],
            headless=True,
            working_dir=Path(working_dir.name),
        )
        self.addCleanup(close_app_widgets, app)
        nested = QuickNestedMeasurement(app)
        sweep = NestedWaitSweep1D(app, nested, repetitions=30)

        sweep.start()
        deadline = time.monotonic() + 10
        while sweep.is_measuring() and time.monotonic() < deadline:
            app.qtapp.processEvents()
            time.sleep(0.005)
        app.qtapp.processEvents()

        if sweep.is_thread_alive():
            sweep._interrupt()
            sweep.acq_thread.wait(1000)

        self.assertFalse(sweep.is_measuring(), "Sweep1D did not finish in time")
        self.assertEqual(sweep.settings["run_state"], "stop_success")
        self.assertEqual(nested.completed_runs, 30)
        self.assertEqual(sweep.nested_results, [True] * 30)
        self.assertEqual(nested.settings["run_state"], "stop_success")


if __name__ == "__main__":
    unittest.main()
