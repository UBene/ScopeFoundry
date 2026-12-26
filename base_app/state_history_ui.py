import datetime
from functools import partial
from pathlib import Path

from qtpy import QtCore, QtGui, QtWidgets

from ScopeFoundry.base_app.state_history import StateHistoryManager


class StateHistoryUI:
    def __init__(self, app, history_dir: Path, manager=None):
        self.app = app
        self.manager = manager or StateHistoryManager(app, history_dir)
        self.history_dir = self.manager.store.history_dir
        self.history_menu = None
        self.undo_action = None
        self.redo_action = None
        self._snapshot_actions = []

    @property
    def history_dir(self) -> Path:
        return self.manager.store.history_dir

    @history_dir.setter
    def history_dir(self, history_dir: Path) -> None:
        self.manager.set_history_dir(history_dir)

    @property
    def max_entries(self) -> int:
        return self.manager.max_entries

    @max_entries.setter
    def max_entries(self, max_entries: int) -> None:
        self.manager.max_entries = max_entries

    def setup_menu(self, menu_registry) -> None:
        self.menu_registry = menu_registry
        self.history_menu = menu_registry.ensure_menu("history", "History")
        self.history_menu.setToolTipsVisible(True)
        self.history_menu.aboutToShow.connect(self.refresh_menu)

        self.undo_action = QtGui.QAction("Undo", self.app._presentation.dialog_parent())
        self.undo_action.setObjectName("undo_action")
        self.undo_action.setIcon(
            self._blue_icon(QtWidgets.QStyle.StandardPixmap.SP_ArrowBack)
        )
        self.undo_action.setShortcut("Ctrl+U")
        self.undo_action.triggered.connect(self.undo_latest)

        self.app.add_operation(
            "Undo",
            self.undo_latest,
            description="restores the previous state from the history",
            keyboard_shortcut="Ctrl+U",
        )

        self.redo_action = QtGui.QAction("Redo", self.app._presentation.dialog_parent())
        self.redo_action.setObjectName("redo_action")
        self.redo_action.setIcon(
            self._blue_icon(QtWidgets.QStyle.StandardPixmap.SP_ArrowForward)
        )
        self.redo_action.setShortcut("Ctrl+Y")
        self.redo_action.triggered.connect(self.redo_latest)

        self.app.add_operation(
            "Redo",
            self.redo_latest,
            description="re-applies the state that was undone",
            keyboard_shortcut="Ctrl+Y",
        )
        self.refresh_menu()

    def _blue_icon(self, standard_pixmap) -> QtGui.QIcon:
        background = self.app._presentation.dialog_parent().palette().color(QtGui.QPalette.ColorRole.Window)
        blue = "#0057B8" if background.lightness() > 127 else "#70BFFF"
        pixmap = self.app._presentation.dialog_parent().style().standardIcon(standard_pixmap).pixmap(32, 32)
        painter = QtGui.QPainter(pixmap)
        painter.setCompositionMode(
            QtGui.QPainter.CompositionMode.CompositionMode_SourceIn
        )
        painter.fillRect(pixmap.rect(), QtGui.QColor(blue))
        painter.end()
        return QtGui.QIcon(pixmap)

    def save_snapshot(self, reason: str):
        entry_dir = self.manager.save_snapshot(reason)
        self.refresh_menu()
        return entry_dir

    def restore_snapshot(
        self,
        entry_name: str,
        restore_window_positions: bool = False,
    ) -> None:
        self.manager.restore_snapshot(
            entry_name,
            restore_window_positions,
        )
        QtCore.QTimer.singleShot(0, self.refresh_menu)

    def undo_latest(self, checked: bool = False) -> None:
        self.manager.undo_latest(checked)
        QtCore.QTimer.singleShot(0, self.refresh_menu)

    def redo_latest(self, checked: bool = False) -> None:
        self.manager.redo_latest(checked)
        QtCore.QTimer.singleShot(0, self.refresh_menu)

    def trim_history_dir(self) -> None:
        self.manager.trim_history_dir()

    def refresh_menu(self) -> None:
        try:
            self.app._presentation.dialog_parent().objectName()
        except RuntimeError:
            return
        if self.history_menu is None:
            return

        try:
            existing_actions = list(self.history_menu.actions())
        except RuntimeError:
            self.history_menu = self.menu_registry.ensure_menu("history", "History")
            self.history_menu.setToolTipsVisible(True)
            self.history_menu.aboutToShow.connect(self.refresh_menu)
            existing_actions = []

        for action in self._snapshot_actions:
            if action in existing_actions:
                self.history_menu.removeAction(action)
        self._snapshot_actions = []

        entries = self.manager.entry_paths()
        current = self.manager.undo_index()

        self.undo_action.setEnabled(current > 0)
        self.redo_action.setEnabled(
            current >= 0 and current < len(entries) - 1
        )
        for action in (self.undo_action, self.redo_action):
            if action not in existing_actions:
                self.history_menu.addAction(action)
        if self.history_menu.actions() and self.history_menu.actions()[-1].isSeparator() is False:
            self.history_menu.addSeparator()

        for i, (_, entry_dir) in reversed(list(enumerate(entries))):
            action = self.history_menu.addAction(
                self._history_item_text(entry_dir)
            )
            self._snapshot_actions.append(action)
            action.setCheckable(True)
            action.setToolTip(
                "Current state"
                if i == current
                else "Restore settings and window layout of this snapshot"
            )
            action.setChecked(i == current)
            action.setData(entry_dir.name)
            action.triggered.connect(
                partial(
                    self._on_menu_entry_triggered,
                    entry_dir.name,
                )
            )

        if not entries:
            self.history_menu.addAction("No history yet").setEnabled(False)

    def _on_menu_entry_triggered(
        self,
        entry_name: str,
        checked: bool = False,
    ) -> None:
        self.restore_snapshot(
            entry_name,
            restore_window_positions=True,
        )

    def _history_item_text(self, entry_dir: Path) -> str:
        metadata = self.manager.store.read_metadata(entry_dir)
        timestamp = datetime.datetime.fromisoformat(
            metadata["timestamp"]
        )
        return f"{timestamp:%Y-%m-%d %H:%M:%S}  {metadata['reason']}"


StateHistory = StateHistoryUI
