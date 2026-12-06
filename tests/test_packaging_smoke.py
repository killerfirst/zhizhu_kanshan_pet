import runpy
from pathlib import Path

import pytest
from kanshan_pet.ocr.protocol import ProtocolError, encode_message

validate_output = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "packaging" / "smoke_worker.py")
)["validate_output"]


def _output(second_id="smoke-second"):
    return b"".join(
        encode_message(message)
        for message in (
            {"v": 1, "type": "ready"},
            {"v": 1, "type": "result", "id": "smoke-first", "text": "WORLD"},
            {"v": 1, "type": "result", "id": second_id, "text": "WORLD"},
            {"v": 1, "type": "stopped"},
        )
    )


def test_smoke_accepts_complete_versioned_protocol_frames():
    validate_output(_output())


@pytest.mark.parametrize("stdout", [b"diagnostic\n" + _output(), _output().rstrip(b"\n")])
def test_smoke_rejects_diagnostics_and_truncated_protocol(stdout):
    with pytest.raises(ProtocolError):
        validate_output(stdout)


def test_smoke_rejects_mismatched_ids():
    with pytest.raises(RuntimeError):
        validate_output(_output(second_id="stale"))
