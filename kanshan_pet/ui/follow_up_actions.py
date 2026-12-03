"""Compact, shared follow-up controls for both answer surfaces."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QGridLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from kanshan_pet.domain.conversation import DEEP_EXPLANATION_PROMPT


class FollowUpActions(QWidget):
    requested = Signal(str)
    cancel_requested = Signal()

    PRESETS = (
        ("看不懂", "我没看懂，请用更通俗、循序渐进的方式重新解释。"),
        ("深入解释", DEEP_EXPLANATION_PROMPT),
        ("举个例子", "请结合一个具体例子帮助我理解。"),
    )

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.hint = QLabel(self)
        self.hint.setProperty("role", "muted")
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)
        self.choices = QWidget(self)
        grid = QGridLayout(self.choices)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(4)
        self.preset_buttons = []
        for index, (label, prompt) in enumerate(self.PRESETS):
            button = QPushButton(label, self.choices)
            button.setToolTip(f"{prompt}\n点击即发送本截图的相关文字上下文，不发送图片。")
            button.clicked.connect(lambda _checked=False, text=prompt: self.requested.emit(text))
            grid.addWidget(button, index // 2, index % 2)
            self.preset_buttons.append(button)
        self.custom_button = QPushButton("继续追问", self.choices)
        self.custom_button.setProperty("role", "primary")
        self.custom_button.clicked.connect(lambda: self.requested.emit(""))
        grid.addWidget(self.custom_button, 1, 1)
        layout.addWidget(self.choices)
        self.cancel_button = QPushButton("取消追问", self)
        self.cancel_button.clicked.connect(self.cancel_requested)
        layout.addWidget(self.cancel_button)
        self.hide()

    def configure(self, available: bool, *, pending: bool = False, message: str = "") -> None:
        self.choices.setVisible(not pending and available)
        self.cancel_button.setVisible(pending)
        self.hint.setText(message or ("正在等待追问回答…" if pending else ""))
        self.hint.setVisible(bool(self.hint.text()))
        self.setVisible(available or pending or bool(message))
