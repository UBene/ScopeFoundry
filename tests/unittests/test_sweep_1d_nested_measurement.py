import time
import unittest
import tempfile
from pathlib import Path

import pyqtgraph as pg
from qtpy import QtCore, QtWidgets

from ScopeFoundry import BaseMicroscopeApp, Measurement, Sweep1D
from ScopeFoundry.sweeping.sweep_nd_base import SweepNDBase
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
    def test_regular_panel_collapse_helper(self):
        qt_app = QtWidgets.QApplication.instance()
        if qt_app is None:
            qt_app = QtWidgets.QApplication([])

        child = QtWidgets.QWidget()
        panel = SweepNDBase._make_collapsible_panel("Controls", child)
        panel.show()
        QtWidgets.QApplication.processEvents()

        self.assertTrue(panel.toggle_button.isCheckable())
        self.assertTrue(panel.toggle_button.isChecked())
        self.assertTrue(child.isVisible())

        panel.toggle_button.setChecked(False)
        QtWidgets.QApplication.processEvents()
        self.assertFalse(child.isVisible())

        panel.toggle_button.setChecked(True)
        QtWidgets.QApplication.processEvents()
        self.assertTrue(child.isVisible())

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
        run_content = sweep.run_widget.content_widget
        run_labels = {
            label.text()
            for label in run_content.findChildren(QtWidgets.QLabel)
        }
        self.assertTrue(
            {
                "Collection",
                "Initial",
                "Remaining",
                "Alternate",
                "Save in subfolder",
            }.issubset(run_labels)
        )
        for panel in sweep._header_widgets.values():
            self.assertTrue(panel.toggle_button.isCheckable())
            self.assertTrue(panel.toggle_button.isChecked())
            self.assertEqual(
                panel.sizePolicy().horizontalPolicy(),
                QtWidgets.QSizePolicy.Policy.Expanding,
            )
            expected_vertical_policy = (
                QtWidgets.QSizePolicy.Policy.Expanding
                if panel is sweep._header_widgets["collectors"]
                else QtWidgets.QSizePolicy.Policy.Preferred
            )
            self.assertEqual(
                panel.sizePolicy().verticalPolicy(),
                expected_vertical_policy,
            )
            self.assertEqual(panel.minimumWidth(), 1)
            panel.toggle_button.setChecked(False)
            app.qtapp.processEvents()
            self.assertTrue(panel.content_widget.isHidden())
            panel.toggle_button.setChecked(True)
            app.qtapp.processEvents()
            self.assertFalse(panel.content_widget.isHidden())

        actuator_panel = sweep._header_widgets["actuators"]
        sweep.settings["scan_mode"] = "nested"
        app.qtapp.processEvents()
        self.assertFalse(sweep.list_params_widget.isHidden())
        self.assertTrue(sweep.position_list_widget.isHidden())
        self.assertTrue(sweep.retake_widget.isHidden())
        self.assertTrue(sweep.retake_slice_widget.isHidden())
        self.assertTrue(sweep.add_reps_widget.isHidden())

        sweep.settings["scan_mode"] = "position_list"
        app.qtapp.processEvents()
        self.assertTrue(sweep.list_params_widget.isHidden())
        self.assertFalse(sweep.position_list_widget.isHidden())
        self.assertTrue(sweep.retake_widget.isHidden())
        self.assertTrue(sweep.retake_slice_widget.isHidden())
        self.assertTrue(sweep.add_reps_widget.isHidden())
        for name in sweep.actuator_names:
            list_button = sweep.settings.get_lq(
                f"from_list_{name}"
            )._widget_list[-1]
            self.assertIsInstance(list_button, QtWidgets.QPushButton)
            self.assertTrue(list_button.isCheckable())
            self.assertEqual(list_button.text(), "☰")
            self.assertEqual(list_button.minimumWidth(), 28)
            self.assertEqual(list_button.maximumWidth(), 28)
        actuator_panel.toggle_button.setChecked(False)
        app.qtapp.processEvents()
        actuator_panel.toggle_button.setChecked(True)
        app.qtapp.processEvents()
        sweep.ui.resize(400, 300)
        app.qtapp.processEvents()
        self.assertNotIn(
            sweep._compact_start_btn,
            sweep.run_widget.findChildren(QtWidgets.QPushButton),
        )
        sweep._layout_mode_filter.update()
        self.assertFalse(sweep._controls_scroll.isHidden())
        self.assertFalse(sweep._compact_widget.isHidden())
        sweep._set_layout_mode(True)
        self.assertFalse(sweep._compact_widget.isHidden())
        self.assertEqual(sweep._compact_layout.stretch(0), 1)
        self.assertEqual(sweep._controls_scroll.maximumHeight(), 16777215)
        sweep._set_layout_mode(True)
        app.qtapp.processEvents()
        self.assertEqual(sweep.ui.width(), 400)
        self.assertEqual(sweep.ui.height(), 300)
        self.assertEqual(
            sweep._main_splitter.orientation(),
            QtCore.Qt.Orientation.Vertical,
        )
        self.assertGreaterEqual(
            sweep._group_a.minimumHeight(),
            0.40 * sweep.ui.height(),
        )
        self.assertTrue(sweep._group_b.isHidden() is False)
        self.assertGreater(sweep._group_a.width(), 0)
        self.assertGreater(sweep._group_a.height(), 0)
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

        controls_scroll = sweep._controls_scroll
        self.assertIsNotNone(controls_scroll)
        self.assertTrue(controls_scroll.widgetResizable())
        self.assertEqual(
            controls_scroll.widget().sizePolicy().horizontalPolicy(),
            QtWidgets.QSizePolicy.Policy.Expanding,
        )
        app.qtapp.processEvents()
        self.assertEqual(
            controls_scroll.horizontalScrollBarPolicy(),
            QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff,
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
