"""Native Windows client/worker lifecycle probe with synthetic screen and local answer stub."""

from __future__ import annotations

import ctypes
import json
import platform
import sqlite3
import sys
import tempfile
from ctypes import wintypes
from importlib.metadata import version
from pathlib import Path
from time import monotonic
from uuid import UUID

from kanshan_pet.application.app_controller import AppController
from kanshan_pet.capture.capture_service import CaptureService
from kanshan_pet.domain.question import Answer, KnowledgeError, QuestionContext
from kanshan_pet.domain.task import TaskState
from kanshan_pet.infrastructure.preferences import PreferenceStore
from kanshan_pet.ocr.service import OCRService, OCRState
from kanshan_pet.ui.capture_overlay import CaptureOverlay
from kanshan_pet.ui.pet_window import PetWindow
from PySide6.QtCore import QEventLoop, QObject, QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication


class Screenshot:
    def __init__(self):
        self.image = QImage(str(Path(__file__).parent / "assets" / "synthetic_world.png"))
        assert not self.image.isNull()

    def geometry(self):
        return QRect(0, 0, self.image.width(), self.image.height())

    def devicePixelRatio(self):
        return 1.0

    def grabWindow(self, _window):
        return QPixmap.fromImage(self.image)


class LocalAnswers(QObject):
    answer_ready = Signal(str, object)
    failed = Signal(str, object)
    closed = Signal()

    def __init__(self):
        super().__init__()
        self.attempts = 0

    def start(self):
        pass

    def ask(self, context, request_id=None):
        task = request_id or context.source_task_id
        self.attempts += 1
        if self.attempts == 1:
            QTimer.singleShot(
                0,
                self,
                lambda: self.failed.emit(
                    str(task), KnowledgeError("knowledge_timeout", "synthetic timeout", True)
                ),
            )
        else:
            QTimer.singleShot(
                0,
                self,
                lambda: self.answer_ready.emit(
                    str(task), Answer(task_id=UUID(str(task)), text="Local synthetic answer")
                ),
            )
        return True

    def cancel(self, _id):
        return True

    def close(self):
        self.closed.emit()


class ProcessMemory(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("PageFaultCount", wintypes.DWORD),
        *[
            (name, ctypes.c_size_t)
            for name in (
                "PeakWorkingSetSize",
                "WorkingSetSize",
                "QuotaPeakPagedPoolUsage",
                "QuotaPagedPoolUsage",
                "QuotaPeakNonPagedPoolUsage",
                "QuotaNonPagedPoolUsage",
                "PagefileUsage",
                "PeakPagefileUsage",
                "PrivateUsage",
            )
        ],
    ]


class ProcessObservation:
    def __init__(self, pid):
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self.kernel = kernel
        kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel.WaitForSingleObject.restype = wintypes.DWORD
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        self.handle = kernel.OpenProcess(0x1000 | 0x0010 | 0x00100000, False, pid)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        self.pid = pid

    def private_mib(self):
        api = ctypes.WinDLL("psapi", use_last_error=True).GetProcessMemoryInfo
        api.argtypes = [wintypes.HANDLE, ctypes.POINTER(ProcessMemory), wintypes.DWORD]
        api.restype = wintypes.BOOL
        memory = ProcessMemory()
        memory.cb = ctypes.sizeof(memory)
        if not api(self.handle, ctypes.byref(memory), memory.cb):
            raise ctypes.WinError(ctypes.get_last_error())
        return round(memory.PrivateUsage / 1024**2, 2)

    def exited(self):
        return self.kernel.WaitForSingleObject(self.handle, 0) == 0

    def close(self):
        self.kernel.CloseHandle(self.handle)


def wait_until(predicate, timeout_ms=5000):
    if predicate():
        return
    loop = QEventLoop()
    poll = QTimer()
    poll.setInterval(10)
    poll.timeout.connect(lambda: loop.quit() if predicate() else None)
    deadline = QTimer()
    deadline.setSingleShot(True)
    deadline.timeout.connect(loop.quit)
    poll.start()
    deadline.start(timeout_ms)
    loop.exec()
    poll.stop()
    deadline.stop()
    assert predicate(), "condition timed out"


def main():
    app = QApplication([])
    assert app.platformName() == "windows", app.platformName()
    app.setQuitOnLastWindowClosed(False)
    default_idle = OCRService._IDLE_TIMEOUT_MS
    OCRService._IDLE_TIMEOUT_MS = 3000
    screen = Screenshot()
    overlays = []
    captures = CaptureService(
        screen_provider=lambda: screen,
        overlay_factory=lambda s: overlays.append(CaptureOverlay(s)) or overlays[-1],
    )
    observations = []
    measurements = []
    scratch = Path.cwd() / ".scratch"
    scratch.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="ocr-probe-", dir=scratch) as directory:
        root = Path(directory)
        controller = AppController(
            capture_service=captures, knowledge_client=LocalAnswers(), history_data_dir=root
        )
        ocr = controller.ocr_service
        question = controller.question_controller
        window = PetWindow(controller, preference_store=PreferenceStore(root / "preferences.json"))
        closed = []
        controller.shutdown_complete.connect(lambda: closed.append(True))
        review = []
        controller.review_ready.connect(lambda task, draft: review.append((task, draft)))
        try:
            controller.start()
            window.show()
            app.processEvents()
            assert window.isVisible()
            assert ocr.process_id == 0 and ocr.state is OCRState.STOPPED
            print("startup: no worker", flush=True)
            window.begin_desktop_capture()
            wait_until(lambda: overlays and overlays[-1].isVisible())
            QTest.keyClick(overlays[-1], Qt.Key.Key_Escape)
            assert question.state is TaskState.CANCELLED and ocr.process_id == 0
            print("escape: no worker", flush=True)

            def recognize(label):
                prior = len(review)
                window.begin_desktop_capture()
                wait_until(lambda: overlays[-1].isVisible())
                overlay = overlays[-1]
                started = monotonic()
                QTest.mousePress(overlay, Qt.MouseButton.LeftButton, pos=QPoint(1, 1))
                QTest.mouseRelease(
                    overlay, Qt.MouseButton.LeftButton, pos=overlay.rect().bottomRight()
                )
                wait_until(lambda: len(review) > prior, 45000)
                elapsed = round((monotonic() - started) * 1000, 1)
                assert "WORLD" in review[-1][1].text, repr(review[-1][1].text)
                assert question.state is TaskState.REVIEW_REQUIRED
                info = ProcessObservation(ocr.process_id)
                observations.append(info)
                row = {
                    "scenario": label,
                    "elapsed_ms": elapsed,
                    "pid": info.pid,
                    "private_mib": info.private_mib(),
                }
                measurements.append(row)
                print(json.dumps(row), flush=True)

            recognize("cold")
            recognize("warm")
            assert observations[0].pid == observations[1].pid
            wait_until(lambda: ocr.state is OCRState.STOPPED, 7000)
            assert ocr.process_id == 0 and observations[0].exited()
            print("idle: worker exited; private MiB 0 (no process)", flush=True)
            recognize("after_idle")
            context = QuestionContext(source_task_id=question.task_id, text="synthetic question")
            assert controller.confirm_question(context)
            wait_until(lambda: question.state is TaskState.FAILED)
            assert controller.confirm_question(context)
            wait_until(lambda: question.state is TaskState.ANSWER_READY)
            print("local timeout and retry passed", flush=True)
            window.close()
            wait_until(lambda: bool(closed), 7000)
            assert ocr.process_id == 0 and all(info.exited() for info in observations)
            with sqlite3.connect(root / "history.sqlite3") as database:
                assert database.execute("SELECT count(*) FROM screenshots").fetchone() == (3,)
                assert database.execute("SELECT count(*) FROM question_turns").fetchone() == (1,)
            assert len(list((root / "screenshots").glob("*.png"))) == 3
            print("local SQLite: three screenshots and one confirmed answer persisted", flush=True)
            print(
                json.dumps(
                    {
                        "platform": platform.platform(),
                        "python": sys.version.split()[0],
                        "qt_platform": app.platformName(),
                        "pyside6": version("PySide6"),
                        "rapidocr": version("rapidocr"),
                        "onnxruntime": version("onnxruntime"),
                        "default_idle_ms": default_idle,
                        "probe_idle_ms": 3000,
                        "all_worker_handles_signaled": True,
                        "results": measurements,
                    }
                ),
                flush=True,
            )
        finally:
            window.close()
            controller.shutdown()
            wait_until(lambda: bool(closed), 7000)
            for info in observations:
                info.close()
            OCRService._IDLE_TIMEOUT_MS = default_idle


if __name__ == "__main__":
    main()
