import asyncio
import json
from datetime import UTC, datetime
from uuid import uuid4

import httpx
import pytest
from server.kanshan_api.errors import KnowledgeServiceError
from server.kanshan_api.prompt import build_provider_prompt
from server.kanshan_api.provider.zhihu_agent import ZhihuAgentAdapter


def test_provider_sends_documented_headers_and_single_user_prompt():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["request"] = request
        captured["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "reasoning_content": "private reasoning",
                            "content": "答案",
                        }
                    }
                ]
            },
        )

    adapter = ZhihuAgentAdapter(
        access_secrets=("synthetic-secret",),
        transport=httpx.MockTransport(handler),
    )
    try:
        question = "synthetic confirmed question"
        answer = asyncio.run(adapter.ask(question, uuid4()))
        request = captured["request"]
        body = captured["body"]
    finally:
        asyncio.run(adapter.aclose())

    assert request.method == "POST"
    assert str(request.url) == "https://developer.zhihu.com/v1/chat/completions"
    assert request.headers["Authorization"] == "Bearer synthetic-secret"
    assert int(request.headers["X-Request-Timestamp"]) <= int(datetime.now(UTC).timestamp())
    assert body["stream"] is False
    assert body["model"] == "zhida-thinking-1p5"
    assert body["messages"][0]["content"] == build_provider_prompt(question)
    assert "private reasoning" not in answer.text
    assert answer.text == "答案"


def test_provider_does_not_send_request_when_secret_is_missing():
    calls = []
    adapter = ZhihuAgentAdapter(
        access_secrets=(),
        transport=httpx.MockTransport(lambda request: calls.append(request)),
    )
    try:
        with pytest.raises(KnowledgeServiceError) as raised:
            asyncio.run(adapter.ask("问题", uuid4()))
    finally:
        asyncio.run(adapter.aclose())

    assert raised.value.code == "provider_not_configured"
    assert raised.value.status_code == 503
    assert calls == []


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"choices": []},
        {"choices": [{"message": {"content": "  "}}]},
        {"choices": [{"message": {"content": 42}}]},
    ],
)
def test_provider_rejects_malformed_or_empty_answer(payload):
    adapter = ZhihuAgentAdapter(
        access_secrets=("synthetic-secret",),
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json=payload)),
    )
    try:
        with pytest.raises(KnowledgeServiceError) as raised:
            asyncio.run(adapter.ask("问题", uuid4()))
    finally:
        asyncio.run(adapter.aclose())

    assert raised.value.code == "provider_invalid_response"
    assert raised.value.status_code == 502


@pytest.mark.parametrize(
    ("status_code", "expected_code", "expected_status"),
    [
        (401, "provider_secrets_exhausted", 502),
        (403, "provider_secrets_exhausted", 502),
        (429, "provider_rate_limited", 429),
        (503, "provider_error", 502),
    ],
)
def test_provider_maps_http_errors_without_leaking_body(
    status_code, expected_code, expected_status, caplog
):
    adapter = ZhihuAgentAdapter(
        access_secrets=("synthetic-secret",),
        transport=httpx.MockTransport(
            lambda request: httpx.Response(status_code, text="sensitive upstream body")
        ),
    )
    try:
        with pytest.raises(KnowledgeServiceError) as raised:
            asyncio.run(adapter.ask("问题", uuid4()))
    finally:
        asyncio.run(adapter.aclose())

    assert raised.value.code == expected_code
    assert raised.value.status_code == expected_status
    assert "sensitive upstream body" not in raised.value.message
    assert "synthetic-secret" not in raised.value.message
    if status_code == 503:
        assert "zhihu_provider_error upstream_status=503" in caplog.text
        assert "sensitive upstream body" not in caplog.text
        assert "synthetic-secret" not in caplog.text


def test_provider_maps_timeout_and_never_retries():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        raise httpx.ReadTimeout("upstream timeout", request=request)

    adapter = ZhihuAgentAdapter(
        access_secrets=("synthetic-secret",),
        transport=httpx.MockTransport(handler),
    )
    try:
        with pytest.raises(KnowledgeServiceError) as raised:
            asyncio.run(adapter.ask("问题", uuid4()))
    finally:
        asyncio.run(adapter.aclose())

    assert raised.value.code == "provider_timeout"
    assert raised.value.status_code == 504
    assert len(calls) == 1


def test_provider_rejects_response_over_configured_limit():
    adapter = ZhihuAgentAdapter(
        access_secrets=("synthetic-secret",),
        max_response_bytes=32,
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, content=b'{"answer":"' + b"a" * 64 + b'"}')
        ),
    )
    try:
        with pytest.raises(KnowledgeServiceError) as raised:
            asyncio.run(adapter.ask("问题", uuid4()))
    finally:
        asyncio.run(adapter.aclose())

    assert raised.value.code == "provider_response_too_large"
    assert raised.value.status_code == 502


def test_adapter_close_closes_owned_http_client():
    adapter = ZhihuAgentAdapter(access_secrets=("synthetic-secret",))
    client = adapter._client

    asyncio.run(adapter.aclose())

    assert client.is_closed
