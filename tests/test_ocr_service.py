import sys

from kanshan_pet.application.ports import ImageFrame
from kanshan_pet.ocr.service import OCRService
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QSignalSpy


def _frame():
    image = QImage(16, 12, QImage.Format.Format_RGB32)
    image.fill(QColor("white"))
    return ImageFrame(image, image.rect())


def _fake_worker(tmp_path):
    worker = tmp_path / "fake_worker.py"
    worker.write_text(
        "import json, sys\n"
        "def emit(value): print(json.dumps(value), flush=True)\n"
        "emit({'v': 1, 'type': 'ready'})\n"
        "for line in sys.stdin:\n"
        " msg = json.loads(line)\n"
        " if msg['type'] == 'shutdown': emit({'v': 1, 'type': 'stopped'}); break\n"
        " if msg['type'] == 'recognize':\n"
        "  emit({'v': 1, 'type': 'result', 'id': msg['id'],\n"
        "       'text': 'synthetic text'})\n",
        encoding="utf-8",
    )
    return worker


def test_qprocess_worker_recognizes_asynchronously_and_reuses_process(qt_app, tmp_path):
    worker = _fake_worker(tmp_path)
    service = OCRService(worker_program=sys.executable, worker_args=["-u", str(worker)])
    task_one = "00000000-0000-0000-0000-000000000001"
    task_two = "00000000-0000-0000-0000-000000000002"
    ready = QSignalSpy(service.ready)
    result = QSignalSpy(service.result_ready)

    assert service.recognize(task_one, _frame()) is True
    assert ready.wait(5000)
    assert result.wait(5000)
    assert result.at(0)[0] == task_one
    assert result.at(0)[1].text == "synthetic text"
    assert service.state.name == "READY"

    assert service.recognize(task_two, _frame()) is True
    assert result.wait(5000)
    assert result.at(1)[0] == task_two
    assert result.at(1)[1].text == "synthetic text"
    assert service.process_id > 0
    stopped = QSignalSpy(service.stopped)
    service.shutdown()
    assert stopped.wait(5000)
    assert service.process_id == 0


def test_qprocess_worker_passes_line_scores_into_ocr_result(qt_app, tmp_path):
    worker = tmp_path / "scored_worker.py"
    worker.write_text(
        "import json, sys\n"
        "def emit(value): print(json.dumps(value), flush=True)\n"
        "emit({'v': 1, 'type': 'ready'})\n"
        "for line in sys.stdin:\n"
        " msg = json.loads(line)\n"
        " if msg['type'] == 'shutdown': emit({'v': 1, 'type': 'stopped'}); break\n"
        " if msg['type'] == 'recognize':\n"
        "  emit({'v': 1, 'type': 'result', 'id': msg['id'], 'text': 'line',\n"
        "       'items': [{'text': 'line', 'score': 0.73}]})\n",
        encoding="utf-8",
    )
    service = OCRService(worker_program=sys.executable, worker_args=["-u", str(worker)])
    task_id = "00000000-0000-0000-0000-000000000031"
    result = QSignalSpy(service.result_ready)

    assert service.recognize(task_id, _frame())
    assert result.wait(5000)
    assert result.at(0)[1].items[0].text == "line"
    assert result.at(0)[1].items[0].score == 0.73

    stopped = QSignalSpy(service.stopped)
    service.shutdown()
    assert stopped.wait(5000)


def test_qprocess_worker_passes_optional_structured_text_into_ocr_result(qt_app, tmp_path):
    worker = tmp_path / "structured_worker.py"
    worker.write_text(
        "import json, sys\n"
        "def emit(value): print(json.dumps(value), flush=True)\n"
        "emit({'v': 1, 'type': 'ready'})\n"
        "for line in sys.stdin:\n"
        " msg = json.loads(line)\n"
        " if msg['type'] == 'shutdown': emit({'v': 1, 'type': 'stopped'}); break\n"
        " if msg['type'] == 'recognize':\n"
        "  emit({'v': 1, 'type': 'result', 'id': msg['id'], 'text': '原始顺序',\n"
        "       'structured_text': '结构化顺序',\n"
        "       'items': [{'text': '原始顺序', 'score': 0.87}]})\n",
        encoding="utf-8",
    )
    service = OCRService(worker_program=sys.executable, worker_args=["-u", str(worker)])
    task_id = "00000000-0000-0000-0000-000000000032"
    result = QSignalSpy(service.result_ready)

    assert service.recognize(task_id, _frame())
    assert result.wait(5000)
    received = result.at(0)[1]
    assert str(received.task_id) == task_id
    assert received.text == "原始顺序"
    assert received.structured_text == "结构化顺序"
    assert received.items[0].score == 0.87

    stopped = QSignalSpy(service.stopped)
    service.shutdown()
    assert stopped.wait(5000)


def test_qprocess_shutdown_is_idempotent_and_reaps_worker(qt_app, tmp_path):
    worker = _fake_worker(tmp_path)
    service = OCRService(worker_program=sys.executable, worker_args=["-u", str(worker)])
    service.start()
    ready = QSignalSpy(service.ready)
    if not ready.count():
        assert ready.wait(5000)

    stopped = QSignalSpy(service.stopped)
    service.shutdown()
    service.shutdown()
    assert stopped.wait(5000)
    assert service.process_id == 0


def test_cancelled_active_request_is_drained_without_emitting_stale_result(qt_app, tmp_path):
    worker = _fake_worker(tmp_path)
    service = OCRService(worker_program=sys.executable, worker_args=["-u", str(worker)])
    first = "00000000-0000-0000-0000-000000000011"
    second = "00000000-0000-0000-0000-000000000012"
    results = QSignalSpy(service.result_ready)
    failures = QSignalSpy(service.failed)
    ready = QSignalSpy(service.ready)

    assert service.recognize(first, _frame())
    assert service.recognize(second, _frame())
    assert ready.wait(5000)
    assert service.cancel(first)
    assert results.wait(5000)
    assert results.count() == 1
    assert results.at(0)[0] == second
    assert failures.count() == 0

    stopped = QSignalSpy(service.stopped)
    service.shutdown()
    assert stopped.wait(5000)


def test_timed_out_worker_is_reaped_and_restarted_once(qt_app, tmp_path):
    worker = tmp_path / "recovering_worker.py"
    state = tmp_path / "launch_count"
    worker.write_text(
        "import json, pathlib, sys, time\n"
        f"state = pathlib.Path({str(state)!r})\n"
        "count = int(state.read_text()) if state.exists() else 0\n"
        "state.write_text(str(count + 1))\n"
        "def emit(value): print(json.dumps(value), flush=True)\n"
        "emit({'v': 1, 'type': 'ready'})\n"
        "for line in sys.stdin:\n"
        " msg = json.loads(line)\n"
        " if msg['type'] == 'shutdown': emit({'v': 1, 'type': 'stopped'}); break\n"
        " if count == 0: time.sleep(1)\n"
        " emit({'v': 1, 'type': 'result', 'id': msg['id'], 'text': 'recovered'})\n",
        encoding="utf-8",
    )
    service = OCRService(
        worker_program=sys.executable,
        worker_args=["-u", str(worker)],
        request_timeout_ms=100,
    )
    task_one = "00000000-0000-0000-0000-000000000021"
    task_two = "00000000-0000-0000-0000-000000000022"
    failures = QSignalSpy(service.failed)
    results = QSignalSpy(service.result_ready)
    ready = QSignalSpy(service.ready)

    assert service.recognize(task_one, _frame())
    assert ready.wait(5000)
    restarted = QSignalSpy(service.ready)
    assert failures.wait(5000)
    assert failures.at(0)[0] == task_one
    assert restarted.wait(5000)
    assert state.read_text(encoding="utf-8") == "2"

    assert service.recognize(task_two, _frame())
    assert results.wait(5000)
    assert results.at(0)[0] == task_two
    assert results.at(0)[1].text == "recovered"

    stopped = QSignalSpy(service.stopped)
    service.shutdown()
    assert stopped.wait(5000)
