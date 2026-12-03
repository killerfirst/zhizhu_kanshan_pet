"""HTTP adapter for the Zhihu Direct Answer chat completion endpoint."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass
from uuid import UUID

import httpx

from ..contracts import AnswerMode
from ..errors import KnowledgeServiceError
from ..prompt import build_provider_messages

ZHIHU_AGENT_URL = "https://developer.zhihu.com/v1/chat/completions"
DEFAULT_MODEL = "zhida-thinking-1p5"
ANSWER_MODELS = {"fast": "zhida-fast-1p5", "deep": DEFAULT_MODEL}
MAX_RESPONSE_BYTES = 1024 * 1024
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ProviderAnswer:
    text: str


class ZhihuAgentAdapter:
    """Own one async HTTP client and normalize provider responses to final text."""

    def __init__(
        self,
        *,
        access_secrets: tuple[str, ...] = (),
        model: str = DEFAULT_MODEL,
        transport: httpx.AsyncBaseTransport | None = None,
        max_response_bytes: int = MAX_RESPONSE_BYTES,
        attempt_timeout_seconds: float = 60.0,
    ) -> None:
        self._access_secrets = tuple(access_secrets)
        self._model = model
        self._max_response_bytes = max_response_bytes
        self._attempt_timeout_seconds = attempt_timeout_seconds
        self._client = httpx.AsyncClient(
            transport=transport,
            timeout=httpx.Timeout(60.0, connect=5.0),
        )

    async def ask(
        self, question: str, request_id: UUID, *, answer_mode: AnswerMode | None = None
    ) -> ProviderAnswer:
        del request_id  # The provider contract has no request ID field.
        if not self._access_secrets:
            raise KnowledgeServiceError("provider_not_configured", "知乎服务尚未配置。", 503, False)

        payload = {
            "model": ANSWER_MODELS[answer_mode] if answer_mode is not None else self._model,
            "messages": build_provider_messages(question, answer_mode=answer_mode),
            "stream": False,
        }
        for secret in self._access_secrets:
            try:
                async with asyncio.timeout(self._attempt_timeout_seconds):
                    async with self._client.stream(
                        "POST",
                        ZHIHU_AGENT_URL,
                        headers={
                            "Authorization": f"Bearer {secret}",
                            "X-Request-Timestamp": str(int(time.time())),
                            "Content-Type": "application/json",
                        },
                        json=payload,
                    ) as response:
                        if response.status_code in {401, 403}:
                            continue
                        if response.status_code == 429:
                            raise KnowledgeServiceError(
                                "provider_rate_limited", "知乎服务当前请求受限。", 429, True
                            )
                        if response.is_error:
                            logger.warning(
                                "zhihu_provider_error upstream_status=%s",
                                response.status_code,
                            )
                            raise KnowledgeServiceError(
                                "provider_error", "知乎服务暂时无法处理请求。", 502, False
                            )
                        content_length = response.headers.get("content-length")
                        if content_length:
                            try:
                                parsed_content_length = int(content_length)
                            except ValueError:
                                raise KnowledgeServiceError(
                                    "provider_invalid_response",
                                    "知乎服务返回了无法识别的响应。",
                                    502,
                                    False,
                                ) from None
                            if parsed_content_length > self._max_response_bytes:
                                raise KnowledgeServiceError(
                                    "provider_response_too_large",
                                    "知乎服务返回内容超出限制。",
                                    502,
                                    False,
                                )
                        chunks: list[bytes] = []
                        total = 0
                        async for chunk in response.aiter_bytes():
                            total += len(chunk)
                            if total > self._max_response_bytes:
                                raise KnowledgeServiceError(
                                    "provider_response_too_large",
                                    "知乎服务返回内容超出限制。",
                                    502,
                                    False,
                                )
                            chunks.append(chunk)
            except KnowledgeServiceError:
                raise
            except TimeoutError:
                raise KnowledgeServiceError(
                    "provider_timeout", "等待知乎回答超时，请稍后重试。", 504, True
                ) from None
            except httpx.TimeoutException:
                raise KnowledgeServiceError(
                    "provider_timeout", "等待知乎回答超时，请稍后重试。", 504, True
                ) from None
            except httpx.HTTPError:
                raise KnowledgeServiceError(
                    "provider_unavailable", "暂时无法连接知乎服务。", 502, True
                ) from None

            try:
                body = json.loads(b"".join(chunks))
                message = body["choices"][0]["message"]
                answer = message["content"]
                if not isinstance(answer, str) or not answer.strip():
                    raise ValueError("empty answer")
            except (ValueError, KeyError, IndexError, TypeError):
                raise KnowledgeServiceError(
                    "provider_invalid_response", "知乎服务返回了无法识别的回答。", 502, False
                ) from None
            return ProviderAnswer(text=answer.strip())

        raise KnowledgeServiceError(
            "provider_secrets_exhausted", "知乎服务暂时无法处理请求。", 502, True
        )

    async def aclose(self) -> None:
        await self._client.aclose()
