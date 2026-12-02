"""Screenshot and main-window entry points attached to the desktop pet."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, Qt, Signal
from PySide6.QtGui import QGuiApplication, QKeyEvent, QMouseEvent
from PySide6.QtWidgets import QApplication, QPushButton, QVBoxLayout, QWidget

from .desktop_theme import WIDGET_STYLE


def _clamp(position: QPoint, area, size) -> QPoint:
    return QPoint(
        min(max(position.x(), area.left()), area.left() + max(0, area.width() - size.width())),
        min(max(position.y(), area.top()), area.top() + max(0, area.height() - size.height())),
    )


class PetActionMenu(QWidget):
    action_triggered = Signal(str)

    def __init__(self, parent: QWidget | None = None, *, notes_available: bool = False) -> None:
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.setObjectName("petActionMenu")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setStyleSheet(WIDGET_STYLE + "QWidget#petActionMenu { background: #f8f7f2; }")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(3)
        self._buttons_by_label = {}
        labels = ["截图识别", "打开主窗口"]
        if notes_available:
            labels.append("知识笔记")
        for label in labels:
            button = QPushButton(label, self)
            button.clicked.connect(lambda _checked=False, action=label: self._trigger(action))
            layout.addWidget(button)
            self._buttons_by_label[label] = button
        self.buttons = list(self._buttons_by_label.values())
        self.adjustSize()

    def popup_at(self, global_position: QPoint) -> None:
        screen = QGuiApplication.screenAt(global_position) or QGuiApplication.primaryScreen()
        self.adjustSize()
        position = global_position
        if screen is not None:
            position = _clamp(global_position, screen.availableGeometry(), self.size())
        self.move(position)
        application = QApplication.instance()
        if application is not None:
            application.installEventFilter(self)
        self.show()
        self.setFocus(Qt.FocusReason.PopupFocusReason)

    def set_action_enabled(self, label: str, enabled: bool) -> None:
        self._buttons_by_label[label].setEnabled(enabled)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.close()
            event.accept()
            return
        super().keyPressEvent(event)

    def eventFilter(self, watched, event) -> bool:
        if (
            self.isVisible()
            and event.type() == QEvent.Type.MouseButtonPress
            and isinstance(event, QMouseEvent)
            and not self.geometry().contains(event.globalPosition().toPoint())
        ):
            self.close()
        return super().eventFilter(watched, event)

    def hideEvent(self, event) -> None:
        application = QApplication.instance()
        if application is not None:
            application.removeEventFilter(self)
        super().hideEvent(event)

    def _trigger(self, action: str) -> None:
        self.close()
        self.action_triggered.emit(action)
