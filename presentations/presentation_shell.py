import re
from abc import ABC, abstractmethod

from qtpy import QtCore, QtGui, QtWidgets


class PresentationShell(ABC):
    """Presentation-neutral interface for the application-wide Qt shell."""

    @staticmethod
    def _status_bar_action_definition(message: str):
        match = re.search(r"-->\s*(.+?)\s*$", message)
        return match.group(1).strip() if match else None

    @staticmethod
    def available_screen_geometry(widget) -> QtCore.QRect:
        screen = widget.screen() if hasattr(widget, "screen") else None
        if screen is None:
            qtapp = QtWidgets.QApplication.instance()
            screen = qtapp.primaryScreen() if qtapp is not None else None
        if screen is None:
            return QtCore.QRect(0, 0, 1920, 1080)
        return screen.availableGeometry()

    @staticmethod
    def constrained_geometry(widget, geometry):
        x, y, width, height = (int(value) for value in geometry)
        available = PresentationShell.available_screen_geometry(widget)
        width = max(1, min(width, available.width()))
        height = max(1, min(height, available.height()))
        x = min(
            max(x, available.left()),
            max(available.left(), available.right() - width + 1),
        )
        y = min(
            max(y, available.top()),
            max(available.top(), available.bottom() - height + 1),
        )
        return x, y, width, height

    @staticmethod
    def constrain_fullscreen_to_screen(widget) -> None:
        available = PresentationShell.available_screen_geometry(widget)
        if widget.geometry() != available:
            widget.setGeometry(available)

    @abstractmethod
    def setup_ui(self) -> None:
        pass

    @abstractmethod
    def teardown_ui(self) -> None:
        pass

    @abstractmethod
    def setup_main_window(self) -> None:
        pass

    @abstractmethod
    def initialize_ui(self) -> None:
        pass

    @abstractmethod
    def teardown_resources(self) -> None:
        pass

    @abstractmethod
    def dialog_parent(self):
        pass

    @abstractmethod
    def named_widget(self, name: str):
        pass

    @abstractmethod
    def show(self) -> None:
        pass

    @abstractmethod
    def activate(self) -> None:
        pass

    @abstractmethod
    def set_icon(self, icon) -> None:
        pass

    @abstractmethod
    def set_title(self, title: str) -> None:
        pass

    @abstractmethod
    def setup_console(self, kernel=None):
        pass

    @abstractmethod
    def setup_dark_mode(self, dark_mode=None) -> None:
        pass


class RichTextStatusBarButton(QtWidgets.QPushButton):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._rich_text = ""

    def set_rich_text(self, rich_text: str) -> None:
        self._rich_text = rich_text
        document = QtGui.QTextDocument()
        document.setHtml(rich_text)
        self.setText(document.toPlainText())
        self.update()

    def paintEvent(self, event) -> None:
        if not self._rich_text:
            super().paintEvent(event)
            return

        option = QtWidgets.QStyleOptionButton()
        self.initStyleOption(option)
        option.text = ""

        painter = QtWidgets.QStylePainter(self)
        painter.drawControl(QtWidgets.QStyle.ControlElement.CE_PushButton, option)

        document = QtGui.QTextDocument()
        document.setHtml(self._rich_text)
        rect = self.contentsRect().adjusted(4, 0, -4, 0)
        document.setTextWidth(max(1, rect.width()))
        painter.save()
        document_height = document.size().height()
        vertical_offset = max(0, (rect.height() - document_height) / 2)
        painter.translate(rect.left(), rect.top() + vertical_offset)
        document.drawContents(painter)
        painter.restore()


class ScreenConstraintFilter(QtCore.QObject):
    def eventFilter(self, obj, event):
        if (
            event.type()
            in (
                QtCore.QEvent.Type.Resize,
                QtCore.QEvent.Type.Move,
                QtCore.QEvent.Type.Show,
                QtCore.QEvent.Type.WindowStateChange,
            )
            and obj.isFullScreen()
        ):
            PresentationShell.constrain_fullscreen_to_screen(obj)
        return False
