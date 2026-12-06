"""Asynchronous owner for the persistent local OCR worker process."""

from __future__ import annotations

import os
import sys
from collections import deque
from enum import StrEnum
from uuid import UUID

from pydantic import ValidationError
from PySide6.QtCore import (
    QBuffer,
    QIODevice,
    QObject,
    QProcess,
    QProcessEnvironment,
    Qt,
    QTimer,
    Signal,
)

from kanshan_pet.application.ports import ImageFrame
from kanshan_pet.domain.question import OCRResult
from kanshan_pet.infrastructure.runtime_paths import worker_command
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
    _IDLE_TIMEOUT_MS = 5 * 60 * 1000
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
        default_program, default_args = worker_command()
        self._program = worker_program or default_program
        self._args = default_args if worker_args is None else worker_args
        self._startup_timeout_ms = startup_timeout_ms
        self._request_timeout_ms = request_timeout_ms
        self._shutdown_timeout_ms = shutdown_timeout_ms
        self._process = QProcess(self)
        if (
            sys.platform == "win32"
            and sys.prefix != sys.base_prefix
            and os.path.normcase(self._program) == os.path.normcase(sys.executable)
        ):
            # The Windows venv python.exe is a redirector which creates a
            # second process. Own the actual interpreter so a forced shutdown
            # cannot kill just the redirector and orphan the model process.
            # CPython uses the launcher path to retain the venv's sys.prefix.
            self._program = sys._base_executable
            environment = QProcessEnvironment.systemEnvironment()
            environment.insert("__PYVENV_LAUNCHER__", sys.executable)
            self._process.setProcessEnvironment(environment)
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
        self._idle_timer = QTimer(self)
        self._idle_timer.setSingleShot(True)
        self._idle_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._idle_timer.timeout.connect(self._idle_timeout)
        self._state = OCRState.STOPPED
        self._buffer = bytearray()
        self._diagnostics = bytearray()
        self._active: tuple[str, bytes] | None = None
        self._dispatched = False
        self._pending: deque[tuple[str, bytes]] = deque()
        self._cancelled: set[str] = set()
        self._closing = False
        self._shutdown_finished = False
        self._restart_budget = 1
        self._faulting = False

    @property
    def state(self) -> OCRState:
        return self._state

    @property
    def process_id(self) -> int:
        return int(self._process.processId())

    def start(self) -> None:
        if (
            self._closing
            or self._faulting
            or self._state is not OCRState.STOPPED
            or self._process.state() != QProcess.ProcessState.NotRunning
        ):
            return
        self._buffer.clear()
        self._diagnostics.clear()
        self._set_state(OCRState.STARTING)
        if self._closing or self._state is not OCRState.STARTING:
            return
        self._process.setProgram(self._program)
        self._process.setArguments(self._args)
        self._startup_timer.start(self._startup_timeout_ms)
        self._process.start()

    def recognize(self, task_id: str, frame: ImageFrame) -> bool:
        if self._closing:
            return False
        if self._faulting:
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
        self._idle_timer.stop()
        # Exhausting automatic recovery must not prevent a later explicit retry.
        if self._state is OCRState.FAILED:
            self._set_state(OCRState.STOPPED)
        if self._state is OCRState.STOPPED:
            self.start()
        self._dispatch()
        return True

    def cancel(self, task_id: str) -> bool:
        if self._active is not None and self._active[0] == task_id:
            if self._dispatched:
                self._cancelled.add(task_id)
            else:
                self._active = self._pending.popleft() if self._pending else None
                self._dispatch()
            return True
        for request in tuple(self._pending):
            if request[0] == task_id:
                self._pending.remove(request)
                self._arm_idle()
                return True
        return False

    def shutdown(self) -> None:
        if self._closing:
            return
        self._closing = True
        self._idle_timer.stop()
        self._startup_timer.stop()
        self._request_timer.stop()
        self._pending.clear()
        self._active = None
        self._dispatched = False
        self._cancelled.clear()
        if self._process.state() == QProcess.ProcessState.NotRunning:
            self._finish_shutdown()
            return
        if self._state is not OCRState.SHUTTING_DOWN:
            self._begin_process_shutdown()

    def _begin_process_shutdown(self) -> None:
        self._idle_timer.stop()
        self._startup_timer.stop()
        self._request_timer.stop()
        self._set_state(OCRState.SHUTTING_DOWN)
        if self._process.state() == QProcess.ProcessState.NotRunning:
            self._process_finished(0, QProcess.ExitStatus.NormalExit)
            return
        self._process.write(b'{"v":1,"type":"shutdown"}\n')
        self._shutdown_timer.start(self._shutdown_timeout_ms)

    def _arm_idle(self) -> None:
        if (
            not self._closing
            and self._state is OCRState.READY
            and self._active is None
            and not self._pending
            and not self._cancelled
            and not self._idle_timer.isActive()
        ):
            self._idle_timer.start(self._IDLE_TIMEOUT_MS)

    def _idle_timeout(self) -> None:
        if (
            not self._closing
            and self._state is OCRState.READY
            and self._active is None
            and not self._pending
            and not self._cancelled
        ):
            self._begin_process_shutdown()

    def _dispatch(self) -> None:
        if self._state is not OCRState.READY or self._dispatched:
            return
        if self._active is None:
            self._arm_idle()
            return
        self._idle_timer.stop()
        self._dispatched = True
        written = self._process.write(self._active[1])
        if written != len(self._active[1]):
            self._fail_active(RuntimeError("could not write OCR request"))
            return
        self._request_timer.start(self._request_timeout_ms)

    def _read_stdout(self) -> None:
        output = bytes(self._process.readAllStandardOutput())
        if self._closing or self._state in (OCRState.SHUTTING_DOWN, OCRState.FAILED):
            return
        self._buffer.extend(output)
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
        if self._state in (OCRState.SHUTTING_DOWN, OCRState.FAILED):
            return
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
        if not self._dispatched or self._active is None or response_id != self._active[0]:
            self._fatal(RuntimeError("OCR response task ID did not match active request"))
            return
        task_id = self._active[0]
        self._active = self._pending.popleft() if self._pending else None
        self._dispatched = False
        self._request_timer.stop()
        cancelled = task_id in self._cancelled
        self._cancelled.discard(task_id)
        if not cancelled:
            if isinstance(result, Exception):
                self.failed.emit(task_id, result)
            else:
                self.result_ready.emit(task_id, result)
        self._dispatch()

    def _fail_active(self, error: Exception) -> None:
        self._fatal(error)

    def _fatal(self, error: Exception) -> None:
        if self._closing or self._state is OCRState.SHUTTING_DOWN or self._faulting:
            return
        self._faulting = True
        self._idle_timer.stop()
        self._startup_timer.stop()
        self._request_timer.stop()
        failed_ids = [
            task_id
            for task_id, _ in ([self._active] if self._active else []) + list(self._pending)
            if task_id not in self._cancelled
        ]
        self._active = None
        self._dispatched = False
        self._pending.clear()
        self._cancelled.clear()
        self._set_state(OCRState.FAILED)
        for task_id in failed_ids:
            if not self._closing:
                self.failed.emit(task_id, error)
        if self._process.state() != QProcess.ProcessState.NotRunning:
            self._process.kill()
        else:
            # FailedToStart does not necessarily emit finished.
            QTimer.singleShot(0, self, self._recover_fault)

    def _startup_timeout(self) -> None:
        self._fatal(TimeoutError("OCR worker startup timed out"))

    def _request_timeout(self) -> None:
        self._fatal(TimeoutError("OCR request timed out"))

    def _process_error(self, error: QProcess.ProcessError) -> None:
        if error == QProcess.ProcessError.FailedToStart:
            if self._closing or self._state is OCRState.SHUTTING_DOWN:
                self._process_finished(0, QProcess.ExitStatus.NormalExit)
            else:
                self._fatal(RuntimeError("OCR worker could not start"))

    def _process_finished(self, _code: int, _status: QProcess.ExitStatus) -> None:
        self._startup_timer.stop()
        self._request_timer.stop()
        self._shutdown_timer.stop()
        self._idle_timer.stop()
        self._buffer.clear()
        if self._closing:
            self._finish_shutdown()
        elif self._state is OCRState.SHUTTING_DOWN:
            self._set_state(OCRState.STOPPED)
            if self._active is not None:
                self.start()
        elif self._state is not OCRState.FAILED:
            self._fatal(RuntimeError("OCR worker exited unexpectedly"))
        else:
            self._recover_fault()

    def _recover_fault(self) -> None:
        if not self._faulting or self._closing:
            return
        self._faulting = False
        if self._restart_budget:
            self._restart_budget -= 1
            self._set_state(OCRState.STOPPED)
            self.start()

    def _force_shutdown(self) -> None:
        if self._process.state() != QProcess.ProcessState.NotRunning:
            self._process.kill()
        else:
            self._process_finished(0, QProcess.ExitStatus.NormalExit)

    def _finish_shutdown(self) -> None:
        if not self._shutdown_finished:
            self._shutdown_finished = True
            self._set_state(OCRState.STOPPED)
            self.stopped.emit()

    def _set_state(self, state: OCRState) -> None:
        if state is self._state:
            return
        self._state = state
        self.state_changed.emit(state)
