"""Screenshot and main-window entry points attached to the desktop pet."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QIcon,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QApplication, QPushButton, QVBoxLayout, QWidget

from .desktop_theme import EDGE, GOLD, INK, PAPER, WIDGET_STYLE, pixel_outline


def _clamp(position: QPoint, area, size) -> QPoint:
    return QPoint(
        min(max(position.x(), area.left()), area.left() + max(0, area.width() - size.width())),
        min(max(position.y(), area.top()), area.top() + max(0, area.height() - size.height())),
    )


def _action_icon(label: str) -> QIcon:
    icon = QPixmap(32, 32)
    icon.setDevicePixelRatio(2)
    icon.fill(Qt.GlobalColor.transparent)
    painter = QPainter(icon)
    painter.setPen(QPen(QColor(INK), 1.5))
    if label == "截图识别":
        for x, y, dx, dy in ((2, 2, 1, 1), (14, 2, -1, 1), (2, 14, 1, -1), (14, 14, -1, -1)):
            painter.drawLine(x, y, x + 3 * dx, y)
            painter.drawLine(x, y, x, y + 3 * dy)
    elif label == "打开主窗口":
        painter.drawRect(1, 2, 14, 12)
        painter.drawLine(1, 6, 15, 6)
    else:
        painter.setBrush(QColor(GOLD))
        painter.drawRect(2, 2, 12, 13)
        for y in (6, 9, 12):
            painter.drawLine(5, y, 11, y)
    painter.end()
    return QIcon(icon)


class PetActionMenu(QWidget):
    action_triggered = Signal(str)

    def __init__(self, parent: QWidget | None = None, *, notes_available: bool = False) -> None:
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.setObjectName("petActionMenu")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(WIDGET_STYLE)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(3)
        self._buttons_by_label = {}
        labels = ["截图识别", "打开主窗口"]
        if notes_available:
            labels.append("知识笔记")
        for label in labels:
            button = QPushButton(_action_icon(label), label, self)
            button.setIconSize(QSize(16, 16))
            button.setProperty("role", "popupAction")
            button.setMinimumWidth(132)
            button.clicked.connect(lambda _checked=False, action=label: self._trigger(action))
            layout.addWidget(button)
            self._buttons_by_label[label] = button
        self.buttons = list(self._buttons_by_label.values())
        self.adjustSize()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setPen(QPen(QColor(EDGE), 2))
        painter.setBrush(QColor(PAPER))
        painter.drawPolygon(pixel_outline(self.rect().adjusted(2, 2, -2, -2), step=4))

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
