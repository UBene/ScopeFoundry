from typing import Protocol, Union

from qtpy import QtCore, QtWidgets

from ScopeFoundry.dynamical_widgets.tools import Tools
from ScopeFoundry.logged_quantity.collection import (
    LQCollection,
    LQCollectionWidgetsManager,
)
from ScopeFoundry.operations import Operations, OperationWidgetsManager


class Widgetable(Protocol):

    name: str
    settings: LQCollection
    operations: Operations


def new_widget(
    obj: Union[Widgetable, Operations, LQCollection],
    title: str = None,
    include=None,
    exclude=None,
    style="scroll_form",
) -> Union[QtWidgets.QScrollArea, QtWidgets.QWidget]:
    """returns a widget that represents objects with their settings and operations"""
    assert style in ("form", "hbox", "scroll_form")

    if title:
        widget = QtWidgets.QGroupBox()
        widget.setTitle(title)
    else:
        widget = QtWidgets.QWidget()

    if style in ("form", "scroll_form"):
        layout = QtWidgets.QFormLayout()

    elif style == "hbox":
        layout = QtWidgets.QHBoxLayout()

    if hasattr(obj, "settings") and hasattr(obj, "operations"):
        vlayout = QtWidgets.QVBoxLayout(widget)
        vlayout.addLayout(layout)
        managers = add_to_layout(
            obj.settings, layout, include, exclude, register=False
        )
        managers += add_to_layout(
            obj.operations, vlayout, include, exclude, register=False
        )
    else:
        widget.setLayout(layout)
        managers = add_to_layout(obj, layout, include, exclude, register=False)

    if style == "scroll_form":
        scroll_area = QtWidgets.QScrollArea()
        scroll_area.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOn)
        scroll_area.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        scroll_area.setWidgetResizable(True)
        scroll_area.setWidget(widget)
        from .widget_presenters import register_widget_view
        register_widget_view(obj, scroll_area, managers, delete_root=True)
        return scroll_area

    from .widget_presenters import register_widget_view
    register_widget_view(obj, widget, managers, delete_root=True)
    return widget


def add_to_layout(
    obj: Union[Widgetable, Operations, LQCollection],
    layout: Union[
        QtWidgets.QFormLayout,
        QtWidgets.QHBoxLayout,
        QtWidgets.QVBoxLayout,
        QtWidgets.QGridLayout,
    ],
    include=None,
    exclude=None,
    register=True,
):
    """dynamically adds widgets to a given layout."""

    tools = Tools(layout, include, exclude)
    managers = []

    if isinstance(obj, LQCollection):
        managers.append(LQCollectionWidgetsManager(obj, tools))
    elif isinstance(obj, Operations):
        managers.append(OperationWidgetsManager(obj, tools))
    else:
        managers.append(LQCollectionWidgetsManager(obj.settings, tools))
        managers.append(OperationWidgetsManager(obj.operations, tools))

    if register:
        from .widget_presenters import register_widget_view
        root_widget = layout.parentWidget()
        register_widget_view(obj, root_widget, managers, delete_root=False)
    return managers
