"""Modeless review of local OCR text before explicit knowledge submission."""

from __future__ import annotations

from uuid import uuid4

from pydantic import ValidationError
from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from kanshan_pet.domain.intent_advice import Intent, compose_question_text, suggest_intents
from kanshan_pet.domain.memory import with_memories
from kanshan_pet.domain.question import QuestionContext, QuestionContextDraft

from .bubble_geometry import bubble_rect_for_anchor
from .desktop_theme import EDGE, PAPER, WIDGET_STYLE, PixelButton, style_native_caption


class _ElidedLabel(QLabel):
    """Single-line label that elides overflow and keeps the full text as a tooltip."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._full_text = ""
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(False)

    def setText(self, text: str) -> None:
        self._full_text = text
        self.setToolTip(text if text else "")
        self._elide()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._elide()

    def _elide(self) -> None:
        width = max(1, self.contentsRect().width())
        super().setText(
            self.fontMetrics().elidedText(self._full_text, Qt.TextElideMode.ElideRight, width)
        )


class QuestionPanel(QDialog):
    capture_requested = Signal()
    ask_requested = Signal(object)
    cancel_requested = Signal(object)
    continue_wait_requested = Signal(object)
    stop_wait_requested = Signal(object)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("看山 · 审阅识别内容")
        self.setModal(False)
        self.setStyleSheet(WIDGET_STYLE)
        self._title = QLabel("审阅识别内容", self)
        self._title.setProperty("role", "title")
        self.status_label = QLabel("请检查并编辑识别内容", self)
        self.status_label.setWordWrap(True)
        self.content_kind_label = QLabel("可能是：其他/不确定", self)
        self.content_kind_label.setAccessibleName("本地内容类型提示")
        self.intent_label = QLabel("推荐提问（可选）", self)
        self.recommended_buttons = [QPushButton(self) for _ in range(3)]
        self.remaining_buttons = [QPushButton(self) for _ in range(len(Intent) - 3)]
        self.intent_buttons: dict[Intent, QPushButton] = {}
        self._button_intents: dict[QPushButton, Intent] = {}
        for button in self.recommended_buttons + self.remaining_buttons:
            button.setCheckable(True)
            button.setAccessibleDescription("点击选择，再次点击取消选择")
            button.clicked.connect(
                lambda _checked=False, source=button: self._choose_intent(
                    self._button_intents[source]
                )
            )
        self.more_button = QPushButton("更多…", self)
        self.own_question_button = QPushButton("自己提问", self)
        self.material_label = QLabel("识别材料（可编辑）", self)
        self.editor = QPlainTextEdit(self)
        self.editor.setMinimumHeight(115)
        self.material_label.setBuddy(self.editor)
        self.editor.setPlaceholderText("识别文本会显示在这里，也可以手动输入")
        self.supplement_label = QLabel("补充问题（可选）", self)
        self.supplement_editor = QPlainTextEdit(self)
        self.supplement_label.setBuddy(self.supplement_editor)
        self.supplement_editor.setPlaceholderText("写下你真正想问的问题")
        self.supplement_editor.setFixedHeight(60)
        for label in (self.material_label, self.intent_label, self.supplement_label):
            label.setProperty("role", "heading")
        for button in (self.more_button, self.own_question_button):
            button.setProperty("role", "link")
        for editor in (self.editor, self.supplement_editor):
            editor.setProperty("role", "editor")
        self.privacy_label = QLabel(
            "确认后仅将已审阅文本提交给本项目知识服务；不发送截图原图。", self
        )
        self.privacy_label.setWordWrap(True)
        self.privacy_label.setProperty("role", "muted")
        self.length_label = QLabel("", self)
        self.length_label.setWordWrap(True)
        self.length_label.hide()
        for label in (self.status_label, self.content_kind_label, self.length_label):
            label.setProperty("role", "muted")
        self.retry_button = QPushButton("重新截图", self)
        self.ask_button = PixelButton("确认并提问", self, tone="rust")
        self.ask_button.setProperty("role", "confirm")
        self.continue_wait_button = QPushButton("继续等待", self)
        self.stop_wait_button = QPushButton("停止提问", self)
        self.continue_wait_button.hide()
        self.stop_wait_button.hide()
        self.close_button = QPushButton("关闭", self)

        hints = QHBoxLayout()
        for button in self.recommended_buttons:
            hints.addWidget(button)
        hints.addStretch(1)
        hints.addWidget(self.more_button)
        hints.addWidget(self.own_question_button)
        self.extra_hints = QWidget(self)
        extra_hints = QHBoxLayout(self.extra_hints)
        extra_hints.setContentsMargins(0, 0, 0, 0)
        self.extra_hints.hide()
        for button in self.remaining_buttons:
            extra_hints.addWidget(button)
        extra_hints.addStretch(1)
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
        layout.setContentsMargins(20, 17, 20, 17)
        layout.setSpacing(8)
        layout.addWidget(self._title)
        layout.addWidget(self.status_label)
        body = QWidget(self)
        details = QVBoxLayout(body)
        details.setContentsMargins(0, 0, 0, 0)
        details.setSpacing(8)
        details.addWidget(self.material_label)
        details.addWidget(self.editor, 1)
        intent_heading = QHBoxLayout()
        intent_heading.addWidget(self.intent_label)
        intent_heading.addStretch(1)
        intent_heading.addWidget(self.content_kind_label)
        details.addLayout(intent_heading)
        details.addLayout(hints)
        details.addWidget(self.extra_hints)
        details.addWidget(self.supplement_label)
        details.addWidget(self.supplement_editor)
        self._memory_history = None
        self._memory_request = ""
        self._memory_matches = ()
        self.memory_checks = []
        self._memory_timer = QTimer(self)
        self._memory_timer.setSingleShot(True)
        self._memory_timer.setInterval(250)
        self._memory_timer.timeout.connect(self._search_memory)
        self.memory_box = QFrame(self)
        self.memory_box.setStyleSheet(
            f"QFrame {{ background: {PAPER}; border: 2px solid {EDGE}; }}QLabel {{ border: none; }}"
        )
        self._memory_layout = QVBoxLayout(self.memory_box)
        self._memory_layout.setContentsMargins(10, 8, 10, 8)
        self._memory_layout.setSpacing(5)
        self.memory_heading = QLabel("这个好像和我们之前学过的知识有关！", self.memory_box)
        self.memory_heading.setProperty("role", "heading")
        self.memory_heading.setWordWrap(True)
        memory_header = QHBoxLayout()
        memory_header.addWidget(self.memory_heading, 1)
        self.preview_button = QPushButton("查看外发文本", self.memory_box)
        self.preview_button.clicked.connect(self._preview_request)
        memory_header.addWidget(self.preview_button)
        self._memory_layout.addLayout(memory_header)
        self.memory_hint = QLabel("默认不引用；勾选的片段才会随本轮提问发送。", self.memory_box)
        self.memory_hint.setWordWrap(True)
        self.memory_hint.setProperty("role", "muted")
        self._memory_layout.addWidget(self.memory_hint)
        self._memory_rows = QVBoxLayout()
        self._memory_layout.addLayout(self._memory_rows)
        self.memory_box.hide()
        # After OCR material, before intents: don't bury recommendations below
        # the fold of the default-height review window.
        details.insertWidget(2, self.memory_box)

        scroll = QScrollArea(self)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(body)
        self._scroll = scroll
        scroll.viewport().setAutoFillBackground(False)
        body.setAutoFillBackground(False)
        layout.addWidget(scroll, 1)
        layout.addWidget(self.length_label)
        layout.addWidget(self.privacy_label)
        layout.addLayout(actions)
        layout.addLayout(wait_actions)

        self.retry_button.clicked.connect(self.capture_requested)
        self.ask_button.clicked.connect(self._submit_question)
        self.continue_wait_button.clicked.connect(self._continue_wait)
        self.stop_wait_button.clicked.connect(self._stop_wait)
        self.editor.textChanged.connect(self._update_ask_enabled)
        self.supplement_editor.textChanged.connect(self._update_ask_enabled)
        self.editor.textChanged.connect(self._schedule_memory_search)
        self.supplement_editor.textChanged.connect(self._schedule_memory_search)
        self.more_button.clicked.connect(self._toggle_more)
        self.own_question_button.clicked.connect(lambda: self.supplement_editor.setFocus())
        self.close_button.clicked.connect(self.close)
        tab_order = (
            self.editor,
            *self.recommended_buttons,
            self.more_button,
            self.own_question_button,
            *self.remaining_buttons,
            self.supplement_editor,
            self.retry_button,
            self.ask_button,
            self.close_button,
        )
        for current, following in zip(tab_order, tab_order[1:]):
            self.setTabOrder(current, following)
        self._source_task_id = None
        self._selected_intent: Intent | None = None
        self._asking = False
        self._more_open = False
        self.ask_button.setEnabled(False)
        available = QApplication.primaryScreen()
        if available is not None:
            area = available.availableGeometry()
            self.resize(min(650, area.width()), min(580, area.height()))

    def showEvent(self, event) -> None:
        super().showEvent(event)
        style_native_caption(self)

    @property
    def current_text(self) -> str:
        return self.editor.toPlainText()

    @property
    def source_task_id(self):
        return self._source_task_id

    def show_draft(self, draft: QuestionContextDraft) -> None:
        self._source_task_id = draft.source_task_id
        self._selected_intent = None
        self._more_open = False
        self._refresh_more_label()
        self.extra_hints.hide()
        self.supplement_editor.clear()
        self.editor.setPlainText(draft.text)
        self._show_advice(draft.text)
        self.set_asking(False)
        self._schedule_memory_search()
        if draft.quality_warning == "low_confidence":
            self.status_label.setText("识别分数偏低，请检查文本或重新截图。")
        elif draft.quality_warning == "score_unavailable":
            self.status_label.setText("识别分数不可用，请检查文本或重新截图。")
        elif draft.text.strip():
            self.status_label.setText("请检查并编辑识别内容")
        else:
            self.status_label.setText("没有识别到文字；可手动输入或重新截图")
        self._position_for_review()
        self.show()
        self._scroll.verticalScrollBar().setValue(0)
        self.raise_()
        self.activateWindow()

    def _position_for_review(self) -> None:
        pet = self.parentWidget()
        screen = pet.screen() if pet is not None else self.screen()
        if screen is None:
            return
        available = screen.availableGeometry().adjusted(8, 30, -8, -8)
        self.resize(self.size().boundedTo(available.size()))
        if pet is not None:
            rect = bubble_rect_for_anchor(pet.frameGeometry(), self.size(), available)
            self.move(rect.topLeft())
        else:
            self.move(available.center() - self.rect().center())

    def _show_advice(self, text: str) -> None:
        advice = suggest_intents(text)
        self.content_kind_label.setText(f"可能是：{advice.content_kind.value}（本地提示）")
        self.intent_buttons.clear()
        for intent, button in zip(advice.recommended, self.recommended_buttons, strict=True):
            self._bind_intent_button(button, intent)
        for intent, button in zip(advice.remaining, self.remaining_buttons, strict=True):
            self._bind_intent_button(button, intent)

    def _bind_intent_button(self, button: QPushButton, intent: Intent) -> None:
        button.setText(intent.value)
        button.setAccessibleName(intent.value)
        button.setToolTip(
            "快速、简短解释，优先气泡展示"
            if intent is Intent.SIMPLE_EXPLAIN
            else "深入思考，提供必要的原理和推导"
            if intent is Intent.DEEP_EXPLAIN
            else ""
        )
        button.setChecked(False)
        self._button_intents[button] = intent
        self.intent_buttons[intent] = button

    def _choose_intent(self, intent: Intent) -> None:
        if self._asking:
            return
        self._selected_intent = None if self._selected_intent is intent else intent
        for choice, button in self.intent_buttons.items():
            selected = choice is self._selected_intent
            button.setChecked(selected)
            button.setText(f"✓ {choice.value}" if selected else choice.value)
            button.setAccessibleName(f"已选：{choice.value}" if selected else choice.value)
        self._refresh_more_label()
        self._update_ask_enabled()

    def _toggle_more(self) -> None:
        self._more_open = not self._more_open
        self.extra_hints.setVisible(self._more_open)
        self._refresh_more_label()

    def _refresh_more_label(self) -> None:
        if self._more_open:
            self.more_button.setText("收起")
        elif (
            self._selected_intent in self.intent_buttons
            and self.intent_buttons[self._selected_intent] in self.remaining_buttons
        ):
            self.more_button.setText(f"更多（{self._selected_intent.value}）")
        else:
            self.more_button.setText("更多…")

    def set_asking(self, asking: bool) -> None:
        self._asking = asking
        self.ask_button.setText("正在提问…" if asking else "确认并提问")
        for widget in (
            self.editor,
            self.supplement_editor,
            self.more_button,
            self.own_question_button,
            *self.recommended_buttons,
            *self.remaining_buttons,
            self.memory_box,
        ):
            widget.setEnabled(not asking)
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
        self._clear_memory()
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
            self._clear_memory()
            self.cancel_requested.emit(task_id)

    def reject(self) -> None:
        self._cancel_active_task()
        super().reject()

    def _composed_text(self) -> str:
        original = compose_question_text(
            self.current_text, self._selected_intent, self.supplement_editor.toPlainText()
        )
        return with_memories(
            original,
            tuple(
                match
                for match, check in zip(self._memory_matches, self.memory_checks, strict=True)
                if check.isChecked()
            ),
        )

    def bind_history(self, history) -> None:
        self._memory_history = history
        history.completed.connect(self._memory_loaded)
        history.operation_failed.connect(self._memory_failed)
        history.notes_invalidated.connect(self._schedule_memory_search)

    def _clear_memory(self) -> None:
        self._memory_timer.stop()
        self._memory_request = ""
        self.set_memory_matches(())

    def _schedule_memory_search(self) -> None:
        self._clear_memory()
        if (
            self._memory_history is not None
            and self._source_task_id is not None
            and not self._asking
        ):
            self._memory_timer.start()

    def _search_memory(self) -> None:
        if self._source_task_id is None or self._asking or not self.isVisible():
            return
        self._memory_request = uuid4().hex
        self._memory_history.search_notes(
            self.current_text + "\n" + self.supplement_editor.toPlainText(), self._memory_request
        )

    def _memory_loaded(self, operation, request_id, result) -> None:
        if (
            operation == "search_notes"
            and request_id == self._memory_request
            and self.isVisible()
            and not self._asking
        ):
            self.set_memory_matches(result)

    def _memory_failed(self, operation, request_id) -> None:
        if operation == "search_notes" and request_id == self._memory_request:
            self.set_memory_matches(())

    def set_memory_matches(self, matches) -> None:
        while self._memory_rows.count():
            widget = self._memory_rows.takeAt(0).widget()
            widget.hide()
            widget.deleteLater()
        self._memory_matches = tuple(matches)[:3]
        self.memory_checks = []
        for match in self._memory_matches:
            row = QWidget(self.memory_box)
            layout = QHBoxLayout(row)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(6)
            check = QCheckBox("引用", row)
            check.setAccessibleName(f"引用 {match.note.title}")
            title = _ElidedLabel(row)
            title.setProperty("role", "heading")
            title.setMaximumWidth(140)
            title.setText(match.note.title)
            excerpt = _ElidedLabel(row)
            excerpt.setProperty("role", "muted")
            excerpt.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            excerpt.setText(match.excerpt)
            view = QPushButton("查看笔记", row)
            view.clicked.connect(
                lambda _=False, note=match.note: self._read_text(note.title, note.text)
            )
            layout.addWidget(check)
            layout.addWidget(title)
            layout.addWidget(excerpt, 1)
            layout.addWidget(view)
            self._memory_rows.addWidget(row)
            self.memory_checks.append(check)
            check.toggled.connect(
                lambda selected, checkbox=check: checkbox.setText("已引用" if selected else "引用")
            )
            check.toggled.connect(self._update_ask_enabled)
        self.memory_box.setVisible(bool(self._memory_matches))
        self.editor.setMaximumHeight(115 if self._memory_matches else 16777215)
        if hasattr(self, "_source_task_id"):
            self._update_ask_enabled()

    def _read_text(self, title, text) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle(title)
        dialog.setStyleSheet(WIDGET_STYLE)
        dialog.resize(600, 420)
        layout = QVBoxLayout(dialog)
        reader = QPlainTextEdit(dialog)
        reader.setReadOnly(True)
        reader.setPlainText(text)
        layout.addWidget(reader)
        close = QPushButton("关闭", dialog)
        close.clicked.connect(dialog.accept)
        layout.addWidget(close)
        dialog.exec()

    def _preview_request(self) -> None:
        self._read_text("实际外发文本（仅预览）", self._composed_text())

    def _update_ask_enabled(self) -> None:
        text = self._composed_text()
        valid = bool(text) and len(text) <= 4000
        self.ask_button.setEnabled(self._source_task_id is not None and not self._asking and valid)
        self.length_label.setText(
            f"当前文本 {len(text)} / 4000 字；请缩短材料、补充问题或取消引用。"
            if len(text) > 4000
            else f"当前外发文本 {len(text)} / 4000 字"
            if self._memory_matches
            else ""
        )
        self.length_label.setVisible(len(text) > 4000 or bool(self._memory_matches))

    def _submit_question(self) -> None:
        if self._source_task_id is None or self._asking:
            return
        try:
            context = QuestionContext(
                source_task_id=self._source_task_id,
                text=self._composed_text(),
                material=self.current_text.strip(),
                intent=self._selected_intent.value if self._selected_intent else "",
                question=self.supplement_editor.toPlainText().strip(),
                answer_mode=self._selected_intent.answer_mode if self._selected_intent else None,
            )
        except ValidationError:
            self.show_ask_error("问题不能为空，且不能超过 4000 个字符；请缩短文本后重试。")
            return
        self.set_asking(True)
        self.ask_requested.emit(context)
