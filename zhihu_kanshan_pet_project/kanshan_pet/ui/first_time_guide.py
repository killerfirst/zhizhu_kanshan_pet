"""Small, explicit introduction to user-initiated screenshot questions."""

from PySide6.QtCore import QRect, Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget


class FirstTimeGuide(QWidget):
    capture_requested = Signal()
    dismiss_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(
            parent,
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setObjectName("firstTimeGuide")
        self.setStyleSheet(
            "#firstTimeGuide { background: #fffaf1; border: 1px solid #d8c9b4; "
            "border-radius: 10px; color: #283a44; }"
            "QLabel { color: #283a44; } QPushButton { padding: 6px 10px; }"
        )
        layout = QVBoxLayout(self)
        self.message = QLabel("右键看山 → 截图识别 → 选区、检查文字、确认提问")
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        buttons = QHBoxLayout()
        self.capture_button = QPushButton("开始截图")
        self.dismiss_button = QPushButton("知道了")
        self.capture_button.clicked.connect(self.capture_requested)
        self.dismiss_button.clicked.connect(self.dismiss_requested)
        buttons.addWidget(self.capture_button)
        buttons.addWidget(self.dismiss_button)
        layout.addLayout(buttons)
        self.setFixedWidth(300)

    def show_at(self, pet_rect: QRect, available: QRect) -> None:
        self.setFixedWidth(min(300, available.width()))
        self.adjustSize()
        size = self.size()
        x = pet_rect.center().x() - size.width() // 2
        y = pet_rect.top() - size.height() - 12
        if y < available.top():
            y = pet_rect.bottom() + 12
        x = max(available.left(), min(x, available.right() - size.width() + 1))
        y = max(available.top(), min(y, available.bottom() - size.height() + 1))
        self.move(x, y)
        self.show()
