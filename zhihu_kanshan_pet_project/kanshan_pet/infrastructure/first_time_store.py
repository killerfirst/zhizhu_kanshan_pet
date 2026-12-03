"""Independent local completion marker for the first-use guide."""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import QSettings, QStandardPaths

logger = logging.getLogger(__name__)
_KEY = "first_time/v1/completed"


class FirstTimeStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = (
            path
            or Path(
                QStandardPaths.writableLocation(
                    QStandardPaths.StandardLocation.AppLocalDataLocation
                )
            )
            / "first_time.ini"
        )

    def _settings(self) -> QSettings:
        return QSettings(str(self.path), QSettings.Format.IniFormat)

    def is_completed(self) -> bool:
        if not self.path.is_file():
            return False
        settings = self._settings()
        value = settings.value(_KEY)
        if settings.status() != QSettings.Status.NoError:
            logger.warning("First-use marker could not be read")
            return False
        return value == "1"

    def mark_completed(self) -> bool:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            settings = self._settings()
            if self.path.exists():
                existing = settings.value(_KEY)
                if settings.status() != QSettings.Status.NoError or existing not in (
                    None,
                    "0",
                    "1",
                ):
                    logger.warning("First-use marker is invalid; leaving it unchanged")
                    return False
            settings.setValue(_KEY, "1")
            settings.sync()
            if settings.status() == QSettings.Status.NoError and self.is_completed():
                return True
        except OSError:
            logger.warning("First-use marker could not be written", exc_info=True)
            return False
        logger.warning("First-use marker could not be written")
        return False
