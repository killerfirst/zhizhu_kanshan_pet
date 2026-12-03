from kanshan_pet.application.ports import CaptureCancelled, CaptureCompleted, CaptureFailure
from kanshan_pet.capture.capture_service import CaptureService
from kanshan_pet.ui.capture_overlay import CaptureOverlay
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor, QImage, QPixmap
from PySide6.QtTest import QSignalSpy, QTest


class FakeScreen:
    def __init__(self, *, valid=True):
        self.valid = valid
        self.image = QImage(100, 80, QImage.Format.Format_RGB32)
        self.image.fill(QColor("#1478b8"))

    def geometry(self):
        return QRect(0, 0, 100, 80)

    def devicePixelRatio(self):
        return 1.0

    def grabWindow(self, window=0):
        return QPixmap.fromImage(self.image) if self.valid else QPixmap()


def test_capture_completes_once_with_image_frame(qt_app):
    overlays = []
    service = CaptureService(
        screen_provider=lambda: FakeScreen(),
        overlay_factory=lambda screen: overlays.append(CaptureOverlay(screen)) or overlays[-1],
    )
    handle = service.capture()
    spy = QSignalSpy(handle.completed)
    qt_app.processEvents()
    QTest.mousePress(overlays[0], Qt.MouseButton.LeftButton, pos=QPoint(0, 0))
    QTest.mouseRelease(overlays[0], Qt.MouseButton.LeftButton, pos=QPoint(99, 79))
    qt_app.processEvents()

    assert spy.count() == 1
    result = spy.at(0)[0]
    assert isinstance(result, CaptureCompleted)
    assert not result.frame.image.isNull()
    assert result.frame.image.width() <= 100
    assert result.frame.image.height() <= 80
    assert result.frame.screen_geometry == QRect(0, 0, 100, 80)
    service.shutdown()


def test_cancel_is_idempotent_and_never_returns_image(qt_app):
    service = CaptureService(screen_provider=lambda: FakeScreen())
    handle = service.capture()
    spy = QSignalSpy(handle.completed)
    qt_app.processEvents()

    assert handle.cancel() is True
    assert handle.cancel() is False
    qt_app.processEvents()

    assert spy.count() == 1
    assert isinstance(spy.at(0)[0], CaptureCancelled)
    service.shutdown()


def test_capture_failure_is_explicit(qt_app):
    service = CaptureService(screen_provider=lambda: FakeScreen(valid=False))
    handle = service.capture()
    spy = QSignalSpy(handle.completed)
    qt_app.processEvents()

    assert spy.count() == 1
    result = spy.at(0)[0]
    assert isinstance(result, CaptureFailure)
    assert result.message
    service.shutdown()


def test_missing_screen_failure_reaches_subscriber_and_allows_retry(qt_app):
    screens = iter((None, FakeScreen()))
    service = CaptureService(screen_provider=lambda: next(screens))
    try:
        failed = QSignalSpy(service.capture().completed)
        qt_app.processEvents()
        assert failed.count() == 1
        assert isinstance(failed.at(0)[0], CaptureFailure)
        retry = service.capture()
        finished = QSignalSpy(retry.completed)
        qt_app.processEvents()
        assert retry.cancel()
        assert isinstance(finished.at(0)[0], CaptureCancelled)
    finally:
        service.shutdown()


def test_replacing_pending_failed_capture_cancels_old_and_releases_handles(qt_app):
    from kanshan_pet.capture.capture_service import CaptureHandle

    screens = iter((None, FakeScreen()))
    service = CaptureService(screen_provider=lambda: next(screens))
    try:
        old = service.capture()
        old_result = QSignalSpy(old.completed)
        new = service.capture()
        new_result = QSignalSpy(new.completed)
        qt_app.processEvents()
        assert old_result.count() == 1
        assert isinstance(old_result.at(0)[0], CaptureCancelled)
        assert new.cancel()
        assert new_result.count() == 1
        assert isinstance(new_result.at(0)[0], CaptureCancelled)
        assert not service.findChildren(CaptureHandle)
    finally:
        service.shutdown()
