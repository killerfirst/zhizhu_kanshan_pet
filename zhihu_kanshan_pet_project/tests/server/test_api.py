import asyncio
from uuid import uuid4

import httpx
import pytest
import server.kanshan_api.app as app_module
from fastapi import FastAPI
from server.kanshan_api.app import create_app
from server.kanshan_api.errors import KnowledgeServiceError
from server.kanshan_api.provider.zhihu_agent import ZhihuAgentAdapter


class FakeAdapter:
    def __init__(self, result="valid answer", error=None):
        self.result = result
        self.error = error
        self.requests = []
        self.closed = False

    async def ask(self, question, request_id):
        self.requests.append((question, request_id))
        if self.error:
            raise self.error
        return type("ProviderAnswer", (), {"text": self.result})()

    async def aclose(self):
        self.closed = True


def _post(app: FastAPI, body):
    async def request():
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client:
                return await client.post("/v1/answers", json=body)

    return asyncio.run(request())


def _get_health(app: FastAPI):
    async def request():
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client:
                return await client.get("/health")

    return asyncio.run(request())


def test_answers_route_calls_adapter_and_preserves_request_id():
    adapter = FakeAdapter()
    app = create_app(adapter=adapter)
    request_id = uuid4()

    response = _post(
        app,
        {"request_id": str(request_id), "question": "  confirmed question  "},
    )

    assert response.status_code == 200
    assert response.json() == {"request_id": str(request_id), "answer": "valid answer"}
    assert adapter.requests == [("confirmed question", request_id)]
    assert adapter.closed


def test_invalid_request_does_not_call_adapter():
    adapter = FakeAdapter()

    response = _post(create_app(adapter=adapter), {"request_id": "bad", "question": "question"})

    assert response.status_code == 422
    assert adapter.requests == []


def test_overlong_question_does_not_call_adapter():
    adapter = FakeAdapter()

    response = _post(
        create_app(adapter=adapter),
        {"request_id": str(uuid4()), "question": "q" * 4001},
    )

    assert response.status_code == 422
    assert adapter.requests == []


def test_provider_errors_use_safe_stable_response(caplog):
    adapter = FakeAdapter(
        error=KnowledgeServiceError(
            "provider_error", "safe message private-token", status_code=502, retryable=False
        )
    )

    response = _post(
        create_app(adapter=adapter),
        {"request_id": str(uuid4()), "question": "private-question"},
    )

    assert response.status_code == 502
    assert response.json()["error"] == {
        "code": "provider_error",
        "message": "safe message private-token",
        "retryable": False,
    }
    assert "knowledge_service_error code=provider_error status=502 retryable=False" in caplog.text
    assert "private-question" not in caplog.text
    assert "private-token" not in caplog.text
    assert adapter.closed


def test_lifespan_loads_secret_file_once_and_creates_provider(monkeypatch):
    class Store:
        calls = 0

        def load(self):
            self.calls += 1
            return ("synthetic-secret",)

    store = Store()
    monkeypatch.setattr(app_module, "SecretStore", lambda: store, raising=False)
    created = []

    def make_provider(*, access_secrets):
        provider = FakeAdapter()
        provider.access_secrets = access_secrets
        created.append(provider)
        return provider

    monkeypatch.setattr(app_module, "ZhihuAgentAdapter", make_provider)
    app = create_app()

    response = _get_health(app)

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert store.calls == 1
    assert len(created) == 1
    assert created[0].access_secrets == ("synthetic-secret",)
    assert created[0].closed is True


def test_lifespan_with_missing_secrets_stays_healthy_and_answer_reports_unconfigured(
    monkeypatch,
):
    class Store:
        def load(self):
            return ()

    monkeypatch.setattr(app_module, "SecretStore", Store, raising=False)
    app = create_app()

    health = _get_health(app)
    answer = _post(
        app,
        {"request_id": str(uuid4()), "question": "confirmed question"},
    )

    assert health.status_code == 200
    assert answer.status_code == 503
    assert answer.json()["error"]["code"] == "provider_not_configured"


def test_invalid_secret_file_aborts_lifespan_without_leaking_values(monkeypatch):
    class Store:
        def load(self):
            from server.kanshan_api.provider.secret_store import SecretConfigurationError

            raise SecretConfigurationError("invalid config")

    monkeypatch.setattr(app_module, "SecretStore", Store, raising=False)
    app = create_app()

    with pytest.raises(Exception, match="invalid config"):
        _get_health(app)


def test_all_auth_rejections_return_safe_exhaustion_error():
    authorizations = []

    def handler(request):
        authorizations.append(request.headers["Authorization"])
        return httpx.Response(401, text="sensitive upstream response")

    adapter = ZhihuAgentAdapter(
        access_secrets=("synthetic-first", "synthetic-second"),
        transport=httpx.MockTransport(handler),
    )
    response = _post(
        create_app(adapter=adapter),
        {"request_id": str(uuid4()), "question": "confirmed question"},
    )

    assert authorizations == ["Bearer synthetic-first", "Bearer synthetic-second"]
    assert response.status_code == 502
    assert response.json()["error"] == {
        "code": "provider_secrets_exhausted",
        "message": "知乎服务暂时无法处理请求。",
        "retryable": True,
    }
    assert "sensitive upstream response" not in response.text
    assert "synthetic-first" not in response.text
