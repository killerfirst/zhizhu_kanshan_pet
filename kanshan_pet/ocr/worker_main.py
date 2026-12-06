"""Persistent OCR worker process entry point."""

from __future__ import annotations

import contextlib
import json
import math
import os
import sys
from collections.abc import Callable
from typing import BinaryIO, TextIO

from kanshan_pet.infrastructure.runtime_paths import packaged_model_parameters
from kanshan_pet.ocr.protocol import (
    MAX_MESSAGE_BYTES,
    PROTOCOL_VERSION,
    ProtocolError,
    decode_message,
    decode_request,
    encode_message,
)
from kanshan_pet.ocr.structured_text import build_structured_text


def _load_engine():
    from rapidocr import RapidOCR

    params = {
        "Global.log_level": "error",
        "Global.text_score": 0.0,
        "EngineConfig.onnxruntime.use_cuda": False,
        "EngineConfig.onnxruntime.use_dml": False,
        **packaged_model_parameters(),
    }
    return RapidOCR(params=params)


def run_worker(
    input_stream: BinaryIO,
    protocol_stream: BinaryIO,
    diagnostics: TextIO,
    engine_factory: Callable | None = None,
) -> int:
    """Load RapidOCR once, then process versioned requests serially until shutdown."""
    factory = engine_factory or _load_engine
    try:
        with contextlib.redirect_stdout(diagnostics):
            engine = factory()
    except Exception as exc:
        diagnostics.write(f"OCR startup failed: {type(exc).__name__}\n")
        diagnostics.flush()
        _emit(
            protocol_stream,
            {
                "v": PROTOCOL_VERSION,
                "type": "startup_error",
                "code": "model_load_failed",
                "message": "本地 OCR 模型初始化失败",
            },
        )
        return 2

    _emit(protocol_stream, {"v": PROTOCOL_VERSION, "type": "ready"})
    while True:
        raw = input_stream.readline(MAX_MESSAGE_BYTES + 1)
        if not raw:
            return 0
        if len(raw) > MAX_MESSAGE_BYTES:
            if not raw.endswith(b"\n"):
                _discard_rest_of_line(input_stream)
            _emit_error(protocol_stream, None, "message_too_large", "IPC 消息超过大小限制")
            continue
        try:
            message = decode_message(raw)
        except ProtocolError:
            _emit_error(protocol_stream, _extract_id(raw), "protocol_error", "IPC 消息格式无效")
            continue

        if message["type"] == "shutdown":
            _emit(protocol_stream, {"v": PROTOCOL_VERSION, "type": "stopped"})
            return 0
        try:
            request_id, png_bytes = decode_request(message)
        except ProtocolError:
            _emit_error(
                protocol_stream,
                message.get("id"),
                "invalid_request",
                "OCR 请求无效或图片数据不可用",
            )
            continue

        try:
            with contextlib.redirect_stdout(diagnostics):
                result = engine(png_bytes)
            raw_texts = getattr(result, "txts", None) or ()
            raw_scores = getattr(result, "scores", None) or ()
            if len(raw_texts) != len(raw_scores):
                raise ValueError("RapidOCR text and score counts do not match")
            items = []
            for raw_text, raw_score in zip(raw_texts, raw_scores, strict=True):
                item_text = str(raw_text).strip()
                score = float(raw_score)
                if not math.isfinite(score) or not 0.0 <= score <= 1.0:
                    raise ValueError("RapidOCR returned an invalid line score")
                if item_text:
                    items.append({"text": item_text, "score": score})
            text = "\n".join(item["text"] for item in items)
            try:
                structured_text = build_structured_text(
                    text,
                    tuple(raw_texts),
                    getattr(result, "boxes", None),
                )
            except Exception as exc:
                diagnostics.write(f"structured text generation failed: {type(exc).__name__}\n")
                diagnostics.flush()
                structured_text = text
            _emit(
                protocol_stream,
                {
                    "v": PROTOCOL_VERSION,
                    "type": "result",
                    "id": request_id,
                    "text": text,
                    "structured_text": structured_text,
                    "items": items,
                },
            )
        except Exception as exc:
            diagnostics.write(f"OCR request failed: {type(exc).__name__}\n")
            diagnostics.flush()
            _emit_error(
                protocol_stream,
                request_id,
                "recognition_failed",
                "本次图片识别失败，请重新截图后重试",
            )


def _emit(stream: BinaryIO, message: dict) -> None:
    stream.write(encode_message(message))
    stream.flush()


def _emit_error(stream: BinaryIO, request_id, code: str, message: str) -> None:
    _emit(
        stream,
        {
            "v": PROTOCOL_VERSION,
            "type": "error",
            "id": request_id,
            "code": code,
            "message": message,
        },
    )


def _extract_id(raw: bytes):
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    if isinstance(payload, dict) and isinstance(payload.get("id"), str):
        return payload["id"]
    return None


def _discard_rest_of_line(stream: BinaryIO) -> None:
    while True:
        remainder = stream.readline(MAX_MESSAGE_BYTES + 1)
        if not remainder or remainder.endswith(b"\n"):
            return


def _reserve_protocol_stdout() -> BinaryIO:
    """Keep protocol output on the original pipe and redirect fd 1 diagnostics to stderr."""
    protocol_fd = os.dup(sys.stdout.fileno())
    protocol_stream = os.fdopen(protocol_fd, "wb", buffering=0)
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    sys.stdout = sys.stderr
    return protocol_stream


def main() -> int:
    protocol_stream = _reserve_protocol_stdout()
    # RapidOCR's validated Windows worker path initializes Qt's GUI runtime
    # before constructing the engine, even though the worker creates no UI.
    from PySide6.QtGui import QGuiApplication

    application = QGuiApplication.instance() or QGuiApplication([])
    try:
        return run_worker(sys.stdin.buffer, protocol_stream, sys.stderr)
    finally:
        protocol_stream.close()
        del application


if __name__ == "__main__":
    raise SystemExit(main())
