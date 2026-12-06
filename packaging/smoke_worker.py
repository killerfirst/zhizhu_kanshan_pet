"""Exercise the compiled worker over its real binary pipe protocol."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from kanshan_pet.ocr.protocol import decode_message, encode_message, encode_request


def validate_output(stdout: bytes) -> None:
    messages = [decode_message(line) for line in stdout.splitlines(keepends=True)]
    if [message["type"] for message in messages] != ["ready", "result", "result", "stopped"]:
        raise RuntimeError("unexpected OCR IPC message sequence")
    for message, expected in zip(messages[1:3], ("smoke-first", "smoke-second"), strict=True):
        if message["id"] != expected or "WORLD" not in message["text"].upper():
            raise RuntimeError("compiled OCR worker returned an unexpected synthetic result")


def main() -> int:
    executable = Path(sys.argv[1]).resolve(strict=True)
    sample = (Path(__file__).resolve().parents[1] / "tests/assets/synthetic_world.png").read_bytes()
    requests = b"".join(
        (
            encode_request("smoke-first", sample),
            encode_request("smoke-second", sample),
            encode_message({"v": 1, "type": "shutdown"}),
        )
    )
    completed = subprocess.run(
        [str(executable)],
        input=requests,
        capture_output=True,
        cwd=executable.parent.parent,
        creationflags=subprocess.CREATE_NO_WINDOW,
        timeout=60,
        check=False,
    )
    if completed.returncode:
        raise RuntimeError(f"compiled OCR worker failed (exit {completed.returncode})")
    validate_output(completed.stdout)
    print("Compiled worker: ready, two recognitions, stopped; exit 0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
