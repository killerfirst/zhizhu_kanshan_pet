import base64

import pytest
from kanshan_pet.ocr.protocol import (
    MAX_IMAGE_BYTES,
    ProtocolError,
    decode_message,
    decode_request,
    encode_message,
    encode_request,
)


def test_request_round_trips_in_memory_png_with_task_id():
    png = b"\x89PNG\r\n\x1a\nsynthetic-png-bytes"

    frame = encode_request("task-123", png)
    decoded = decode_request(decode_message(frame))

    assert decoded == ("task-123", png)
    assert frame.endswith(b"\n")


def test_message_round_trip_preserves_unicode_result():
    message = {"v": 1, "type": "result", "id": "task-1", "text": "屏幕问题"}

    assert decode_message(encode_message(message)) == message


def test_result_round_trip_accepts_optional_structured_text_without_protocol_upgrade():
    message = {
        "v": 1,
        "type": "result",
        "id": "task-structured",
        "text": "原始行顺序",
        "structured_text": "按版式排列",
    }

    assert decode_message(encode_message(message)) == message
    assert message["v"] == 1


def test_message_round_trip_preserves_per_line_scores():
    message = {
        "v": 1,
        "type": "result",
        "id": "task-1",
        "text": "第一行\n第二行",
        "items": [
            {"text": "第一行", "score": 0.91},
            {"text": "第二行", "score": 0.78},
        ],
    }

    assert decode_message(encode_message(message)) == message


@pytest.mark.parametrize(
    "frame",
    [b"{bad json}\n", b'{"v":9,"type":"ready"}\n', b'{"v":1}\n', b"{}\n{}\n"],
)
def test_protocol_rejects_malformed_or_wrong_version_messages(frame):
    with pytest.raises(ProtocolError):
        decode_message(frame)


def test_request_rejects_missing_id_and_invalid_base64():
    with pytest.raises(ProtocolError):
        decode_request({"v": 1, "type": "recognize", "id": "", "image": "aGk="})
    with pytest.raises(ProtocolError):
        decode_request({"v": 1, "type": "recognize", "id": "t", "image": "%%"})


def test_request_enforces_png_and_json_message_size_limits(monkeypatch):
    monkeypatch.setattr("kanshan_pet.ocr.protocol.MAX_IMAGE_BYTES", 8)
    monkeypatch.setattr("kanshan_pet.ocr.protocol.MAX_MESSAGE_BYTES", 64)

    with pytest.raises(ProtocolError, match="image.*limit"):
        encode_request("t", b"\x89PNG\r\n\x1a\nx")
    with pytest.raises(ProtocolError, match="message.*limit"):
        encode_message({"v": 1, "type": "ready", "padding": "x" * 100})


def test_request_rejects_decoded_base64_over_limit(monkeypatch):
    monkeypatch.setattr("kanshan_pet.ocr.protocol.MAX_IMAGE_BYTES", 2)
    encoded = base64.b64encode(b"123").decode("ascii")
    payload = {"v": 1, "type": "recognize", "id": "t", "image": encoded}

    with pytest.raises(ProtocolError, match="image.*limit"):
        decode_request(payload)


def test_maximum_png_size_is_bounded():
    assert MAX_IMAGE_BYTES == 32 * 1024 * 1024
