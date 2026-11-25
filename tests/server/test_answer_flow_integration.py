import asyncio
from uuid import uuid4

import httpx
from kanshan_pet.application.ports import CaptureCompleted, ImageFrame
from kanshan_pet.application.question_controller import QuestionController
from kanshan_pet.domain.question import OCRResult, QuestionContext
from kanshan_pet.infrastructure.knowledge_client import KnowledgeClient
from PySide6.QtCore import QObject, QRect, Signal
from PySide6.QtGui import QImage
from PySide6.QtTest import QSignalSpy
from server.kanshan_api.app import create_app
from server.kanshan_api.provider.zhihu_agent import ZhihuAgentAdapter


class FakeProvider:
    def __init__(self):
        self.questions = []

    async def ask(self, question, request_id):
        self.questions.append((question, request_id))
        return type("ProviderAnswer", (), {"text": "synthetic final answer"})()

    async def aclose(self):
        pass


class CaptureHandle(QObject):
    completed = Signal(object)

    def cancel(self):
        return True


class Capture:
    def capture(self):
        self.handle = CaptureHandle()
        return self.handle


class OCR(QObject):
    result_ready = Signal(str, object)
    failed = Signal(str, object)

    def recognize(self, *_args):
        pass

    def cancel(self, *_args):
        pass


def _wait(spy, signal):
    if spy.count():
        return True
    loop = __import__("PySide6.QtCore", fromlist=["QEventLoop"]).QEventLoop()
    signal.connect(loop.quit)
    __import__("PySide6.QtCore", fromlist=["QTimer"]).QTimer.singleShot(3000, loop.quit)
    loop.exec()
    return spy.count() > 0


def test_confirmed_question_traverses_client_fastapi_and_fake_provider(qt_app):
    provider = FakeProvider()
    api = create_app(adapter=provider)
    transport = httpx.ASGITransport(app=api)
    client = KnowledgeClient(base_url="http://service.test", transport=transport)
    capture = Capture()
    ocr = OCR()
    controller = QuestionController(capture, ocr, knowledge_client=client)
    answers = QSignalSpy(controller.answer_ready)

    task_id = controller.begin_capture()
    frame = ImageFrame(QImage(2, 2, QImage.Format.Format_RGB32), QRect(0, 0, 2, 2))
    capture.handle.completed.emit(CaptureCompleted(frame))
    ocr.result_ready.emit(str(task_id), OCRResult(task_id=task_id, text="synthetic question"))

    assert provider.questions == []
    context = QuestionContext(source_task_id=task_id, text="synthetic confirmed question")
    assert controller.confirm_and_ask(task_id, context)
    assert _wait(answers, controller.answer_ready)

    assert provider.questions == [(context.text, task_id)]
    assert answers.at(0)[1].text == "synthetic final answer"
    assert controller.state.value == "answer_ready"

    closed = QSignalSpy(client.closed)
    client.close()
    assert _wait(closed, client.closed)


def test_fastapi_returns_answer_after_authentication_fallback():
    authorizations = []

    def handler(request):
        authorizations.append(request.headers["Authorization"])
        if len(authorizations) == 1:
            return httpx.Response(401, text="private upstream response")
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "answer from second secret"}}]},
        )

    adapter = ZhihuAgentAdapter(
        access_secrets=("synthetic-first", "synthetic-second"),
        transport=httpx.MockTransport(handler),
    )
    app = create_app(adapter=adapter)
    request_id = uuid4()

    async def post():
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client:
                return await client.post(
                    "/v1/answers",
                    json={"request_id": str(request_id), "question": "confirmed question"},
                )

    response = asyncio.run(post())

    assert authorizations == ["Bearer synthetic-first", "Bearer synthetic-second"]
    assert response.status_code == 200
    assert response.json() == {
        "request_id": str(request_id),
        "answer": "answer from second secret",
    }
