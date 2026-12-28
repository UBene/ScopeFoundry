from .base_app import BaseMicroscopeApp, BaseApp
from .measurement import Measurement
from .hardware import HardwareComponent
from .logged_quantity import LQCollection, LQRange, LoggedQuantity
from .dynamical_widgets.generic_widget import new_widget, add_to_layout
from .dynamical_widgets.tree_widget import new_tree_widget
from .h5_analyze_with_ipynb import analyze_with_ipynb
from .component_collection import ComponentCollection


def _patch_pyqtgraph_gradient_editor():
    try:
        from pyqtgraph.graphicsItems.GradientEditorItem import GradientEditorItem
    except ImportError:
        return

    original = GradientEditorItem.currentColorRejected

    def _safe_currentColorRejected(self):
        if getattr(self, "currentTick", None) is None:
            return
        return original(self)

    GradientEditorItem.currentColorRejected = _safe_currentColorRejected


_patch_pyqtgraph_gradient_editor()


from .scanning import (
    BaseRaster2DScan,
    BaseRaster3DScan,
    BaseRaster2DSlowScan,
    BaseRaster3DSlowScan,
    BaseRaster2DFrameSlowScan,
    BaseRaster2DSlowScanV2,
    BaseRaster3DSlowScanV2,
)
from .sequencer import Sequencer, SweepSequencer
from .controlling import PIDFeedbackControl, RangedOptimization
from .sweeping import Collector, Sweep1D, Sweep2D, Sweep3D, Sweep4D, Map2D
