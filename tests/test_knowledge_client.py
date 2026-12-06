import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from uuid import uuid4

import httpx
from kanshan_pet.domain.intent_advice import Intent, compose_question_text
from kanshan_pet.domain.question import QuestionContext
from kanshan_pet.infrastructure import knowledge_client as knowledge_module
from kanshan_pet.infrastructure import runtime_paths
from kanshan_pet.infrastructure.knowledge_client import KnowledgeClient
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtTest import QSignalSpy


def _context():
    return QuestionContext(source_task_id=uuid4(), text="synthetic confirmed question")


def _wait(spy, signal):
    if spy.count() > 0:
        return True
    loop = QEventLoop()
    signal.connect(loop.quit)
    QTimer.singleShot(3000, loop.quit)
    loop.exec()
    return spy.count() > 0


def _finish(client, spy):
    client.close()
    assert _wait(spy, client.closed)
    assert not client.is_running


def test_knowledge_client_posts_only_confirmed_question_and_task_id(qt_app):
    captured = {}

    def handler(request):
        captured["url"] = str(request.url)
        captured["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={"request_id": captured["body"]["request_id"], "answer": "valid answer"},
        )

    client = KnowledgeClient(
        base_url="http://127.0.0.1:8123",
        transport=httpx.MockTransport(handler),
    )
    answers = QSignalSpy(client.answer_ready)
    failures = QSignalSpy(client.failed)
    context = _context()

    assert client.ask(context, context.source_task_id)
    assert _wait(answers, client.answer_ready)
    _finish(client, QSignalSpy(client.closed))

    assert captured["url"] == "http://127.0.0.1:8123/v1/answers"
    assert captured["body"] == {
        "request_id": str(context.source_task_id),
        "question": context.text,
    }
    assert set(captured["body"]) == {"request_id", "question"}
    assert failures.count() == 0
    assert answers.at(0)[0] == str(context.source_task_id)
    assert answers.at(0)[1].text == "valid answer"


def test_knowledge_client_reads_portable_config_and_rejects_invalid_config(
    qt_app, monkeypatch, tmp_path
):
    monkeypatch.setattr(runtime_paths, "distribution_root", lambda: tmp_path)
    monkeypatch.delenv("KNOWLEDGE_API_BASE_URL", raising=False)
    config = tmp_path / "knowledge_service.json"
    config.write_text('{"base_url":"https://knowledge.example.test"}', encoding="utf-8")
    calls = []

    def handler(request):
        calls.append(str(request.url))
        return httpx.Response(
            200, json={"request_id": json.loads(request.content)["request_id"], "answer": "ok"}
        )

    transport = httpx.MockTransport(handler)
    client = KnowledgeClient(transport=transport)
    answers = QSignalSpy(client.answer_ready)
    assert client.ask(_context())
    assert _wait(answers, client.answer_ready)
    _finish(client, QSignalSpy(client.closed))
    assert calls == ["https://knowledge.example.test/v1/answers"]

    config.write_text(
        '{"base_url":"http://knowledge.example.test:18888","allow_insecure_http":true}',
        encoding="utf-8",
    )
    client = KnowledgeClient(transport=transport)
    answers = QSignalSpy(client.answer_ready)
    assert client.ask(_context())
    assert _wait(answers, client.answer_ready)
    _finish(client, QSignalSpy(client.closed))
    assert calls[-1] == "http://knowledge.example.test:18888/v1/answers"

    config.write_text("invalid", encoding="utf-8")
    client = KnowledgeClient(transport=transport)
    failures = QSignalSpy(client.failed)
    assert client.ask(_context())
    assert _wait(failures, client.failed)
    _finish(client, QSignalSpy(client.closed))
    assert failures.at(0)[1].code == "invalid_service_config"
    assert len(calls) == 2


def test_composed_review_keeps_v1_text_only_payload(qt_app):
    captured = []

    def handler(request):
        body = json.loads(request.content)
        captured.append(body)
        return httpx.Response(200, json={"request_id": body["request_id"], "answer": "ok"})

    client = KnowledgeClient(
        base_url="http://127.0.0.1:8123", transport=httpx.MockTransport(handler)
    )
    context = QuestionContext(
        source_task_id=uuid4(),
        text=compose_question_text("已审阅材料", Intent.SIMPLE_EXPLAIN, "为什么？"),
        answer_mode="fast",
    )
    answers = QSignalSpy(client.answer_ready)
    assert captured == []
    assert client.ask(context, context.source_task_id)
    assert _wait(answers, client.answer_ready)
    _finish(client, QSignalSpy(client.closed))
    assert captured == [
        {"request_id": str(context.source_task_id), "question": context.text, "answer_mode": "fast"}
    ]


def test_knowledge_client_maps_http_error_without_exposing_body(qt_app):
    client = KnowledgeClient(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(502, text="sensitive provider response")
        )
    )
    failures = QSignalSpy(client.failed)

    client.ask(_context())
    assert _wait(failures, client.failed)
    _finish(client, QSignalSpy(client.closed))

    error = failures.at(0)[1]
    assert error.code == "knowledge_service_error"
    assert "sensitive provider response" not in str(error)


def test_knowledge_client_preserves_safe_exhausted_secrets_error(qt_app):
    client = KnowledgeClient(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                502,
                json={
                    "error": {
                        "code": "provider_secrets_exhausted",
                        "message": "safe failure",
                        "retryable": True,
                    }
                },
            )
        )
    )
    failures = QSignalSpy(client.failed)

    assert client.ask(_context())
    assert _wait(failures, client.failed)
    _finish(client, QSignalSpy(client.closed))

    assert failures.at(0)[1].code == "provider_secrets_exhausted"
    assert str(failures.at(0)[1]) == "知识服务未能完成请求。"
    assert "safe failure" not in str(failures.at(0)[1])


def test_knowledge_client_rejects_mismatched_response_id(qt_app):
    client = KnowledgeClient(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                200, json={"request_id": str(uuid4()), "answer": "wrong task"}
            )
        )
    )
    failures = QSignalSpy(client.failed)

    client.ask(_context())
    assert _wait(failures, client.failed)
    _finish(client, QSignalSpy(client.closed))

    assert failures.at(0)[1].code == "invalid_service_response"


def test_knowledge_client_maps_invalid_json_and_timeout(qt_app):
    for transport, expected in [
        (
            httpx.MockTransport(lambda request: httpx.Response(200, content=b"not-json")),
            "invalid_service_response",
        ),
        (
            httpx.MockTransport(
                lambda request: (_ for _ in ()).throw(httpx.ReadTimeout("timeout", request=request))
            ),
            "knowledge_timeout",
        ),
    ]:
        client = KnowledgeClient(transport=transport)
        failures = QSignalSpy(client.failed)
        assert client.ask(_context())
        assert _wait(failures, client.failed)
        _finish(client, QSignalSpy(client.closed))
        assert failures.at(0)[1].code == expected


def test_knowledge_client_reuses_one_worker_and_closes_it(qt_app):
    client = KnowledgeClient(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                200,
                json={"request_id": json.loads(request.content)["request_id"], "answer": "ok"},
            )
        )
    )
    answers = QSignalSpy(client.answer_ready)

    first = _context()
    second = _context()
    assert client.ask(first)
    assert _wait(answers, client.answer_ready)
    worker = client.worker_identity
    assert client.ask(second)
    assert _wait(answers, client.answer_ready)
    assert client.worker_identity == worker

    closed = QSignalSpy(client.closed)
    client.close()
    assert _wait(closed, client.closed)
    assert not client.is_running
    assert not client.ask(_context())


def test_knowledge_client_uses_deployment_base_url_from_environment(qt_app, monkeypatch):
    captured = []
    monkeypatch.setenv("KNOWLEDGE_API_BASE_URL", "https://knowledge.example.test")
    client = KnowledgeClient(
        transport=httpx.MockTransport(
            lambda request: (
                captured.append(str(request.url))
                or httpx.Response(
                    200,
                    json={"request_id": json.loads(request.content)["request_id"], "answer": "ok"},
                )
            )
        )
    )
    answers = QSignalSpy(client.answer_ready)

    assert client.ask(_context())
    assert _wait(answers, client.answer_ready)
    _finish(client, QSignalSpy(client.closed))

    assert captured == ["https://knowledge.example.test/v1/answers"]


def test_knowledge_client_bypasses_environment_proxy_only_for_local_http(qt_app, monkeypatch):
    original_client = httpx.AsyncClient
    observed = []

    def capture_client(*args, **kwargs):
        observed.append(kwargs.get("trust_env", True))
        return original_client(*args, **kwargs)

    monkeypatch.setattr(knowledge_module.httpx, "AsyncClient", capture_client)
    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            json={"request_id": json.loads(request.content)["request_id"], "answer": "ok"},
        )
    )
    for base_url in (
        "http://127.0.0.1:8000",
        "http://localhost:8000",
        "http://[::1]:8000",
        "https://knowledge.example.test",
    ):
        client = KnowledgeClient(base_url=base_url, transport=transport)
        answers = QSignalSpy(client.answer_ready)
        assert client.ask(_context())
        assert _wait(answers, client.answer_ready)
        _finish(client, QSignalSpy(client.closed))

    assert observed == [False, False, False, True]


def test_knowledge_client_reaches_loopback_service_with_proxy_configured(qt_app, monkeypatch):
    class AnswerHandler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            payload = json.dumps({"request_id": body["request_id"], "answer": "local answer"})
            encoded = payload.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def log_message(self, _format, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), AnswerHandler)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:1")
    monkeypatch.delenv("NO_PROXY", raising=False)
    client = KnowledgeClient(base_url=f"http://127.0.0.1:{server.server_port}")
    try:
        answers = QSignalSpy(client.answer_ready)
        failures = QSignalSpy(client.failed)
        assert client.ask(_context())
        assert _wait(answers, client.answer_ready)
        assert answers.at(0)[1].text == "local answer"
        assert failures.count() == 0
    finally:
        _finish(client, QSignalSpy(client.closed))
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
        assert not thread.is_alive()


def test_knowledge_client_enforces_total_request_deadline(qt_app):
    async def handler(_request):
        await asyncio.Event().wait()

    client = KnowledgeClient(
        transport=httpx.MockTransport(handler),
        response_timeout_seconds=0.05,
    )
    failures = QSignalSpy(client.failed)

    assert client.ask(_context())
    assert _wait(failures, client.failed)
    _finish(client, QSignalSpy(client.closed))

    assert failures.at(0)[1].code == "knowledge_timeout"


def test_knowledge_client_default_deadline_covers_five_bounded_provider_attempts(qt_app):
    client = KnowledgeClient()

    assert client._response_timeout_seconds == 305.0

    client.close()


def test_knowledge_client_cancel_closes_in_flight_transport_without_late_result(qt_app):
    started = threading.Event()
    cancelled = threading.Event()

    async def handler(_request):
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()

    client = KnowledgeClient(transport=httpx.MockTransport(handler))
    context = _context()
    answers = QSignalSpy(client.answer_ready)
    failures = QSignalSpy(client.failed)

    assert client.ask(context)
    assert started.wait(1)
    assert client.cancel(context.source_task_id)
    assert cancelled.wait(1)

    closed = QSignalSpy(client.closed)
    client.close()
    assert _wait(closed, client.closed)
    assert answers.count() == 0
    assert failures.count() == 0


def test_non_object_http_error_emits_failure_and_allows_retry(qt_app):
    replies = iter((httpx.Response(502, json=[]), httpx.Response(502, json={"error": "bad"})))
    client = KnowledgeClient(transport=httpx.MockTransport(lambda _: next(replies)))
    failures = QSignalSpy(client.failed)
    try:
        assert client.ask(_context())
        assert _wait(failures, client.failed)
        assert failures.at(0)[1].code == "knowledge_service_error"
        retry = QSignalSpy(client.failed)
        assert client.ask(_context())
        assert _wait(retry, client.failed)
        assert failures.count() == 2
    finally:
        _finish(client, QSignalSpy(client.closed))


def test_malformed_http_error_payload_maps_without_raising(qt_app):
    from kanshan_pet.infrastructure.knowledge_client import _service_error

    for payload in (None, [], "sensitive body", {"error": ["secret"]}):
        error = _service_error(payload)
        assert error.code == "knowledge_service_error"
        assert not error.retryable
        assert "sensitive" not in str(error) and "secret" not in str(error)
