"""PySide6 desktop entry point."""

from __future__ import annotations

import sys
from collections.abc import Sequence

from PySide6.QtWidgets import QApplication

from kanshan_pet.ui.pet_window import PetWindow


def main(argv: Sequence[str] | None = None) -> int:
    """Start one desktop pet window and run the Qt event loop."""
    application = QApplication(list(argv) if argv is not None else sys.argv)
    window = PetWindow()
    window.show()
    return application.exec()
