"""Asynchronous owner for the persistent local OCR worker process."""

from __future__ import annotations

import sys
from collections import deque
from enum import StrEnum
from uuid import UUID

from pydantic import ValidationError
from PySide6.QtCore import QBuffer, QIODevice, QObject, QProcess, QTimer, Signal

from kanshan_pet.application.ports import ImageFrame
from kanshan_pet.domain.question import OCRResult
from kanshan_pet.ocr.protocol import (
    MAX_MESSAGE_BYTES,
    ProtocolError,
    decode_message,
    encode_request,
)


class OCRState(StrEnum):
    STOPPED = "stopped"
    STARTING = "starting"
    READY = "ready"
    FAILED = "failed"
    SHUTTING_DOWN = "shutting_down"


class OCRService(QObject):
    _MAX_DIAGNOSTIC_BYTES = 16 * 1024
    ready = Signal()
    result_ready = Signal(str, object)
    failed = Signal(str, object)
    state_changed = Signal(object)
    stopped = Signal()

    def __init__(
        self,
        parent: QObject | None = None,
        *,
        worker_program: str | None = None,
        worker_args: list[str] | None = None,
        startup_timeout_ms: int = 15000,
        request_timeout_ms: int = 30000,
        shutdown_timeout_ms: int = 1500,
    ) -> None:
        super().__init__(parent)
        self._program = worker_program or sys.executable
        self._args = worker_args or ["-m", "kanshan_pet.ocr.worker_main"]
        self._startup_timeout_ms = startup_timeout_ms
        self._request_timeout_ms = request_timeout_ms
        self._shutdown_timeout_ms = shutdown_timeout_ms
        self._process = QProcess(self)
        self._process.setProcessChannelMode(QProcess.ProcessChannelMode.SeparateChannels)
        self._process.readyReadStandardOutput.connect(self._read_stdout)
        self._process.readyReadStandardError.connect(self._read_stderr)
        self._process.errorOccurred.connect(self._process_error)
        self._process.finished.connect(self._process_finished)
        self._startup_timer = QTimer(self)
        self._startup_timer.setSingleShot(True)
        self._startup_timer.timeout.connect(self._startup_timeout)
        self._request_timer = QTimer(self)
        self._request_timer.setSingleShot(True)
        self._request_timer.timeout.connect(self._request_timeout)
        self._shutdown_timer = QTimer(self)
        self._shutdown_timer.setSingleShot(True)
        self._shutdown_timer.timeout.connect(self._force_shutdown)
        self._state = OCRState.STOPPED
        self._buffer = bytearray()
        self._diagnostics = bytearray()
        self._active: tuple[str, bytes] | None = None
        self._pending: deque[tuple[str, bytes]] = deque()
        self._cancelled: set[str] = set()
        self._closing = False
        self._restart_budget = 1

    @property
    def state(self) -> OCRState:
        return self._state

    @property
    def process_id(self) -> int:
        return int(self._process.processId())

    def start(self) -> None:
        if self._closing or self._state in (OCRState.STARTING, OCRState.READY):
            return
        if self._state is OCRState.FAILED:
            return
        self._set_state(OCRState.STARTING)
        self._process.setProgram(self._program)
        self._process.setArguments(self._args)
        self._process.start()
        self._startup_timer.start(self._startup_timeout_ms)

    def recognize(self, task_id: str, frame: ImageFrame) -> bool:
        if self._closing:
            return False
        if self._state is OCRState.FAILED:
            self.failed.emit(task_id, RuntimeError("OCR worker is unavailable"))
            return False
        if not task_id:
            self.failed.emit(task_id, ValueError("OCR task ID must not be empty"))
            return False
        try:
            image_buffer = QBuffer()
            if not image_buffer.open(QIODevice.OpenModeFlag.WriteOnly):
                raise ValueError("could not open PNG buffer")
            if not frame.image.save(image_buffer, "PNG"):
                raise ValueError("could not encode screenshot as PNG")
            png_bytes = bytes(image_buffer.data())
            image_buffer.close()
            frame_bytes = encode_request(task_id, png_bytes)
        except (ProtocolError, ValueError) as exc:
            self.failed.emit(task_id, exc)
            return False
        if self._active is None:
            self._active = (task_id, frame_bytes)
        elif len(self._pending) == 0:
            self._pending.append((task_id, frame_bytes))
        else:
            self.failed.emit(task_id, RuntimeError("OCR queue is full"))
            return False
        if self._state is OCRState.STOPPED:
            self.start()
        self._dispatch()
        return True

    def cancel(self, task_id: str) -> bool:
        if self._active is not None and self._active[0] == task_id:
            self._cancelled.add(task_id)
            return True
        for request in tuple(self._pending):
            if request[0] == task_id:
                self._pending.remove(request)
                return True
        return False

    def shutdown(self) -> None:
        if self._closing:
            return
        self._closing = True
        self._startup_timer.stop()
        self._request_timer.stop()
        self._pending.clear()
        self._active = None
        if self._process.state() == QProcess.ProcessState.NotRunning:
            self._set_state(OCRState.STOPPED)
            self.stopped.emit()
            return
        self._set_state(OCRState.SHUTTING_DOWN)
        self._process.write(b'{"v":1,"type":"shutdown"}\n')
        self._shutdown_timer.start(self._shutdown_timeout_ms)

    def _dispatch(self) -> None:
        if self._state is not OCRState.READY or self._active is None:
            return
        written = self._process.write(self._active[1])
        if written != len(self._active[1]):
            self._fail_active(RuntimeError("could not write OCR request"))
            return
        self._request_timer.start(self._request_timeout_ms)

    def _read_stdout(self) -> None:
        self._buffer.extend(bytes(self._process.readAllStandardOutput()))
        if len(self._buffer) > MAX_MESSAGE_BYTES and b"\n" not in self._buffer:
            self._fatal(RuntimeError("OCR worker output exceeded the protocol limit"))
            return
        while b"\n" in self._buffer:
            line, _, rest = self._buffer.partition(b"\n")
            self._buffer = bytearray(rest)
            try:
                message = decode_message(bytes(line) + b"\n")
            except ProtocolError as exc:
                self._fatal(RuntimeError(f"invalid OCR worker message: {exc}"))
                return
            self._handle_message(message)

    def _read_stderr(self) -> None:
        self._diagnostics.extend(bytes(self._process.readAllStandardError()))
        if len(self._diagnostics) > self._MAX_DIAGNOSTIC_BYTES:
            del self._diagnostics[: -self._MAX_DIAGNOSTIC_BYTES]

    def _handle_message(self, message: dict) -> None:
        kind = message["type"]
        if kind == "ready" and self._state is OCRState.STARTING:
            self._startup_timer.stop()
            self._set_state(OCRState.READY)
            self.ready.emit()
            self._dispatch()
        elif kind == "startup_error":
            self._fatal(RuntimeError(message.get("message", "OCR model failed to load")))
        elif kind == "result":
            response_id = message.get("id")
            try:
                result_values = {
                    "task_id": UUID(response_id),
                    "text": message.get("text", ""),
                    "structured_text": message.get("structured_text", ""),
                }
                if "items" in message:
                    result_values["items"] = message["items"]
                result = OCRResult(**result_values)
            except (TypeError, ValueError, ValidationError):
                self._fatal(RuntimeError("OCR worker returned an invalid result"))
                return
            self._finish_request(response_id, result)
        elif kind == "error":
            self._finish_request(
                message.get("id"), RuntimeError(message.get("message", "OCR request failed"))
            )
        elif kind == "stopped":
            self._process.closeWriteChannel()
        else:
            self._fatal(RuntimeError(f"unexpected OCR worker message type: {kind}"))

    def _finish_request(self, response_id: str | None, result: OCRResult | Exception) -> None:
        if self._active is None or response_id != self._active[0]:
            self._fatal(RuntimeError("OCR response task ID did not match active request"))
            return
        task_id = self._active[0]
        self._active = None
        self._request_timer.stop()
        if task_id not in self._cancelled:
            if isinstance(result, Exception):
                self.failed.emit(task_id, result)
            else:
                self.result_ready.emit(task_id, result)
        self._cancelled.discard(task_id)
        if self._pending:
            self._active = self._pending.popleft()
        self._dispatch()

    def _fail_active(self, error: Exception) -> None:
        if self._active is not None:
            task_id = self._active[0]
            self._active = None
            if task_id not in self._cancelled:
                self.failed.emit(task_id, error)
            self._cancelled.discard(task_id)
        self._fatal(error)

    def _fatal(self, error: Exception) -> None:
        self._startup_timer.stop()
        self._request_timer.stop()
        self._set_state(OCRState.FAILED)
        for task_id, _ in ([self._active] if self._active else []) + list(self._pending):
            if task_id not in self._cancelled:
                self.failed.emit(task_id, error)
        self._active = None
        self._pending.clear()
        self._cancelled.clear()
        if self._process.state() != QProcess.ProcessState.NotRunning:
            self._process.kill()

    def _startup_timeout(self) -> None:
        self._fatal(TimeoutError("OCR worker startup timed out"))

    def _request_timeout(self) -> None:
        self._fatal(TimeoutError("OCR request timed out"))

    def _process_error(self, error: QProcess.ProcessError) -> None:
        if self._closing:
            return
        if error == QProcess.ProcessError.FailedToStart:
            self._fatal(RuntimeError("OCR worker could not start"))

    def _process_finished(self, _code: int, _status: QProcess.ExitStatus) -> None:
        self._startup_timer.stop()
        self._request_timer.stop()
        self._shutdown_timer.stop()
        if self._closing:
            self._set_state(OCRState.STOPPED)
            self.stopped.emit()
        elif self._state is not OCRState.FAILED:
            self._fatal(RuntimeError("OCR worker exited unexpectedly"))
        if not self._closing and self._state is OCRState.FAILED and self._restart_budget:
            self._restart_budget -= 1
            self._set_state(OCRState.STOPPED)
            self.start()

    def _force_shutdown(self) -> None:
        if self._process.state() != QProcess.ProcessState.NotRunning:
            self._process.kill()

    def _set_state(self, state: OCRState) -> None:
        if state is self._state:
            return
        self._state = state
        self.state_changed.emit(state)
