import asyncio
import json
from uuid import uuid4

import httpx
import pytest
from server.kanshan_api.errors import KnowledgeServiceError
from server.kanshan_api.prompt import build_provider_messages
from server.kanshan_api.provider.zhihu_agent import ZhihuAgentAdapter


def _answer():
    return httpx.Response(
        200,
        json={"choices": [{"message": {"content": "valid answer"}}]},
    )


def test_provider_tries_next_secret_after_auth_rejection_then_stops_on_success():
    authorization = []
    messages = []

    def handler(request):
        authorization.append(request.headers["Authorization"])
        messages.append(json.loads(request.content)["messages"])
        if len(authorization) == 1:
            return httpx.Response(401, text="private upstream details")
        return _answer()

    adapter = ZhihuAgentAdapter(
        access_secrets=("synthetic-first", "synthetic-second", "synthetic-third"),
        transport=httpx.MockTransport(handler),
    )
    try:
        result = asyncio.run(adapter.ask("confirmed question", uuid4()))
    finally:
        asyncio.run(adapter.aclose())

    assert authorization == ["Bearer synthetic-first", "Bearer synthetic-second"]
    assert messages == [build_provider_messages("confirmed question")] * 2
    assert result.text == "valid answer"


def test_provider_exhausts_each_of_five_secrets_after_auth_rejection():
    authorization = []

    def handler(request):
        authorization.append(request.headers["Authorization"])
        return httpx.Response(403, text="sensitive response")

    secrets = tuple(f"synthetic-secret-{index}" for index in range(5))
    adapter = ZhihuAgentAdapter(
        access_secrets=secrets,
        transport=httpx.MockTransport(handler),
    )
    try:
        with pytest.raises(KnowledgeServiceError) as raised:
            asyncio.run(adapter.ask("confirmed question", uuid4()))
    finally:
        asyncio.run(adapter.aclose())

    assert authorization == [f"Bearer {secret}" for secret in secrets]
    assert raised.value.code == "provider_secrets_exhausted"
    assert raised.value.status_code == 502
    assert raised.value.retryable is True
    assert "sensitive response" not in str(raised.value)
    assert all(secret not in str(raised.value) for secret in secrets)


@pytest.mark.parametrize(
    ("outcome", "expected_code", "expected_status"),
    [
        ("rate_limit", "provider_rate_limited", 429),
        ("server_error", "provider_error", 502),
        ("network_error", "provider_unavailable", 502),
        ("timeout", "provider_timeout", 504),
        ("invalid_answer", "provider_invalid_response", 502),
    ],
)
def test_non_auth_provider_errors_stop_without_trying_next_secret(
    outcome, expected_code, expected_status
):
    calls = []

    def handler(request):
        calls.append(request)
        if outcome == "rate_limit":
            return httpx.Response(429, text="private upstream details")
        if outcome == "server_error":
            return httpx.Response(503, text="private upstream details")
        if outcome == "network_error":
            raise httpx.ConnectError("private network details", request=request)
        if outcome == "timeout":
            raise httpx.ReadTimeout("private timeout details", request=request)
        return httpx.Response(200, json={"choices": [{"message": {"content": " "}}]})

    adapter = ZhihuAgentAdapter(
        access_secrets=("synthetic-first", "synthetic-second"),
        transport=httpx.MockTransport(handler),
    )
    try:
        with pytest.raises(KnowledgeServiceError) as raised:
            asyncio.run(adapter.ask("confirmed question", uuid4()))
    finally:
        asyncio.run(adapter.aclose())

    assert len(calls) == 1
    assert raised.value.code == expected_code
    assert raised.value.status_code == expected_status
    assert "private" not in str(raised.value)
    assert raised.value.__cause__ is None


def test_cancelling_provider_attempt_does_not_start_next_secret():
    async def scenario():
        started = asyncio.Event()
        calls = []

        async def handler(request):
            calls.append(request.headers["Authorization"])
            started.set()
            await asyncio.Event().wait()

        adapter = ZhihuAgentAdapter(
            access_secrets=("synthetic-first", "synthetic-second"),
            transport=httpx.MockTransport(handler),
        )
        task = asyncio.create_task(adapter.ask("confirmed question", uuid4()))
        await asyncio.wait_for(started.wait(), timeout=1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        await adapter.aclose()
        return calls

    assert asyncio.run(scenario()) == ["Bearer synthetic-first"]


def test_provider_absolute_attempt_deadline_stops_without_trying_next_secret():
    async def scenario():
        calls = []

        async def handler(request):
            calls.append(request.headers["Authorization"])
            await asyncio.Event().wait()

        adapter = ZhihuAgentAdapter(
            access_secrets=("synthetic-first", "synthetic-second"),
            transport=httpx.MockTransport(handler),
            attempt_timeout_seconds=0.05,
        )
        try:
            with pytest.raises(KnowledgeServiceError) as raised:
                await adapter.ask("confirmed question", uuid4())
            return calls, raised.value
        finally:
            await adapter.aclose()

    calls, error = asyncio.run(scenario())
    assert calls == ["Bearer synthetic-first"]
    assert error.code == "provider_timeout"
    assert error.status_code == 504
    assert error.__cause__ is None


def test_malformed_content_length_is_a_stable_provider_error_without_fallback():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(
            200,
            headers={"content-length": "malformed"},
            json={"choices": [{"message": {"content": "valid answer"}}]},
        )

    adapter = ZhihuAgentAdapter(
        access_secrets=("synthetic-first", "synthetic-second"),
        transport=httpx.MockTransport(handler),
    )
    try:
        with pytest.raises(KnowledgeServiceError) as raised:
            asyncio.run(adapter.ask("confirmed question", uuid4()))
    finally:
        asyncio.run(adapter.aclose())

    assert len(calls) == 1
    assert raised.value.code == "provider_invalid_response"
    assert raised.value.status_code == 502


def test_concurrent_provider_requests_start_from_first_secret_independently():
    async def scenario():
        first_attempts = []
        second_attempts = []
        both_started = asyncio.Event()

        async def handler(request):
            body = json.loads(request.content)
            question = body["messages"][1]["content"]
            if request.headers["Authorization"] == "Bearer synthetic-first":
                first_attempts.append(question)
                if len(first_attempts) == 2:
                    both_started.set()
                await asyncio.wait_for(both_started.wait(), timeout=1)
                return httpx.Response(401)
            second_attempts.append(question)
            return _answer()

        adapter = ZhihuAgentAdapter(
            access_secrets=("synthetic-first", "synthetic-second"),
            transport=httpx.MockTransport(handler),
        )
        try:
            return (
                await asyncio.gather(
                    adapter.ask("question one", uuid4()),
                    adapter.ask("question two", uuid4()),
                ),
                first_attempts,
                second_attempts,
            )
        finally:
            await adapter.aclose()

    answers, first_attempts, second_attempts = asyncio.run(scenario())

    assert len(first_attempts) == 2
    assert len(second_attempts) == 2
    assert {answer.text for answer in answers} == {"valid answer"}
