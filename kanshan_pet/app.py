"""Minimal PySide6 desktop entry point."""

from __future__ import annotations

import sys
from collections.abc import Sequence

from PySide6.QtWidgets import QApplication, QLabel, QWidget


def main(argv: Sequence[str] | None = None) -> int:
    """Start the placeholder desktop window and run the Qt event loop."""
    application = QApplication(list(argv) if argv is not None else sys.argv)
    window = QWidget()
    window.setWindowTitle("看山截图桌宠")
    window.setMinimumSize(320, 180)
    label = QLabel("看山截图桌宠工程骨架已就绪", parent=window)
    label.setGeometry(16, 16, 288, 32)
    window.show()
    return application.exec()
