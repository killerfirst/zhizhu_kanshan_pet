import io
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from kanshan_pet.ocr.protocol import encode_message, encode_request
from kanshan_pet.ocr.worker_main import _load_engine, run_worker

PNG = b"\x89PNG\r\n\x1a\nsynthetic"


class FakeEngine:
    def __init__(self):
        self.calls = []

    def __call__(self, image):
        self.calls.append(image)
        if image.endswith(b"broken"):
            raise ValueError("bad image")
        return SimpleNamespace(txts=("合成文字", "second line"), scores=(0.91, 0.78))


def test_worker_loads_engine_once_and_handles_multiple_requests():
    instances = []

    def engine_factory():
        engine = FakeEngine()
        instances.append(engine)
        return engine

    frames = b"".join(
        [
            encode_request("first", PNG),
            encode_request("second", PNG),
            encode_message({"v": 1, "type": "shutdown"}),
        ]
    )
    output = io.BytesIO()
    diagnostics = io.StringIO()

    exit_code = run_worker(io.BytesIO(frames), output, diagnostics, engine_factory)

    messages = [json.loads(line) for line in output.getvalue().splitlines()]
    assert exit_code == 0
    assert len(instances) == 1
    assert instances[0].calls == [PNG, PNG]
    assert [item["type"] for item in messages] == ["ready", "result", "result", "stopped"]
    assert [item["id"] for item in messages[1:3]] == ["first", "second"]
    assert messages[1]["text"] == "合成文字\nsecond line"
    assert messages[1]["items"] == [
        {"text": "合成文字", "score": 0.91},
        {"text": "second line", "score": 0.78},
    ]
    assert messages[1]["structured_text"] == messages[1]["text"]


def test_worker_reorders_structured_text_without_changing_raw_lines_or_scores():
    def engine(_image):
        return SimpleNamespace(
            txts=("bottom", "top"),
            scores=(0.91, 0.78),
            boxes=(
                [[0, 30], [40, 30], [40, 45], [0, 45]],
                [[0, 0], [40, 0], [40, 15], [0, 15]],
            ),
        )

    frames = encode_request("ordered", PNG) + encode_message({"v": 1, "type": "shutdown"})
    output = io.BytesIO()

    exit_code = run_worker(io.BytesIO(frames), output, io.StringIO(), lambda: engine)

    messages = [json.loads(line) for line in output.getvalue().splitlines()]
    result = messages[1]
    assert exit_code == 0
    assert result["text"] == "bottom\ntop"
    assert result["items"] == [
        {"text": "bottom", "score": 0.91},
        {"text": "top", "score": 0.78},
    ]
    assert result["structured_text"] == "top\nbottom"


def test_worker_keeps_text_and_boxes_aligned_when_ocr_contains_blank_items():
    def engine(_image):
        return SimpleNamespace(
            txts=("  ", "bottom", "top"),
            scores=(0.1, 0.91, 0.78),
            boxes=(
                [[0, 60], [40, 60], [40, 75], [0, 75]],
                [[0, 30], [40, 30], [40, 45], [0, 45]],
                [[0, 0], [40, 0], [40, 15], [0, 15]],
            ),
        )

    frames = encode_request("blank-item", PNG) + encode_message({"v": 1, "type": "shutdown"})
    output = io.BytesIO()

    exit_code = run_worker(io.BytesIO(frames), output, io.StringIO(), lambda: engine)

    result = json.loads(output.getvalue().splitlines()[1])
    assert exit_code == 0
    assert result["text"] == "bottom\ntop"
    assert result["items"] == [
        {"text": "bottom", "score": 0.91},
        {"text": "top", "score": 0.78},
    ]
    assert result["structured_text"] == "top\nbottom"


def test_worker_structuring_exception_falls_back_and_worker_continues(monkeypatch):
    import kanshan_pet.ocr.worker_main as worker_main

    monkeypatch.setattr(
        worker_main,
        "build_structured_text",
        lambda *_args: (_ for _ in ()).throw(RuntimeError("synthetic layout failure")),
    )
    engine = FakeEngine()
    frames = (
        encode_request("first", PNG)
        + encode_request("second", PNG)
        + encode_message({"v": 1, "type": "shutdown"})
    )
    output = io.BytesIO()
    diagnostics = io.StringIO()

    exit_code = run_worker(io.BytesIO(frames), output, diagnostics, lambda: engine)

    messages = [json.loads(line) for line in output.getvalue().splitlines()]
    assert exit_code == 0
    assert [message["type"] for message in messages] == ["ready", "result", "result", "stopped"]
    assert [message["structured_text"] for message in messages[1:3]] == [
        "合成文字\nsecond line",
        "合成文字\nsecond line",
    ]
    assert all(json.loads(line) for line in output.getvalue().decode().splitlines())
    assert "structured text generation failed: RuntimeError" in diagnostics.getvalue()


def test_worker_reports_bad_image_as_request_error_and_continues():
    engine = FakeEngine()
    bad_png = b"\x89PNG\r\n\x1a\nbroken"
    frames = encode_request("bad", bad_png) + encode_message({"v": 1, "type": "shutdown"})
    output = io.BytesIO()

    exit_code = run_worker(io.BytesIO(frames), output, io.StringIO(), lambda: engine)

    messages = [json.loads(line) for line in output.getvalue().splitlines()]
    assert exit_code == 0
    assert [item["type"] for item in messages] == ["ready", "error", "stopped"]
    assert messages[1]["id"] == "bad"
    assert messages[1]["code"] == "recognition_failed"
    assert engine.calls == [bad_png]


@pytest.mark.parametrize(
    ("texts", "scores"),
    [(("first", "second"), (0.9,)), (("first",), (float("nan"),)), (("first",), (1.2,))],
)
def test_worker_rejects_mismatched_or_invalid_scores(texts, scores):
    def engine(_image):
        return SimpleNamespace(txts=texts, scores=scores)

    frames = encode_request("bad-score", PNG) + encode_message({"v": 1, "type": "shutdown"})
    output = io.BytesIO()

    exit_code = run_worker(io.BytesIO(frames), output, io.StringIO(), lambda: engine)

    messages = [json.loads(line) for line in output.getvalue().splitlines()]
    assert exit_code == 0
    assert [message["type"] for message in messages] == ["ready", "error", "stopped"]
    assert messages[1]["id"] == "bad-score"
    assert messages[1]["code"] == "recognition_failed"


def test_worker_engine_uses_zero_internal_score_filter(monkeypatch):
    import rapidocr

    captured = {}

    def fake_engine(*, params):
        captured.update(params)
        return object()

    monkeypatch.setattr(rapidocr, "RapidOCR", fake_engine)

    _load_engine()

    assert captured["Global.text_score"] == 0.0


def test_worker_startup_failure_is_explicit():
    output = io.BytesIO()
    diagnostics = io.StringIO()

    def fail_start():
        raise RuntimeError("synthetic startup failure")

    exit_code = run_worker(io.BytesIO(), output, diagnostics, fail_start)

    message = json.loads(output.getvalue())
    assert exit_code != 0
    assert message["type"] == "startup_error"
    assert message["code"] == "model_load_failed"
    assert "RuntimeError" in diagnostics.getvalue()
    assert "synthetic startup failure" not in output.getvalue().decode()


def test_real_worker_uses_one_process_for_consecutive_local_ocr(qt_app):
    sample = Path(__file__).parent / "assets" / "synthetic_world.png"
    image_bytes = sample.read_bytes()
    frames = b"".join(
        [
            encode_request("synthetic-1", image_bytes),
            encode_request("synthetic-2", image_bytes),
            encode_message({"v": 1, "type": "shutdown"}),
        ]
    )

    worker_environment = os.environ.copy()
    # Qt's offscreen platform makes RapidOCR return an empty image on Windows;
    # the real GUI launch does not set this test-only override.
    worker_environment.pop("QT_QPA_PLATFORM", None)
    if sys.platform == "win32":
        worker_environment["QT_QPA_PLATFORM"] = "windows"
    completed = subprocess.run(
        [sys.executable, "-m", "kanshan_pet.ocr.worker_main"],
        input=frames,
        capture_output=True,
        env=worker_environment,
        timeout=90,
        check=False,
    )

    messages = [json.loads(line) for line in completed.stdout.splitlines()]
    results = [message for message in messages if message["type"] == "result"]
    assert completed.returncode == 0, completed.stderr.decode("utf-8", "replace")
    assert [message["type"] for message in messages] == [
        "ready",
        "result",
        "result",
        "stopped",
    ]
    assert [message["id"] for message in results] == ["synthetic-1", "synthetic-2"]
    assert "WORLD" in results[0]["text"]
    assert "456" in results[0]["text"]
    assert results[0]["text"] == results[1]["text"]
    assert results[0]["items"] == results[1]["items"]
    assert "WORLD" in results[0]["items"][0]["text"]
    assert all(0.0 <= item["score"] <= 1.0 for item in results[0]["items"])
    assert "\n".join(item["text"] for item in results[0]["items"]) == results[0]["text"]
