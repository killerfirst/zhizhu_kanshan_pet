"""Play one character GIF at a time on the Qt GUI thread."""

from __future__ import annotations

from PySide6.QtCore import QObject, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBitmap, QImage, QMovie, QPainter, QPixmap, QRegion

from .animation_catalog import AnimationSpec


class AnimationPlayer(QObject):
    frame_ready = Signal()
    finished = Signal(str)
    failed = Signal(str)

    def __init__(self, parent: QObject | None = None, display_size: int = 128) -> None:
        super().__init__(parent)
        self.display_size = display_size
        self.active_name: str | None = None
        self.active_movie: QMovie | None = None
        self.current_pixmap = QPixmap()
        self.hit_region = QRegion()
        self._active_spec: AnimationSpec | None = None
        self._movies: dict[str, QMovie] = {}
        self._frames: dict[tuple[str, int], tuple[QPixmap, QRegion]] = {}
        self._end_of_cycle = QTimer(self)
        self._end_of_cycle.setSingleShot(True)
        self._end_of_cycle.timeout.connect(self._finish_once)
        self._watchdog = QTimer(self)
        self._watchdog.setSingleShot(True)
        self._watchdog.timeout.connect(self._finish_once)

    @property
    def is_playing(self) -> bool:
        return (
            self.active_movie is not None
            and self.active_movie.state() != QMovie.MovieState.NotRunning
        )

    def play(self, name: str, spec: AnimationSpec) -> bool:
        self.stop()
        key = str(spec.path)
        movie = self._movies.get(key)
        if movie is None:
            movie = QMovie(key, parent=self)
            movie.frameChanged.connect(lambda frame, source=movie: self._on_frame(source, frame))
            movie.error.connect(lambda _error, source=movie: self._on_error(source))
            movie.finished.connect(lambda source=movie: self._on_finished(source))
            self._movies[key] = movie
        if not movie.isValid():
            self.failed.emit(name)
            return False
        self.active_name = name
        self.active_movie = movie
        self._active_spec = spec
        movie.jumpToFrame(0)
        movie.start()
        if not spec.repeat:
            self._watchdog.start(spec.max_duration_ms)
        return True

    def stop(self) -> None:
        self._end_of_cycle.stop()
        self._watchdog.stop()
        if self.active_movie is not None:
            self.active_movie.stop()
        self.active_movie = None
        self.active_name = None
        self._active_spec = None
        self.current_pixmap = QPixmap()
        self.hit_region = QRegion()

    def clear(self) -> None:
        """Release all movies and rendered frames when changing outfits or closing."""
        self.stop()
        for movie in self._movies.values():
            movie.setParent(None)
            movie.deleteLater()
        self._movies.clear()
        self._frames.clear()

    def _on_frame(self, movie: QMovie, number: int) -> None:
        if movie is not self.active_movie or self._active_spec is None:
            return
        key = (str(self._active_spec.path), number)
        cached = self._frames.get(key)
        if cached is None:
            source = movie.currentImage()
            if source.isNull():
                return
            canvas = QImage(
                self.display_size, self.display_size, QImage.Format.Format_ARGB32_Premultiplied
            )
            canvas.fill(Qt.GlobalColor.transparent)
            box = self._active_spec.source_box
            available = self.display_size - 12
            factor = min(available / box.width(), available / box.height())
            width = round(box.width() * factor)
            height = round(box.height() * factor)
            x = (self.display_size - width) // 2
            y = self.display_size - 6 - height
            painter = QPainter(canvas)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawImage(QRectF(x, y, width, height), source, QRectF(box))
            painter.end()
            pixmap = QPixmap.fromImage(canvas)
            region = QRegion(QBitmap.fromImage(canvas.createAlphaMask()))
            cached = (pixmap, region)
            self._frames[key] = cached
        self.current_pixmap, self.hit_region = cached
        self.frame_ready.emit()
        if not self._active_spec.repeat and number == movie.frameCount() - 1:
            delay = max(1, movie.nextFrameDelay())
            movie.setPaused(True)
            self._end_of_cycle.start(delay)

    def _finish_once(self) -> None:
        if self.active_name is None:
            return
        name = self.active_name
        self._end_of_cycle.stop()
        self._watchdog.stop()
        if self.active_movie is not None:
            self.active_movie.stop()
        self.active_movie = None
        self.active_name = None
        self._active_spec = None
        self.finished.emit(name)

    def _on_finished(self, movie: QMovie) -> None:
        if movie is not self.active_movie or self._active_spec is None:
            return
        if self._active_spec.repeat:
            movie.start()
        else:
            self._finish_once()

    def _on_error(self, movie: QMovie) -> None:
        if movie is not self.active_movie or self.active_name is None:
            return
        name = self.active_name
        self.stop()
        self.failed.emit(name)
