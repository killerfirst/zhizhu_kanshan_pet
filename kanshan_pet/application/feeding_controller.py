"""Coordinate the user-dropped text-only request and independent local note."""

from uuid import UUID, uuid4

from PySide6.QtCore import QObject, Qt, QTimer, Signal

from kanshan_pet.domain.conversation import note_source_digest, note_text
from kanshan_pet.domain.history import QuestionTurn, ScreenshotId
from kanshan_pet.domain.question import Answer, KnowledgeError, QuestionContext


class FeedingController(QObject):
    status = Signal(str)
    note_saved = Signal()
    note_reused = Signal()
    busy_changed = Signal(bool)

    def __init__(
        self,
        history,
        knowledge_client,
        parent: QObject | None = None,
        *,
        min_processing_ms: int = 2000,
    ) -> None:
        super().__init__(parent)
        self._history = history
        self._client = knowledge_client
        self._id: UUID | None = None
        self._source_id: ScreenshotId | None = None
        self._expected_turns: tuple[QuestionTurn, ...] | None = None
        self._stage = ""
        self._text = ""
        self._digest = ""
        self._closed = False
        self._generated_note = ""
        self._processing_timer = QTimer(self)
        self._processing_timer.setSingleShot(True)
        self._processing_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._processing_timer.setInterval(min_processing_ms)
        self._processing_timer.timeout.connect(self._save_generated_note)
        history.completed.connect(self._on_history)
        history.operation_failed.connect(self._on_history_failed)
        knowledge_client.answer_ready.connect(self._on_answer)
        knowledge_client.failed.connect(self._on_knowledge_failed)

    @property
    def busy(self) -> bool:
        return self._id is not None

    @property
    def can_cancel(self) -> bool:
        return self.busy and self._stage != "save_note"

    def begin(
        self, screenshot_id: ScreenshotId, *, expected_turns: tuple[QuestionTurn, ...] | None = None
    ) -> bool:
        if self._closed:
            return False
        if self.busy:
            self.status.emit("已有投喂在处理，请先完成或取消。")
            return False
        self._id = uuid4()
        self._stage = "feed_turns"
        self._source_id = screenshot_id
        self._expected_turns = expected_turns
        self.busy_changed.emit(True)
        self.status.emit("正在读取这张截图的问答…")
        self._history.load_turns(screenshot_id, str(self._id), for_feeding=True)
        return True

    def _send(self) -> None:
        self._stage = "request"
        # The visual dwell and the network request run concurrently.
        if self._processing_timer.interval():
            self._processing_timer.start()
        self.status.emit("看山正在整理知识笔记…")
        if not self._client.ask(
            QuestionContext(source_task_id=self._id, text=self._text), self._id
        ):
            self._finish("知识服务暂不可用，可以重新投喂。")
            return

    def cancel(self, request_id: str | None = None) -> bool:
        if not self.can_cancel or (request_id is not None and request_id != str(self._id)):
            return False
        pending_id = self._id if self._stage == "request" else None
        self._finish("已取消投喂。")
        if pending_id is not None:
            self._client.cancel(pending_id)
        return True

    def shutdown(self) -> None:
        self.cancel()
        self._processing_timer.stop()
        self._closed = True
        self._id = self._source_id = None
        self._expected_turns = None
        self._stage = self._text = self._digest = ""
        self._generated_note = ""

    def _is_current(self, stage: str, request_id: str) -> bool:
        return (
            not self._closed and self.busy and stage == self._stage and request_id == str(self._id)
        )

    def _on_history(self, stage: str, request_id: str, result: object) -> None:
        if not self._is_current(stage, request_id):
            return
        if stage == "feed_turns":
            if self._expected_turns is not None and result != self._expected_turns:
                self._finish("当前回答尚未完整保存或已变更，请重新打开回答后再投喂。")
                return
            if not result:
                self._finish("这张截图没有可投喂的问答。先完成一次提问再试。")
                return
            self._text = note_text(result)
            self._digest = note_source_digest(self._source_id, self._text)
            self._stage = "check_note"
            self._history.check_note(request_id, self._digest)
        elif stage == "check_note":
            if result:
                self._finish("这段问答已经学过啦！已保留原笔记。", reused=True)
                return
            self._send()
        elif stage == "save_note":
            self._finish("已保存到「知识笔记」。", saved=True)

    def _on_history_failed(self, stage: str, request_id: str) -> None:
        if self._is_current(stage, request_id):
            message = "笔记保存失败" if stage == "save_note" else "问答或笔记读取失败"
            self._finish(f"{message}，可以重新投喂。")

    def _on_answer(self, request_id: str, answer: Answer) -> None:
        if not self._is_current("request", request_id):
            return
        if answer.task_id != self._id:
            self._finish("知识服务返回了无法识别的笔记，可以重新投喂。")
            return
        self._stage = "generated"
        self._generated_note = answer.text
        if not self._processing_timer.isActive():
            self._save_generated_note()

    def _save_generated_note(self) -> None:
        if self._closed or self._stage != "generated" or not self.busy:
            return
        self._stage = "save_note"
        self.status.emit("正在保存笔记…")
        self._history.save_note(str(self._id), self._generated_note, self._digest)

    def _on_knowledge_failed(self, request_id: str, error: object) -> None:
        if self._is_current("request", request_id):
            detail = str(error) if isinstance(error, KnowledgeError) else "知识服务暂不可用。"
            self._finish(f"笔记生成失败。{detail} 可以重新投喂。")

    def _finish(self, message: str, *, saved: bool = False, reused: bool = False) -> None:
        self._processing_timer.stop()
        self._generated_note = ""
        self._id = None
        self._source_id = None
        self._expected_turns = None
        self._stage = self._text = self._digest = ""
        self.status.emit(message)
        if saved:
            self.note_saved.emit()
        elif reused:
            self.note_reused.emit()
        self.busy_changed.emit(False)
