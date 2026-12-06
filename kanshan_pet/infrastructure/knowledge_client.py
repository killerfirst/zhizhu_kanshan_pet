"""Asynchronous HTTP client for the project's FastAPI knowledge service."""

from __future__ import annotations

import asyncio
import json
import threading
from concurrent.futures import Future
from urllib.parse import urlsplit
from uuid import UUID

import httpx
from PySide6.QtCore import QObject, Signal

from kanshan_pet.domain.question import Answer, KnowledgeError, QuestionContext
from kanshan_pet.domain.task import TaskId
from kanshan_pet.infrastructure.runtime_paths import knowledge_base_url

MAX_RESPONSE_BYTES = 1024 * 1024
DEFAULT_RESPONSE_TIMEOUT_SECONDS = 305.0


class KnowledgeClientError(KnowledgeError):
    """Compatibility name for the sanitized domain error emitted by this adapter."""


def _service_error(payload: object) -> KnowledgeClientError:
    error = payload.get("error", {}) if isinstance(payload, dict) else {}
    code = error.get("code") if isinstance(error, dict) else None
    retryable = error.get("retryable", False) if isinstance(error, dict) else False
    if not isinstance(code, str) or not code.isidentifier():
        code = "knowledge_service_error"
    return KnowledgeClientError(code, "知识服务未能完成请求。", bool(retryable))


class KnowledgeClient(QObject):
    """Own one asyncio loop and HTTPX client for the application lifetime."""

    answer_ready = Signal(str, object)
    failed = Signal(str, object)
    closed = Signal()

    def __init__(
        self,
        base_url: str | None = None,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        parent: QObject | None = None,
        max_response_bytes: int = MAX_RESPONSE_BYTES,
        response_timeout_seconds: float = DEFAULT_RESPONSE_TIMEOUT_SECONDS,
    ) -> None:
        super().__init__(parent)
        self._configuration_error = False
        try:
            self._base_url = knowledge_base_url(base_url)
            parsed_url = urlsplit(self._base_url)
        except ValueError:
            self._configuration_error = True
            self._base_url = ""
            parsed_url = urlsplit("")
        self._trust_env = not (
            parsed_url.scheme == "http" and parsed_url.hostname in {"127.0.0.1", "localhost", "::1"}
        )
        self._transport = transport
        self._max_response_bytes = max_response_bytes
        self._response_timeout_seconds = response_timeout_seconds
        self._loop = asyncio.new_event_loop()
        self._thread: threading.Thread | None = None
        self._worker_identity: int | None = None
        self._client: httpx.AsyncClient | None = None
        self._closed = False
        self._futures: dict[str, Future] = {}
        self._lock = threading.Lock()

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    @property
    def worker_identity(self) -> int | None:
        return self._worker_identity

    def start(self) -> None:
        if self._closed or self._thread is not None:
            return
        self._thread = threading.Thread(
            target=self._run_loop,
            name="kanshan-knowledge-http",
            daemon=False,
        )
        self._thread.start()

    def ask(self, context: QuestionContext, task_id: TaskId | None = None) -> bool:
        if self._closed:
            return False
        self.start()
        identifier = str(task_id or context.source_task_id)
        future = asyncio.run_coroutine_threadsafe(
            self._perform_ask(context, UUID(identifier)), self._loop
        )
        with self._lock:
            if self._closed:
                future.cancel()
                return False
            self._futures[identifier] = future
        future.add_done_callback(
            lambda completed, key=identifier: self._remove_future(key, completed)
        )
        return True

    def cancel(self, task_id: TaskId | str) -> bool:
        with self._lock:
            future = self._futures.get(str(task_id))
        return future.cancel() if future is not None else False

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        with self._lock:
            futures = tuple(self._futures.values())
        for future in futures:
            future.cancel()
        if self._thread is None:
            self._loop.close()
            self.closed.emit()
            return
        self._loop.call_soon_threadsafe(lambda: asyncio.create_task(self._shutdown_loop()))

    async def _perform_ask(self, context: QuestionContext, task_id: TaskId) -> None:
        try:
            async with asyncio.timeout(self._response_timeout_seconds):
                await self._perform_request(context, task_id)
        except TimeoutError:
            self.failed.emit(
                str(task_id),
                KnowledgeClientError("knowledge_timeout", "等待回答超时，请稍后重试。", True),
            )

    async def _perform_request(self, context: QuestionContext, task_id: TaskId) -> None:
        if self._configuration_error:
            self.failed.emit(
                str(task_id),
                KnowledgeClientError("invalid_service_config", "知识服务地址配置无效。", False),
            )
            return
        client = self._client
        if client is None:
            self.failed.emit(
                str(task_id), KnowledgeClientError("client_unavailable", "知识服务暂不可用。", True)
            )
            return
        try:
            payload = {"request_id": str(task_id), "question": context.text}
            if context.answer_mode is not None:
                payload["answer_mode"] = context.answer_mode
            async with client.stream(
                "POST",
                f"{self._base_url}/v1/answers",
                json=payload,
            ) as response:
                content_length = response.headers.get("content-length")
                if content_length:
                    try:
                        too_large = int(content_length) > self._max_response_bytes
                    except ValueError:
                        too_large = False
                    if too_large:
                        raise KnowledgeClientError(
                            "invalid_service_response", "知识服务返回内容超出限制。"
                        )
                chunks: list[bytes] = []
                total = 0
                async for chunk in response.aiter_bytes():
                    total += len(chunk)
                    if total > self._max_response_bytes:
                        raise KnowledgeClientError(
                            "invalid_service_response", "知识服务返回内容超出限制。"
                        )
                    chunks.append(chunk)
            if response.is_error:
                payload = json.loads(b"".join(chunks))
                raise _service_error(payload)
            try:
                payload = json.loads(b"".join(chunks))
                response_id = UUID(payload["request_id"])
                answer = Answer(task_id=response_id, text=payload["answer"])
            except (ValueError, KeyError, TypeError, json.JSONDecodeError):
                raise KnowledgeClientError(
                    "invalid_service_response", "知识服务返回了无法识别的回答。"
                ) from None
            if response_id != task_id:
                raise KnowledgeClientError(
                    "invalid_service_response", "知识服务返回了无法识别的回答。"
                )
            self.answer_ready.emit(str(task_id), answer)
        except KnowledgeClientError as exc:
            self.failed.emit(str(task_id), exc)
        except httpx.TimeoutException:
            self.failed.emit(
                str(task_id),
                KnowledgeClientError("knowledge_timeout", "等待回答超时，请稍后重试。", True),
            )
        except (httpx.HTTPError, httpx.InvalidURL, json.JSONDecodeError):
            self.failed.emit(
                str(task_id),
                KnowledgeClientError("knowledge_service_error", "知识服务暂不可用。", True),
            )

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._worker_identity = threading.get_ident()
        self._client = httpx.AsyncClient(
            transport=self._transport,
            timeout=httpx.Timeout(self._response_timeout_seconds, connect=5.0),
            trust_env=self._trust_env,
        )
        self._loop.run_forever()
        pending = asyncio.all_tasks(self._loop)
        for task in pending:
            task.cancel()
        if pending:
            self._loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
        if self._client is not None:
            self._loop.run_until_complete(self._client.aclose())
        self._loop.close()
        self.closed.emit()

    async def _shutdown_loop(self) -> None:
        current = asyncio.current_task()
        pending = [task for task in asyncio.all_tasks() if task is not current]
        for task in pending:
            task.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        self._loop.stop()

    def _remove_future(self, task_id: str, future: Future) -> None:
        with self._lock:
            if self._futures.get(task_id) is future:
                self._futures.pop(task_id, None)
