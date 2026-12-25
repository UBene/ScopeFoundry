from dataclasses import dataclass, field
from typing import Callable, Iterable, Optional

from qtpy import QtGui, QtWidgets


@dataclass
class MenuAction:
    name: str
    text: str
    callback: Callable = None
    shortcut: Optional[str] = None
    checkable: bool = False
    checked: bool = False
    visible: bool = True


@dataclass
class MenuSpec:
    name: str
    title: str
    actions: list = field(default_factory=list)


class MenuRegistry:
    """Create and update Application and Presentation menu actions."""

    def __init__(self, app):
        self.app = app
        self.menus = {}
        self.actions = {}
        self._action_callbacks = set()

    def ensure_menu_bar(self) -> QtWidgets.QMenuBar:
        ui = self.app.ui
        menu_bar = getattr(ui, "menubar", None)
        if isinstance(menu_bar, QtWidgets.QMenuBar):
            return menu_bar
        menu_bar = QtWidgets.QMenuBar(ui)
        menu_bar.setObjectName("menubar")
        menu_bar.setNativeMenuBar(False)
        ui.setMenuBar(menu_bar)
        ui.menubar = menu_bar
        return menu_bar

    def ensure_menu(self, name: str, title: str) -> QtWidgets.QMenu:
        menu_bar = self.ensure_menu_bar()
        menu = self.menus.get(name)
        if menu is None:
            menu = QtWidgets.QMenu(title, menu_bar)
            menu.setObjectName(name)
            menu_bar.addMenu(menu)
            self.menus[name] = menu
        menu.setTitle(title)
        return menu

    def clear_menu(self, name: str) -> None:
        menu = self.menus.get(name)
        if menu is None:
            return
        for action in list(menu.actions()):
            menu.removeAction(action)
            if action in self.actions.values():
                continue
            action.deleteLater()

    def add_action(
        self,
        menu_name: str,
        name: str,
        text: str,
        callback: Callable = None,
        shortcut: Optional[str] = None,
        checkable: bool = False,
        checked: bool = False,
    ) -> QtGui.QAction:
        menu = self.ensure_menu(menu_name, self.menu_title(menu_name))
        action = self.actions.get(name)
        if action is None:
            action = QtGui.QAction(text, self.app.ui)
            action.setObjectName(name)
            self.actions[name] = action
        action.setText(text)
        action.setCheckable(checkable)
        action.setChecked(checked)
        if shortcut:
            action.setShortcut(shortcut)
        if callback is not None:
            if name not in self._action_callbacks:
                action.triggered.connect(callback)
                self._action_callbacks.add(name)
        menu.addAction(action)
        return action

    def add_separator(self, menu_name: str):
        menu = self.ensure_menu(menu_name, self.menu_title(menu_name))
        return menu.addSeparator()

    @staticmethod
    def menu_title(name: str) -> str:
        return {
            "file": "File",
            "advanced": "Advanced",
            "help": "Help",
            "window": "Window",
            "profiles": "Profiles",
            "history": "History",
        }.get(name, name.title())

    def remove_action(self, name: str) -> None:
        action = self.actions.pop(name, None)
        if action is None:
            return
        self._action_callbacks.discard(name)
        for menu in self.menus.values():
            menu.removeAction(action)
        action.deleteLater()
