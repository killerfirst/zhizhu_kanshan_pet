"""Show the complete text payload before a knowledge request."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QPlainTextEdit,
    QVBoxLayout,
)

from .desktop_theme import WIDGET_STYLE


class TextReview(QDialog):
    def __init__(self, parent, title: str, send_label: str) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setStyleSheet(WIDGET_STYLE)
        self.resize(600, 430)
        self.layout_box = QVBoxLayout(self)
        self.hint = QLabel("以下文本将通过问答服务发送给知乎，截图原图留在本机。", self)
        self.hint.setWordWrap(True)
        self.layout_box.addWidget(self.hint)
        self.preview = QPlainTextEdit(self)
        self.preview.setReadOnly(True)
        self.preview.setAccessibleName("将要发送的文本")
        self.layout_box.addWidget(self.preview, 1)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, self
        )
        self.send = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.send.setText(send_label)
        self.send.setProperty("role", "primary")
        self.send.setAutoDefault(False)
        self.send.setDefault(False)
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.layout_box.addWidget(buttons)
