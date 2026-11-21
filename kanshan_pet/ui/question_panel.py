"""Modeless editor for reviewing local OCR text before any external submission."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from kanshan_pet.domain.question import QuestionContextDraft


class QuestionPanel(QDialog):
    capture_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("看山 — 审阅识别内容")
        self.setModal(False)
        self.status_label = QLabel("请检查并编辑识别内容")
        self.editor = QPlainTextEdit(self)
        self.editor.setPlaceholderText("识别文本会显示在这里，也可以手动输入")
        self.retry_button = QPushButton("重新截图", self)
        close_button = QPushButton("关闭", self)
        buttons = QHBoxLayout()
        buttons.addWidget(self.retry_button)
        buttons.addStretch(1)
        buttons.addWidget(close_button)
        layout = QVBoxLayout(self)
        layout.addWidget(self.status_label)
        layout.addWidget(self.editor)
        layout.addLayout(buttons)
        self.retry_button.clicked.connect(self.capture_requested)
        close_button.clicked.connect(self.close)
        self._source_task_id = None

    @property
    def current_text(self) -> str:
        return self.editor.toPlainText()

    @property
    def source_task_id(self):
        return self._source_task_id

    def show_draft(self, draft: QuestionContextDraft) -> None:
        self._source_task_id = draft.source_task_id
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
