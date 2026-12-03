"""Versioned, bounded JSON-lines IPC for the persistent OCR worker."""

from __future__ import annotations

import base64
import binascii
import json
from typing import Any

PROTOCOL_VERSION = 1
MAX_IMAGE_BYTES = 32 * 1024 * 1024
MAX_MESSAGE_BYTES = (MAX_IMAGE_BYTES * 4 + 2) // 3 + 4096
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
MESSAGE_TYPES = frozenset(
    {"ready", "startup_error", "recognize", "result", "error", "shutdown", "stopped"}
)


class ProtocolError(ValueError):
    """An IPC frame is malformed, unsupported, or exceeds its size limit."""


def encode_message(message: dict[str, Any]) -> bytes:
    _validate_message_header(message)
    try:
        frame = (json.dumps(message, ensure_ascii=False, separators=(",", ":")) + "\n").encode(
            "utf-8"
        )
    except (TypeError, ValueError) as exc:
        raise ProtocolError(f"message is not JSON serializable: {exc}") from exc
    if len(frame) > MAX_MESSAGE_BYTES:
        raise ProtocolError("message exceeds configured size limit")
    return frame


def decode_message(frame: bytes) -> dict[str, Any]:
    if len(frame) > MAX_MESSAGE_BYTES:
        raise ProtocolError("message exceeds configured size limit")
    if not frame.endswith(b"\n") or frame.count(b"\n") != 1:
        raise ProtocolError("expected exactly one newline-terminated message")
    try:
        message = json.loads(frame[:-1].decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProtocolError(f"invalid JSON message: {exc}") from exc
    _validate_message_header(message)
    return message


def encode_request(request_id: str, png_bytes: bytes) -> bytes:
    if not request_id:
        raise ProtocolError("request id must not be empty")
    if not isinstance(png_bytes, bytes) or not png_bytes.startswith(PNG_SIGNATURE):
        raise ProtocolError("image payload must be PNG bytes")
    if len(png_bytes) > MAX_IMAGE_BYTES:
        raise ProtocolError("image exceeds configured image limit")
    return encode_message(
        {
            "v": PROTOCOL_VERSION,
            "type": "recognize",
            "id": request_id,
            "image": base64.b64encode(png_bytes).decode("ascii"),
        }
    )


def decode_request(message: dict[str, Any]) -> tuple[str, bytes]:
    _validate_message_header(message)
    if message["type"] != "recognize":
        raise ProtocolError("expected recognize request")
    request_id = message.get("id")
    encoded = message.get("image")
    if not isinstance(request_id, str) or not request_id:
        raise ProtocolError("request id must be a non-empty string")
    if not isinstance(encoded, str):
        raise ProtocolError("image must be a Base64 string")
    max_encoded = (MAX_IMAGE_BYTES * 4 + 2) // 3
    if len(encoded) > max_encoded:
        raise ProtocolError("image exceeds configured image limit")
    try:
        png_bytes = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ProtocolError("image is not valid Base64") from exc
    if len(png_bytes) > MAX_IMAGE_BYTES:
        raise ProtocolError("image exceeds configured image limit")
    if not png_bytes.startswith(PNG_SIGNATURE):
        raise ProtocolError("image payload is not a PNG")
    return request_id, png_bytes


def _validate_message_header(message: object) -> None:
    if not isinstance(message, dict):
        raise ProtocolError("message must be a JSON object")
    if message.get("v") != PROTOCOL_VERSION:
        raise ProtocolError("protocol version mismatch")
    if message.get("type") not in MESSAGE_TYPES:
        raise ProtocolError("unknown message type")
