"""FastAPI application for the desktop knowledge service."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .contracts import AnswerRequest, AnswerResponse, ErrorResponse
from .errors import KnowledgeServiceError
from .provider.secret_store import SecretStore
from .provider.zhihu_agent import ZhihuAgentAdapter

logger = logging.getLogger(__name__)


def create_app(adapter: ZhihuAgentAdapter | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        provider = adapter
        if provider is None:
            secrets = SecretStore().load()
            provider = ZhihuAgentAdapter(access_secrets=secrets)
        _app.state.zhihu_agent = provider
        try:
            yield
        finally:
            await provider.aclose()

    app = FastAPI(title="看山知识服务", lifespan=lifespan)
    app.state.zhihu_agent = adapter

    @app.exception_handler(KnowledgeServiceError)
    async def knowledge_error_handler(
        _request: Request, exc: KnowledgeServiceError
    ) -> JSONResponse:
        logger.warning(
            "knowledge_service_error code=%s status=%s retryable=%s",
            exc.code,
            exc.status_code,
            exc.retryable,
        )
        body = ErrorResponse(
            error={"code": exc.code, "message": exc.message, "retryable": exc.retryable}
        )
        return JSONResponse(status_code=exc.status_code, content=body.model_dump())

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/v1/answers", response_model=AnswerResponse)
    async def create_answer(payload: AnswerRequest) -> AnswerResponse:
        provider = app.state.zhihu_agent
        if payload.answer_mode is None:
            result = await provider.ask(payload.question, payload.request_id)
        else:
            result = await provider.ask(
                payload.question, payload.request_id, answer_mode=payload.answer_mode
            )
        return AnswerResponse(request_id=payload.request_id, answer=result.text)

    return app


app = create_app()
