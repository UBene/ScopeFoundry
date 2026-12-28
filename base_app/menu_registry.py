from dataclasses import dataclass, field
import sys
from typing import Callable, Iterable, Optional

from qtpy import QtGui, QtWidgets

from ..helper_funcs import init_docs_path, itemize_launchers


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
        self.submenus = {}
        self.actions = {}
        self._action_callbacks = set()

    def ensure_menu_bar(self) -> QtWidgets.QMenuBar:
        ui = self.app._presentation.dialog_parent()
        menu_bar = getattr(ui, "menubar", None)
        if isinstance(menu_bar, QtWidgets.QMenuBar):
            menu_bar.setNativeMenuBar(False)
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
            resolved_title = self.menu_title(name)
            menu = QtWidgets.QMenu(resolved_title, menu_bar)
            menu.setObjectName(name)
            menu_bar.addMenu(menu)
            self.menus[name] = menu
        menu.setTitle(self.menu_title(name))
        return menu

    def ensure_submenu(
        self, parent_name: str, name: str, title: str
    ) -> QtWidgets.QMenu:
        submenu = self.submenus.get(name)
        if submenu is None:
            parent = self.ensure_menu(parent_name, self.menu_title(parent_name))
            submenu = QtWidgets.QMenu(title, parent)
            submenu.setObjectName(name)
            parent.addMenu(submenu)
            self.submenus[name] = submenu
        submenu.setTitle(title)
        return submenu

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
        menu_name: str | None,
        name: str,
        text: str,
        callback: Callable = None,
        shortcut: Optional[str] = None,
        checkable: bool = False,
        checked: bool = False,
    ) -> QtGui.QAction:
        action = self.actions.get(name)
        if action is None:
            action = QtGui.QAction(text, self.app._presentation.dialog_parent())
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
        if menu_name is not None:
            menu = self.ensure_menu(menu_name, self.menu_title(menu_name))
            menu.addAction(action)
        return action

    def add_submenu_action(
        self,
        parent_name: str,
        submenu_name: str,
        name: str,
        text: str,
        callback: Callable = None,
        shortcut: Optional[str] = None,
        checkable: bool = False,
        checked: bool = False,
    ) -> QtGui.QAction:
        submenu = self.ensure_submenu(
            parent_name,
            submenu_name,
            self.submenu_title(submenu_name),
        )
        action = self.actions.get(name)
        if action is None:
            action = QtGui.QAction(text, self.app._presentation.dialog_parent())
            action.setObjectName(name)
            self.actions[name] = action
        action.setText(text)
        action.setCheckable(checkable)
        action.setChecked(checked)
        if shortcut:
            action.setShortcut(shortcut)
        if callback is not None and name not in self._action_callbacks:
            action.triggered.connect(callback)
            self._action_callbacks.add(name)
        submenu.addAction(action)
        return action

    def add_submenu_separator(
        self, parent_name: str, submenu_name: str
    ) -> QtGui.QAction:
        submenu = self.ensure_submenu(
            parent_name,
            submenu_name,
            self.submenu_title(submenu_name),
        )
        return submenu.addSeparator()

    def add_separator(self, menu_name: str):
        menu = self.ensure_menu(menu_name, self.menu_title(menu_name))
        return menu.addSeparator()

    def setup_help_docs(self, docs_path, settings) -> None:
        init_docs_path(docs_path, settings)
        pairs = itemize_launchers(docs_path, self.app.launch_browser)
        if not pairs:
            return
        self.add_separator("help")
        for index, (name, callback) in enumerate(pairs):
            action_name = f"help_doc_{index}"
            self.add_action(
                "help",
                action_name,
                name,
                callback=lambda _checked=False, callback=callback: callback(),
            )

    @staticmethod
    def menu_title(name: str) -> str:
        return {
            "file": "ScopeFoundry",
            "help": "Help",
            "window": "View",
            "profiles": "Profiles",
            "history": "History",
        }.get(name, name.title())

    @staticmethod
    def submenu_title(name: str) -> str:
        return {
            "scopefoundry_tools": "ScopeFoundry Tools",
            "legacy": "Legacy",
        }.get(name, name.title())

    def remove_action(self, name: str) -> None:
        action = self.actions.pop(name, None)
        if action is None:
            return
        self._action_callbacks.discard(name)
        for menu in self.menus.values():
            menu.removeAction(action)
        action.deleteLater()
