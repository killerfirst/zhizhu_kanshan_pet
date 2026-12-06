"""Nuitka console-subsystem executable for the QProcess OCR worker."""

from kanshan_pet.ocr.worker_main import main

if __name__ == "__main__":
    raise SystemExit(main())
