"""Small popup for choosing a validated local GIF outfit."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QPushButton, QVBoxLayout, QWidget

from .outfit_catalog_loader import OutfitChoice


class OutfitPicker(QWidget):
    outfit_selected = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.setObjectName("outfitPicker")
        self.setFixedWidth(320)
        self.setStyleSheet(
            "QWidget#outfitPicker { background: #fffdf7; border: 1px solid #d7e3e5; "
            "border-radius: 12px; } QPushButton { border: 0; padding: 9px 18px; "
            "text-align: left; color: #213647; }"
        )
        self._layout = QVBoxLayout(self)
        self.buttons: dict[str, QPushButton] = {}

    def set_outfits(self, choices: tuple[OutfitChoice, ...], active_id: str) -> None:
        while item := self._layout.takeAt(0):
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self.buttons.clear()
        for choice in choices:
            is_current = choice.outfit_id == active_id
            suffix = "（当前）" if is_current else "（不可用）" if not choice.available else ""
            button = QPushButton(choice.display_name + suffix, self)
            if choice.reason:
                button.setToolTip(choice.reason)
            button.setEnabled(choice.available and not is_current)
            button.clicked.connect(
                lambda _checked=False, outfit_id=choice.outfit_id: self._choose(outfit_id)
            )
            self._layout.addWidget(button)
            self.buttons[choice.outfit_id] = button
        self.adjustSize()

    def _choose(self, outfit_id: str) -> None:
        self.close()
        self.outfit_selected.emit(outfit_id)
