"""A reusable, screenshot-scoped conversation reader and composer."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from kanshan_pet.domain.conversation import MAX_FOLLOW_UP_LENGTH
from kanshan_pet.domain.history import QuestionTurn

from .chat_transcript import ChatTranscript
from .desktop_theme import WIDGET_STYLE, PixelButton, style_native_caption
from .follow_up_actions import FollowUpActions


class FollowUpDialog(QDialog):
    send_requested = Signal(str)
    cancel_requested = Signal()

    def __init__(self, parent, task_id, preview_payload, pet_avatar: QPixmap) -> None:
        super().__init__(parent)
        self.task_id = task_id
        self._preview_payload = preview_payload
        self._rendered_count = 0
        self._rendered_pending = ""
        self._pending = False
        self._can_send = False
        self._submitted = ""
        self._submitted_count = 0
        self._turn_count = 0
        self._message = ""
        self.setWindowTitle("看山 · 继续追问")
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.setStyleSheet(WIDGET_STYLE)
        screen = parent.screen() if parent is not None else self.screen()
        available = screen.availableGeometry().adjusted(8, 32, -8, -8) if screen else None
        self.resize(700, 610)
        if available is not None:
            self.resize(self.size().boundedTo(available.size()))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 17, 20, 17)
        layout.setSpacing(9)
        title = QLabel("本次截图的对话", self)
        title.setProperty("role", "title")
        layout.addWidget(title)
        self.summary = QLabel(self)
        self.summary.setProperty("role", "muted")
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        self.transcript = ChatTranscript(self, pet_avatar)
        layout.addWidget(self.transcript, 1)
        presets = QHBoxLayout()
        preset_label = QLabel("快捷追问", self)
        preset_label.setProperty("role", "heading")
        presets.addWidget(preset_label)
        self.preset_buttons = []
        for label, prompt in FollowUpActions.PRESETS:
            button = QPushButton(label, self)
            button.setAutoDefault(False)
            button.setAccessibleDescription("点击即发送本截图的相关文字上下文")
            button.setToolTip(f"{prompt}\n点击即发送本截图的相关文字上下文。")
            button.clicked.connect(
                lambda _checked=False, text=prompt: self._send_question(text, clear_editor=False)
            )
            presets.addWidget(button)
            self.preset_buttons.append(button)
        presets.addStretch()
        layout.addLayout(presets)
        self.status = QLabel(self)
        self.status.setWordWrap(True)
        self.status.setProperty("role", "muted")
        layout.addWidget(self.status)
        self.editor = QPlainTextEdit(self)
        self.editor.setProperty("role", "editor")
        self.editor.setPlaceholderText("继续问看山…")
        self.editor.setAccessibleName("输入本轮追问")
        self.editor.setFixedHeight(78)
        self.editor.textChanged.connect(self._refresh_composer)
        layout.addWidget(self.editor)
        self.preview_toggle = QPushButton("查看本次发送文本", self)
        self.preview_toggle.setCheckable(True)
        self.preview_toggle.toggled.connect(self._toggle_preview)
        self.preview = QPlainTextEdit(self)
        self.preview.setReadOnly(True)
        self.preview.setAccessibleName("实际将要发送的文本")
        self.preview.setMaximumHeight(120)
        self.preview.hide()
        layout.addWidget(self.preview)
        actions = QHBoxLayout()
        actions.addWidget(self.preview_toggle)
        actions.addStretch()
        self.cancel_button = QPushButton("取消追问", self)
        self.cancel_button.clicked.connect(self.cancel_requested)
        actions.addWidget(self.cancel_button)
        self.send = PixelButton("发送", self)
        self.send.setProperty("role", "primary")
        self.send.clicked.connect(self._submit)
        actions.addWidget(self.send)
        close = QPushButton("关闭", self)
        close.clicked.connect(self.reject)
        actions.addWidget(close)
        for button in (self.send, self.cancel_button, self.preview_toggle, close):
            button.setAutoDefault(False)
        layout.addLayout(actions)
        self._refresh_composer()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        style_native_caption(self)

    def set_conversation(
        self,
        first_text: str,
        turns: tuple[QuestionTurn, ...],
        *,
        pending_question: str,
        can_send: bool,
        message: str,
    ) -> None:
        self._pending = bool(pending_question)
        self._can_send = can_send
        self._message = message
        self._turn_count = len(turns)
        if self._submitted and len(turns) > self._submitted_count:
            self._submitted = ""
        elif self._submitted and not self._pending and message.startswith(("追问失败", "已取消")):
            self.restore_draft()
        self.summary.setText(f"已完成 {len(turns)} 轮问答 · 可持续追问")
        # A screenshot session is append-only. Update only its newest messages,
        # replacing the transient pending entry instead of rebuilding long histories.
        if len(turns) != self._rendered_count or pending_question != self._rendered_pending:
            if self._rendered_pending:
                self.transcript.remove_pending()
            for index in range(self._rendered_count, len(turns)):
                turn = turns[index]
                self.transcript.append_message(
                    first_text if index == 0 else turn.question, mine=True
                )
                self.transcript.append_message(turn.answer, mine=False)
            if pending_question:
                self.transcript.append_message(pending_question, mine=True)
                self.transcript.append_message("正在思考…", mine=False)
            self._rendered_count = len(turns)
            self._rendered_pending = pending_question
        self.cancel_button.setVisible(self._pending)
        self._refresh_composer()

    def _toggle_preview(self, visible: bool) -> None:
        self.preview.setVisible(visible)
        self.preview_toggle.setText("收起发送文本" if visible else "查看本次发送文本")
        self._refresh_composer()

    def _refresh_composer(self) -> None:
        question = self.editor.toPlainText().strip()
        valid = self._can_send and not self._pending and 0 < len(question) <= MAX_FOLLOW_UP_LENGTH
        self.editor.setEnabled(not self._pending)
        self.send.setEnabled(valid)
        for button in self.preset_buttons:
            button.setEnabled(self._can_send and not self._pending)
        self.preview_toggle.setEnabled(not self._pending)
        if self.preview_toggle.isChecked():
            try:
                payload = self._preview_payload(question) if valid else ""
            except ValueError:
                payload = ""
            self.preview.setPlainText(payload)
        status = self._message or ("正在等待看山回答…" if self._pending else "")
        if not self._pending and len(question) > MAX_FOLLOW_UP_LENGTH:
            warning = f"单次问题最多 {MAX_FOLLOW_UP_LENGTH} 字符，请缩短后发送。"
            status = f"{status}\n{warning}" if status else warning
        self.status.setText(status or "发送后沿用本截图的文字上下文。")

    def _submit(self) -> None:
        if self.send.isEnabled():
            self._send_question(self.editor.toPlainText().strip(), clear_editor=True)

    def _send_question(self, text: str, *, clear_editor: bool) -> None:
        if not self._can_send or self._pending:
            return
        self._submitted = text if clear_editor else ""
        self._submitted_count = self._turn_count
        self.preview_toggle.setChecked(False)
        if clear_editor:
            self.editor.clear()
        self.send_requested.emit(text)

    def restore_draft(self) -> None:
        if self._submitted and not self.editor.toPlainText():
            self.editor.setPlainText(self._submitted)
        self._submitted = ""
