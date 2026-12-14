from functools import partial
import os
from pathlib import Path
import re

from qtpy import QtWidgets, QtGui

from .logged_quantity import LoggedQuantity


class FileLQ(LoggedQuantity):
    """
    Specialized str type :class:`LoggedQuantity` that handles
    a filename (or directory) and associated file.
    """

    def __init__(
        self,
        name,
        default_dir=None,
        is_dir=False,
        file_filters=(),
        relative_to=None,
        **kwargs,
    ):

        initial = kwargs.pop("initial", None)
        if initial is None:
            initial = str(Path.cwd())

        self.relative_to = (
            Path(relative_to).expanduser().resolve()
            if relative_to is not None
            else None
        )
        if self.relative_to is not None:
            initial = self._to_relative_path(initial)

        LoggedQuantity.__init__(self, name, dtype=str, initial=initial, **kwargs)

        self.default_dir = default_dir
        self.is_dir = is_dir

        if isinstance(file_filters, str):
            file_filters = [file_filters]
        self.file_filters = file_filters

    def _to_relative_path(self, value):
        if value is None:
            return ""
        text = str(value)
        if not text:
            return ""
        path = Path(text).expanduser()
        if path.is_absolute():
            try:
                return Path(os.path.relpath(path.resolve(), self.relative_to)).as_posix()
            except ValueError:
                return path.as_posix()
        return Path(os.path.normpath(text)).as_posix()

    def resolve_path(self, value=None):
        path = Path(str(self.val if value is None else value)).expanduser()
        if path.is_absolute():
            return path.resolve()
        if self.relative_to is None:
            return path.resolve()
        return (self.relative_to / path).resolve()

    def set_relative_to(self, relative_to):
        resolved = self.resolve_path()
        self.relative_to = Path(relative_to).expanduser().resolve()
        self.update_value(
            str(resolved),
            update_hardware=False,
            send_signal=True,
        )

    def update_value(
        self,
        new_val=None,
        update_hardware=True,
        send_signal=True,
        reread_hardware=None,
        _from_ui=False,
    ):
        if new_val is None and hasattr(self.sender(), "text"):
            new_val = self.sender().text()
        if self.relative_to is not None and new_val is not None:
            new_val = self._to_relative_path(new_val)
        return super().update_value(
            new_val=new_val,
            update_hardware=update_hardware,
            send_signal=send_signal,
            reread_hardware=reread_hardware,
            _from_ui=_from_ui,
        )

    def connect_to_browse_widgets(
        self, lineEdit: QtWidgets.QLineEdit, pushButton: QtWidgets.QPushButton
    ):
        self.connect_to_widget(lineEdit)

        lineEdit.setAcceptDrops(True)
        lineEdit.dragEnterEvent = self.on_drag_enter
        lineEdit.dropEvent = partial(self.on_drop, widget=lineEdit)

        pushButton.clicked.connect(self.file_browser)

    def file_browser(self):
        if self.relative_to is not None:
            path = self.resolve_path()
        else:
            path = Path(self.default_dir) if self.default_dir else Path(self.val)
        if not path.exists():
            path = Path.cwd()

        directory = str(path) if path.is_dir() else str(path.parent)

        if self.is_dir:
            fname = QtWidgets.QFileDialog.getExistingDirectory(directory=directory)
        else:
            fname, _ = QtWidgets.QFileDialog.getOpenFileName(
                parent=None,
                caption=f"Open File for {self.name}",
                dir=directory,
                filter=";;".join([*self.file_filters, "All Files (*)"]),
            )
        self.log.debug(repr(fname))
        if fname:
            self.update_value(fname)

    def new_default_widget(self):
        line_edit = QtWidgets.QLineEdit()
        btn = QtWidgets.QPushButton("...")
        btn.setMaximumWidth(30)
        self.connect_to_browse_widgets(line_edit, btn)
        widget = QtWidgets.QWidget()
        layout = QtWidgets.QHBoxLayout(widget)
        layout.setSpacing(0)
        layout.addWidget(line_edit)
        layout.addWidget(btn)
        return widget

    def on_drag_enter(self, event: QtGui.QDragEnterEvent):
        if event.mimeData().hasUrls():
            fname = Path([u.toLocalFile() for u in event.mimeData().urls()][0])
            valid_suffixes = re.findall(r"\*\.(\w+)", ";;".join([*self.file_filters]))
            if not self.file_filters or fname.suffix[1:] in valid_suffixes:
                event.accept()
                return

        event.ignore()

    def on_drop(self, event: QtGui.QDropEvent, widget: QtWidgets.QLineEdit):
        fname = Path([u.toLocalFile() for u in event.mimeData().urls()][0])
        widget.setText(str(fname))
        widget.editingFinished.emit()
