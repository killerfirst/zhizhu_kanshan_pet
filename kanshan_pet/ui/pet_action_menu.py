"""Extensible popup menu for pet actions and future settings entry points."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, Qt, Signal
from PySide6.QtGui import QGuiApplication, QKeyEvent, QMouseEvent
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QVBoxLayout, QWidget


def _clamp(position: QPoint, area, size) -> QPoint:
    return QPoint(
        min(max(position.x(), area.left()), area.left() + max(0, area.width() - size.width())),
        min(max(position.y(), area.top()), area.top() + max(0, area.height() - size.height())),
    )


class PetActionMenu(QWidget):
    action_triggered = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.setObjectName("petActionMenu")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setStyleSheet(
            "QWidget#petActionMenu { background: #fffdf7; border: 1px solid #d7e3e5; "
            "border-radius: 12px; } QPushButton { border: 0; border-radius: 8px; "
            "padding: 9px 18px; text-align: left; color: #213647; } "
            "QPushButton:hover:enabled { background: #e8f4f5; } "
            "QPushButton:disabled { color: #9ba8ad; }"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(3)
        self.buttons: list[QPushButton] = []
        self._buttons_by_label: dict[str, QPushButton] = {}
        for heading, entries in (
            (
                "\u77e5\u8bc6\u8f85\u52a9",
                (
                    ("\u622a\u56fe\u8bc6\u522b", True),
                    ("查看当前回答", False),
                    ("\u622a\u56fe\u5386\u53f2", True),
                ),
            ),
            (
                "\u684c\u5ba0",
                (
                    ("\u8bbe\u7f6e", False),
                    ("\u684c\u5ba0\u88c5\u626e", False),
                    ("待机设置", True),
                ),
            ),
            ("", (("\u9000\u51fa", True),)),
        ):
            if heading:
                heading_label = QLabel(heading, self)
                heading_label.setObjectName("menuSectionHeading")
                layout.addWidget(heading_label)
            for label, enabled in entries:
                button = QPushButton(label, self)
                button.setEnabled(enabled)
                button.clicked.connect(lambda _checked=False, value=label: self._trigger(value))
                layout.addWidget(button)
                self.buttons.append(button)
                self._buttons_by_label[label] = button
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

    def _trigger(self, label: str) -> None:
        self.action_triggered.emit(label)
        self.close()
