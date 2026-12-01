"""Small popup for choosing a validated local GIF outfit."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QPushButton, QVBoxLayout, QWidget

from .outfit_catalog_loader import OutfitChoice


class OutfitPicker(QWidget):
    outfit_selected = Signal(str)

    def __init__(self, parent: QWidget | None = None, *, embedded: bool = False) -> None:
        super().__init__(
            parent,
            Qt.WindowType.Widget
            if embedded
            else Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint,
        )
        self._embedded = embedded
        self.setObjectName("outfitPicker")
        if not embedded:
            self.setFixedWidth(320)
        self._layout = QVBoxLayout(self)
        self._layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.buttons: dict[str, QPushButton] = {}
        self._choices: tuple[OutfitChoice, ...] = ()

    def set_outfits(self, choices: tuple[OutfitChoice, ...], active_id: str) -> None:
        if choices != self._choices:
            while item := self._layout.takeAt(0):
                widget = item.widget()
                if widget is not None:
                    widget.deleteLater()
            self.buttons.clear()
            self._choices = choices
            for choice in choices:
                button = QPushButton(self)
                button.setProperty("role", "option")
                button.setToolTip(choice.reason)
                button.clicked.connect(
                    lambda _checked=False, outfit_id=choice.outfit_id: self._choose(outfit_id)
                )
                self._layout.addWidget(button)
                self.buttons[choice.outfit_id] = button
        for choice in choices:
            is_current = choice.outfit_id == active_id
            suffix = "（当前）" if is_current else "（不可用）" if not choice.available else ""
            button = self.buttons[choice.outfit_id]
            button.setText(choice.display_name + suffix)
            button.setEnabled(choice.available and not is_current)
        if not self._embedded:
            self.adjustSize()

    def _choose(self, outfit_id: str) -> None:
        if not self._embedded:
            self.close()
        self.outfit_selected.emit(outfit_id)
