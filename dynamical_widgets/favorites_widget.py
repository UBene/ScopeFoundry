from functools import partial
import json
from typing import Dict

from qtpy import QtWidgets


def new_favorites_widget(app):
    """Create a new FavoritesWidget instance."""
    return FavoritesWidget(app)


class FavoritesWidget:
    """A widget to display and manage favorite objects with their settings and operations."""

    def __init__(self, app):
        self.app = app
        self._lq_paths = []
        self._operations = []
        self._lq_paths_list = []
        self._lq_path_groups = {}
        self._profile_names = []

        self.main_widget = QtWidgets.QWidget()

        self._widgets: Dict[str, QtWidgets.QWidget] = {}
        self.layout = QtWidgets.QVBoxLayout(self.main_widget)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(2)

        self.scroll_area = QtWidgets.QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setWidget(self.main_widget)
        self.scroll_area.setMinimumWidth(0)
        self.scroll_area.setContentsMargins(0, 0, 0, 0)
        self.scroll_area.setSizePolicy(
            QtWidgets.QSizePolicy.Ignored,
            QtWidgets.QSizePolicy.Preferred,
        )
        self.main_widget.setMinimumWidth(0)
        self.main_widget.setMaximumWidth(16777215)
        self.main_widget.setSizePolicy(
            QtWidgets.QSizePolicy.Ignored,
            QtWidgets.QSizePolicy.Preferred,
        )

    def refresh_widgets(self):
        while self.layout.count():
            child = self.layout.takeAt(0)

        for name in sorted(self._widgets.keys()):
            widget = self._widgets[name]
            widget.setMinimumWidth(0)
            widget.setMaximumWidth(16777215)
            widget.setSizePolicy(
                QtWidgets.QSizePolicy.Ignored,
                QtWidgets.QSizePolicy.Preferred,
            )
            self.layout.addWidget(widget)

        self.layout.addSpacerItem(
            QtWidgets.QSpacerItem(
                0, 0, QtWidgets.QSizePolicy.Maximum, QtWidgets.QSizePolicy.Maximum
            )
        )

        self.scroll_area.setVisible(self.has_items())
        scroll_area = self.app._presentation.named_widget(
            "quickaccess_scrollArea"
        )
        if scroll_area is not None:
            scroll_area.setVisible(
                self.has_items() or self.app.quickbar is not None
            )
        self.layout.addStretch()

    def add_lq_paths(self, lq_paths: list):
        for lq_path in lq_paths:
            self.add_lq_path(lq_path, False)
        self.refresh_widgets()

    def add_operation_paths(self, operation_paths: list):
        for path in operation_paths:
            if path in self._operations:
                continue
            self._widgets[path] = self.new_operation_widget(path)
            self._operations.append(path)
        self.refresh_widgets()

    def add_lq_paths_lists(self, lq_paths_lists: list):
        for paths in lq_paths_lists:
            label_text = paths[0]
            if label_text in self._lq_paths_list:
                continue
            self._widgets[label_text] = self.new_lq_paths_list(paths)
            self._lq_paths_list.append(label_text)
            self._lq_path_groups[label_text] = list(paths)
        self.refresh_widgets()

    def add_lq_path(self, lq_path: str, refresh: bool = True):
        if lq_path in self._widgets:
            self._widgets[lq_path].setVisible(True)
        else:
            self._lq_paths.append(lq_path)
            self._widgets[lq_path] = self.new_lq_widget(lq_path)

        if refresh:
            self.refresh_widgets()

    def remove_lq_path(self, lq_path: str):
        if lq_path in self._lq_paths:
            self._lq_paths.remove(lq_path)
            widget = self._widgets.pop(lq_path, None)
            widget.setVisible(False)
        self.refresh_widgets()

    def remove_lq_paths_list(self, label_text: str):
        if not label_text in self._lq_paths_list:
            return
        widget = self._widgets.pop(label_text, None)
        widget.setVisible(False)
        self._lq_paths_list.remove(label_text)
        self._lq_path_groups.pop(label_text, None)
        self.refresh_widgets()

    def refresh_component(self, component_path):
        """Rebind favorites referring to a replaced component."""
        prefix = component_path.rstrip("/") + "/"
        targets = [
            (path, self.new_lq_widget, path)
            for path in self._lq_paths if path.startswith(prefix)
        ]
        targets.extend(
            (path, self.new_operation_widget, path)
            for path in self._operations if path.startswith(prefix)
        )
        targets.extend(
            (label, self.new_lq_paths_list, paths)
            for label, paths in self._lq_path_groups.items()
            if any(path.startswith(prefix) for path in paths[1:])
        )
        problems = []
        for key, factory, argument in targets:
            old = self._widgets[key]
            try:
                new = factory(argument)
            except Exception as error:
                old.setEnabled(False)
                problems.append(f"favorite {key}: {error}")
                continue
            old.setParent(None)
            old.deleteLater()
            self._widgets[key] = new
        if targets:
            self.refresh_widgets()
        return problems

    def remove_operation(self, operation_path: str):
        if not operation_path in self._operations:
            return
        widget = self._widgets.pop(operation_path, None)
        widget.setVisible(False)
        self._operations.remove(operation_path)
        self.refresh_widgets()

    def has_items(self):
        return (
            bool(self._operations)
            or bool(self._lq_paths)
            or bool(self._lq_paths_list)
            or bool(self._profile_names)
        )

    @staticmethod
    def _make_responsive(widget):
        widget.setMinimumWidth(0)
        widget.setMaximumWidth(16777215)
        widget.setSizePolicy(
            QtWidgets.QSizePolicy.Ignored,
            QtWidgets.QSizePolicy.Preferred,
        )
        return widget

    def refresh_profile_favorites(self, profile_names):
        for profile_name in list(self._profile_names):
            if profile_name not in profile_names:
                self.remove_profile(profile_name)

        for profile_name in profile_names:
            if profile_name in self._profile_names:
                continue
            self._profile_names.append(profile_name)
            key = f"profile:{profile_name}"
            self._widgets[key] = self.new_profile_widget(profile_name)

        self.refresh_widgets()

    def remove_profile(self, profile_name):
        if profile_name not in self._profile_names:
            return
        self._profile_names.remove(profile_name)
        widget = self._widgets.pop(f"profile:{profile_name}", None)
        if widget is not None:
            widget.setVisible(False)
            widget.deleteLater()
        self.refresh_widgets()

    @property
    def profile_names(self):
        return list(self._profile_names)

    def new_profile_widget(self, profile_name):
        button = QtWidgets.QPushButton(profile_name)
        button.setToolTip(f"Load profile '{profile_name}'")
        button.clicked.connect(
            partial(self.app.profile_ui.load_profile, profile_name)
        )
        widget = QtWidgets.QWidget()
        layout = QtWidgets.QHBoxLayout(widget)
        layout.setContentsMargins(2, 1, 2, 1)
        layout.setSpacing(4)

        label = QtWidgets.QLabel("Profile")
        label.setStyleSheet("font-style: italic;")
        layout.addWidget(label)
        layout.addWidget(self._make_responsive(button), 1)
        return widget

    def new_remove_btn(self, lq_path):
        btn = QtWidgets.QPushButton()
        btn.setMaximumWidth(24)
        btn.setToolTip("Remove from favorites")
        btn.setIcon(
            self.app.qtapp.style().standardIcon(QtWidgets.QStyle.SP_TabCloseButton)
        )
        return btn

    def new_lq_widget(self, lq_path: str):
        btn = self.new_remove_btn(lq_path)
        btn.clicked.connect(partial(self.remove_lq_path, lq_path))

        widget = QtWidgets.QWidget()
        layout = QtWidgets.QHBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        layout.addWidget(btn)
        text = "<i>{}</i> <b>{}</b>".format(
            *lq_path.lstrip("mm/").lstrip("hw/").split("/")
        )
        label = QtWidgets.QLabel(text)
        label.setWordWrap(True)
        # label.setStyleSheet("font-weight: bold;")

        layout.addWidget(label, 1)
        lq_widget = self.app.get_lq(lq_path).new_default_widget()
        layout.addWidget(self._make_responsive(lq_widget), 2)
        return widget

    def new_lq_paths_list(self, paths_list: list):
        btn = self.new_remove_btn(paths_list[1])
        label_text = paths_list[0]
        btn.clicked.connect(partial(self.remove_lq_paths_list, label_text))

        widget = QtWidgets.QWidget()
        layout = QtWidgets.QHBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        layout.addWidget(btn)
        layout.addWidget(QtWidgets.QLabel(label_text))
        for element in paths_list[1:]:
            lq_widget = self.app.get_lq(element).new_default_widget()
            layout.addWidget(self._make_responsive(lq_widget), 1)
        return widget

    def new_operation_widget(self, operation_path: str):
        btn = self.new_remove_btn(operation_path)
        btn.clicked.connect(partial(self.remove_operation, operation_path))

        widget = QtWidgets.QWidget()
        layout = QtWidgets.QHBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        layout.addWidget(btn)
        operation_button = self.app.get_operation(operation_path).new_button()
        layout.addWidget(self._make_responsive(operation_button), 1)
        return widget

    def load(self, fname: str):
        # UNTESTED METHOD
        with open(fname, "r") as fp:
            content = json.load(fp)
            self.add_lq_paths_lists(content.get("lq_paths_lists", []))
            self.add_operation_paths(content.get("operations", []))
            self.add_lq_paths(content.get("lq_paths", []))

    def save(self, fname: str):
        # UNTESTED METHOD
        with open(fname, "w") as fp:
            json.dump(
                {
                    "lq_paths_list": self._lq_paths_list,
                    "lq_paths": self._lq_paths,
                    "operations": self._operations,
                },
                fp,
            )
