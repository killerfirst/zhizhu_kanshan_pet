"""Small popup for the active outfit's idle choices."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QPushButton, QVBoxLayout, QWidget


class IdlePreferencePicker(QWidget):
    idle_variant_selected = Signal(int)
    idle_actions_toggled = Signal(bool)

    def __init__(self, parent: QWidget | None = None, *, embedded: bool = False) -> None:
        super().__init__(
            parent,
            Qt.WindowType.Widget
            if embedded
            else Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint,
        )
        self._embedded = embedded
        self.setObjectName("idlePreferencePicker")
        if not embedded:
            self.setFixedWidth(260)
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self._choices = QVBoxLayout()
        layout.addLayout(self._choices)
        self.actions_button = QPushButton("待机小动作", self)
        self.actions_button.setProperty("role", "option")
        self.actions_button.setCheckable(True)
        self.actions_button.clicked.connect(self._toggle_actions)
        layout.addWidget(self.actions_button)
        self._has_idle_actions = True
        self.buttons: dict[int, QPushButton] = {}

    def set_options(
        self,
        variant_count: int,
        selected_index: int,
        actions_enabled: bool,
        *,
        has_idle_actions: bool = True,
    ) -> None:
        while item := self._choices.takeAt(0):
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self.buttons.clear()
        for index in range(variant_count + 1):
            label = "基础待机" if index == 0 else f"待机变体 {index}"
            if index == selected_index:
                label += "（当前）"
            button = QPushButton(label, self)
            button.setProperty("role", "option")
            button.setEnabled(index != selected_index)
            button.clicked.connect(lambda _checked=False, value=index: self._choose(value))
            self._choices.addWidget(button)
            self.buttons[index] = button
        self._has_idle_actions = has_idle_actions
        self.actions_button.setChecked(actions_enabled)
        self._update_actions_label(actions_enabled)
        self.adjustSize()

    def _choose(self, index: int) -> None:
        if not self._embedded:
            self.close()
        self.idle_variant_selected.emit(index)

    def _toggle_actions(self, checked: bool) -> None:
        self._update_actions_label(checked)
        self.idle_actions_toggled.emit(checked)

    def _update_actions_label(self, checked: bool) -> None:
        label = "已开启" if checked else "已关闭"
        text = f"待机小动作：{label}"
        if not self._has_idle_actions:
            text += "\n当前装扮没有待机小动作"
        self.actions_button.setText(text)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if not self._embedded and event.key() == Qt.Key.Key_Escape:
            self.close()
            event.accept()
            return
        super().keyPressEvent(event)
