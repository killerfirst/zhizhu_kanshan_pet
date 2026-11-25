"""Modeless editor for reviewing local OCR text before any external submission."""

from __future__ import annotations

from pydantic import ValidationError
from PySide6.QtCore import QEvent, Signal
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from kanshan_pet.domain.question import QuestionContext, QuestionContextDraft


class QuestionPanel(QDialog):
    capture_requested = Signal()
    ask_requested = Signal(object)
    cancel_requested = Signal(object)
    continue_wait_requested = Signal(object)
    stop_wait_requested = Signal(object)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("看山 — 审阅识别内容")
        self.setModal(False)
        self.status_label = QLabel("请检查并编辑识别内容")
        self.editor = QPlainTextEdit(self)
        self.editor.setPlaceholderText("识别文本会显示在这里，也可以手动输入")
        self.retry_button = QPushButton("重新截图", self)
        self.ask_button = QPushButton("确认并提问", self)
        self.continue_wait_button = QPushButton("继续等待", self)
        self.stop_wait_button = QPushButton("停止提问", self)
        self.continue_wait_button.hide()
        self.stop_wait_button.hide()
        self.close_button = QPushButton("关闭", self)
        actions = QHBoxLayout()
        actions.addWidget(self.retry_button)
        actions.addStretch(1)
        actions.addWidget(self.ask_button)
        actions.addWidget(self.close_button)
        wait_actions = QHBoxLayout()
        wait_actions.addWidget(self.continue_wait_button)
        wait_actions.addWidget(self.stop_wait_button)
        wait_actions.addStretch(1)
        layout = QVBoxLayout(self)
        layout.addWidget(self.status_label)
        layout.addWidget(self.editor)
        layout.addLayout(actions)
        layout.addLayout(wait_actions)
        self.retry_button.clicked.connect(self.capture_requested)
        self.ask_button.clicked.connect(self._submit_question)
        self.continue_wait_button.clicked.connect(self._continue_wait)
        self.stop_wait_button.clicked.connect(self._stop_wait)
        self.editor.textChanged.connect(self._update_ask_enabled)
        self.close_button.clicked.connect(self.close)
        self._source_task_id = None
        self._asking = False
        self.ask_button.setEnabled(False)

    @property
    def current_text(self) -> str:
        return self.editor.toPlainText()

    @property
    def source_task_id(self):
        return self._source_task_id

    def show_draft(self, draft: QuestionContextDraft) -> None:
        self._source_task_id = draft.source_task_id
        self.set_asking(False)
        self.editor.setPlainText(draft.text)
        if draft.quality_warning == "low_confidence":
            self.status_label.setText("识别分数偏低，请检查文本或重新截图。")
        elif draft.quality_warning == "score_unavailable":
            self.status_label.setText("识别分数不可用，请检查文本或重新截图。")
        elif draft.text.strip():
            self.status_label.setText("请检查并编辑识别内容")
        else:
            self.status_label.setText("没有识别到文字；可手动输入或重新截图")
        self.show()
        self.raise_()
        self.activateWindow()

    def set_asking(self, asking: bool) -> None:
        self._asking = asking
        self.ask_button.setText("正在提问…" if asking else "确认并提问")
        if not asking:
            self._hide_wait_choices()
        self._update_ask_enabled()

    def show_long_wait(self, task_id: str) -> bool:
        if self._source_task_id is None or str(self._source_task_id) != task_id or not self._asking:
            return False
        self.status_label.setText("回答仍在等待，是否继续？")
        self.continue_wait_button.show()
        self.stop_wait_button.show()
        return True

    def resolve_long_wait(self, task_id: str) -> None:
        if self._source_task_id is None or str(self._source_task_id) != task_id:
            return
        self._hide_wait_choices()
        self.status_label.setText("继续等待回答…")

    def mark_stopped(self) -> None:
        self._hide_wait_choices()
        self._source_task_id = None
        self.set_asking(False)
        self.status_label.setText("已停止本次提问，可重新截图。")

    def show_ask_error(self, message: str) -> None:
        self.status_label.setText(message)
        self.set_asking(False)

    def _hide_wait_choices(self) -> None:
        self.continue_wait_button.hide()
        self.stop_wait_button.hide()

    def _continue_wait(self) -> None:
        if self._source_task_id is not None and self._asking:
            self.continue_wait_requested.emit(self._source_task_id)

    def _stop_wait(self) -> None:
        if self._source_task_id is not None and self._asking:
            self.stop_wait_requested.emit(self._source_task_id)

    def closeEvent(self, event: QEvent) -> None:
        self._cancel_active_task()
        super().closeEvent(event)

    def _cancel_active_task(self) -> None:
        if self._source_task_id is not None:
            task_id = self._source_task_id
            self._source_task_id = None
            self.cancel_requested.emit(task_id)

    def reject(self) -> None:
        self._cancel_active_task()
        super().reject()

    def _update_ask_enabled(self) -> None:
        text = self.current_text.strip()
        self.ask_button.setEnabled(
            self._source_task_id is not None and not self._asking and 0 < len(text) <= 4000
        )

    def _submit_question(self) -> None:
        if self._source_task_id is None or self._asking:
            return
        try:
            context = QuestionContext(source_task_id=self._source_task_id, text=self.current_text)
        except ValidationError:
            self.show_ask_error("问题不能为空，且不能超过 4000 个字符。")
            return
        self.set_asking(True)
        self.ask_requested.emit(context)
