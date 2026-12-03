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


def test_idle_reaps_and_restarts_only_on_next_request(qt_app, tmp_path, monkeypatch):
    from kanshan_pet.ocr.service import OCRState

    monkeypatch.setattr(OCRService, "_IDLE_TIMEOUT_MS", 30, raising=False)
    service = OCRService(
        worker_program=sys.executable, worker_args=["-u", str(_fake_worker(tmp_path))]
    )
    states = QSignalSpy(service.state_changed)
    results = QSignalSpy(service.result_ready)
    stopped = QSignalSpy(service.stopped)
    first = "00000000-0000-0000-0000-000000000041"
    second = "00000000-0000-0000-0000-000000000042"
    try:
        assert service.process_id == 0
        assert service.recognize(first, _frame())
        assert results.wait(5000)
        pid = service.process_id
        assert pid > 0
        while service.state is not OCRState.STOPPED:
            assert states.wait(5000)
        assert service.process_id == 0
        assert stopped.count() == 0
        assert service.recognize(second, _frame())
        assert results.wait(5000)
        assert results.at(1)[0] == second
        assert service.process_id > 0
    finally:
        service.shutdown()
        if not stopped.count():
            assert stopped.wait(5000)


def test_ready_queue_dispatches_each_request_once(qt_app, tmp_path):
    service = OCRService(
        worker_program=sys.executable, worker_args=["-u", str(_fake_worker(tmp_path))]
    )
    ready = QSignalSpy(service.ready)
    results = QSignalSpy(service.result_ready)
    failed = QSignalSpy(service.failed)
    stopped = QSignalSpy(service.stopped)
    first = "00000000-0000-0000-0000-000000000051"
    second = "00000000-0000-0000-0000-000000000052"
    try:
        service.start()
        assert ready.wait(5000)
        assert service.recognize(first, _frame())
        assert service.recognize(second, _frame())
        while results.count() < 2 and not failed.count():
            assert results.wait(5000)
        assert [results.at(i)[0] for i in range(results.count())] == [first, second]
        assert not failed.count()
    finally:
        service.shutdown()
        assert stopped.wait(5000)


def test_request_during_idle_shutdown_waits_for_old_pid(qt_app, tmp_path, monkeypatch):
    from kanshan_pet.ocr.service import OCRState

    monkeypatch.setattr(OCRService, "_IDLE_TIMEOUT_MS", 30)
    service = OCRService(
        worker_program=sys.executable, worker_args=["-u", str(_fake_worker(tmp_path))]
    )
    first = "00000000-0000-0000-0000-000000000061"
    second = "00000000-0000-0000-0000-000000000062"
    results = QSignalSpy(service.result_ready)
    stopped = QSignalSpy(service.stopped)
    observations = []

    def on_state(state):
        if state is OCRState.SHUTTING_DOWN and len(observations) == 0:
            observations.append(service.process_id)
            assert service.recognize(second, _frame())
            observations.append(service.process_id)
        elif state is OCRState.STARTING and observations:
            observations.append(service.process_id)

    service.state_changed.connect(on_state)
    try:
        assert service.recognize(first, _frame())
        assert results.wait(5000)
        original_pid = service.process_id
        assert results.wait(5000)
        assert results.at(1)[0] == second
        assert observations == [original_pid, original_pid, 0]
        assert service._restart_budget == 1
        assert not stopped.count()
    finally:
        service.shutdown()
        if not stopped.count():
            assert stopped.wait(5000)


def test_cancel_starting_request_does_not_dispatch_and_reaps_after_ready(
    qt_app, tmp_path, monkeypatch
):
    from kanshan_pet.ocr.service import OCRState

    monkeypatch.setattr(OCRService, "_IDLE_TIMEOUT_MS", 30)
    worker = _fake_worker(tmp_path)
    service = OCRService(worker_program=sys.executable, worker_args=["-u", str(worker)])
    states = QSignalSpy(service.state_changed)
    ready = QSignalSpy(service.ready)
    results = QSignalSpy(service.result_ready)
    failures = QSignalSpy(service.failed)
    stopped = QSignalSpy(service.stopped)
    task = "00000000-0000-0000-0000-000000000071"
    try:
        assert service.recognize(task, _frame())
        assert service.state is OCRState.STARTING
        assert service.cancel(task)
        assert ready.wait(5000)
        assert not service._request_timer.isActive()
        while service.state is not OCRState.STOPPED:
            assert states.wait(5000)
        assert not results.count()
        assert not failures.count()
        assert service.process_id == 0
    finally:
        service.shutdown()
        assert stopped.count() == 1


def test_shutdown_while_starting_and_processing_reaps_even_unresponsive_worker(qt_app, tmp_path):
    from kanshan_pet.ocr.service import OCRState

    worker = tmp_path / "stuck_worker.py"
    worker.write_text(
        "import time, json\n"
        "print(json.dumps({'v': 1, 'type': 'ready'}), flush=True)\n"
        "time.sleep(60)\n",
        encoding="utf-8",
    )
    for wait_for_ready in (False, True):
        service = OCRService(
            worker_program=sys.executable, worker_args=["-u", str(worker)], shutdown_timeout_ms=100
        )
        stopped = QSignalSpy(service.stopped)
        ready = QSignalSpy(service.ready)
        failures = QSignalSpy(service.failed)
        results = QSignalSpy(service.result_ready)
        assert service.recognize("00000000-0000-0000-0000-000000000081", _frame())
        if wait_for_ready:
            assert ready.wait(5000)
            assert service._request_timer.isActive()
        else:
            assert service.state is OCRState.STARTING
        service.shutdown()
        assert stopped.count() or stopped.wait(5000)
        assert service.process_id == 0
        assert stopped.count() == 1
        assert not failures.count() and not results.count()


def test_failed_to_start_recovery_is_bounded_and_shutdown_completes(qt_app, tmp_path):
    from kanshan_pet.ocr.service import OCRState

    service = OCRService(worker_program=str(tmp_path / "missing.exe"))
    states = QSignalSpy(service.state_changed)
    failures = QSignalSpy(service.failed)
    stopped = QSignalSpy(service.stopped)
    try:
        assert service.recognize("00000000-0000-0000-0000-000000000091", _frame())
        while [states.at(i)[0] for i in range(states.count())].count(OCRState.FAILED) < 2:
            assert states.wait(5000)
        assert service.process_id == 0
        assert failures.count() == 1
        assert service._restart_budget == 0
    finally:
        service.shutdown()
        assert stopped.count() == 1


def test_cancelled_inflight_request_drains_before_idle_and_dispatches_pending(
    qt_app, tmp_path, monkeypatch
):
    from kanshan_pet.ocr.service import OCRState
    from PySide6.QtCore import QEventLoop, QTimer

    monkeypatch.setattr(OCRService, "_IDLE_TIMEOUT_MS", 30)
    gate = tmp_path / "release"
    worker = tmp_path / "gated_worker.py"
    worker.write_text(
        "import json, pathlib, sys, time\n"
        f"gate = pathlib.Path({str(gate)!r})\n"
        "print(json.dumps({'v': 1, 'type': 'ready'}), flush=True)\n"
        "for line in sys.stdin:\n"
        " msg = json.loads(line)\n"
        " if msg['type'] == 'shutdown': break\n"
        " while not gate.exists(): time.sleep(0.01)\n"
        " print(json.dumps({'v': 1, 'type': 'result', "
        "'id': msg['id'], 'text': 'ok'}), flush=True)\n",
        encoding="utf-8",
    )
    service = OCRService(worker_program=sys.executable, worker_args=["-u", str(worker)])
    first = "00000000-0000-0000-0000-000000000101"
    second = "00000000-0000-0000-0000-000000000102"
    ready = QSignalSpy(service.ready)
    results = QSignalSpy(service.result_ready)
    failures = QSignalSpy(service.failed)
    stopped = QSignalSpy(service.stopped)
    states = QSignalSpy(service.state_changed)
    try:
        assert service.recognize(first, _frame())
        assert ready.wait(5000)
        pid = service.process_id
        assert service.cancel(first)
        assert service.recognize(second, _frame())
        # Cross several idle deadlines while the cancelled response is gated.
        loop = QEventLoop()
        QTimer.singleShot(120, loop.quit)
        loop.exec()
        assert service.state is OCRState.READY and service.process_id == pid
        assert not results.count() and not failures.count()
        gate.touch()
        assert results.wait(5000)
        assert results.count() == 1 and results.at(0)[0] == second
        while service.state is not OCRState.STOPPED:
            assert states.wait(5000)
        assert service.process_id == 0 and not failures.count()
    finally:
        gate.touch()
        service.shutdown()
        if not stopped.count():
            assert stopped.wait(5000)


def test_worker_process_id_is_actual_interpreter_and_forced_shutdown_reaps_it(qt_app, tmp_path):
    import os

    worker = tmp_path / "actual_pid_worker.py"
    pid_path = tmp_path / "worker.pid"
    worker.write_text(
        "import json, os, pathlib, time\n"
        f"pathlib.Path({str(pid_path)!r}).write_text(str(os.getpid()))\n"
        "print(json.dumps({'v': 1, 'type': 'ready'}), flush=True)\n"
        "time.sleep(60)\n",
        encoding="utf-8",
    )
    service = OCRService(
        worker_program=sys.executable, worker_args=["-u", str(worker)], shutdown_timeout_ms=100
    )
    ready = QSignalSpy(service.ready)
    stopped = QSignalSpy(service.stopped)
    try:
        assert service.recognize("00000000-0000-0000-0000-000000000111", _frame())
        assert ready.wait(5000)
        pid = int(pid_path.read_text())
        assert pid == service.process_id and pid != os.getpid()
        service.shutdown()
        assert stopped.wait(5000)
        assert service.process_id == 0
    finally:
        service.shutdown()
        if not stopped.count():
            assert stopped.wait(5000)
