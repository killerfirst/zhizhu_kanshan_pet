"""PySide6 desktop entry point."""

from __future__ import annotations

import sys
from collections.abc import Sequence

from PySide6.QtWidgets import QApplication

from kanshan_pet.application.app_controller import AppController
from kanshan_pet.infrastructure.first_time_store import FirstTimeStore
from kanshan_pet.ui.desktop_theme import install_application_font
from kanshan_pet.ui.pet_window import PetWindow


def main(argv: Sequence[str] | None = None) -> int:
    """Start one desktop pet window and run the Qt event loop."""
    application = QApplication(list(argv) if argv is not None else sys.argv)
    install_application_font(application)
    application.setOrganizationName("ZhihuKanshanPet")
    application.setApplicationName("ZhihuKanshanPet")
    application.setQuitOnLastWindowClosed(False)
    controller = AppController()
    controller.start()
    controller.shutdown_complete.connect(application.quit)
    application.aboutToQuit.connect(controller.shutdown)
    window = PetWindow(controller)
    window.show()
    window.start_desktop_ui()
    window.offer_first_time_guide(FirstTimeStore())
    return application.exec()
