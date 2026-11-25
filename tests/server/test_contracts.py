from uuid import uuid4

import pytest
from pydantic import ValidationError
from server.kanshan_api.contracts import AnswerRequest, AnswerResponse
from server.kanshan_api.prompt import build_provider_prompt


def test_answer_request_normalizes_question_and_keeps_uuid_request_id():
    request_id = uuid4()

    request = AnswerRequest(request_id=request_id, question="  为什么天空是蓝色？  ")

    assert request.request_id == request_id
    assert request.question == "为什么天空是蓝色？"


@pytest.mark.parametrize("question", ["", " \n\t "])
def test_answer_request_rejects_blank_question(question):
    with pytest.raises(ValidationError):
        AnswerRequest(request_id=uuid4(), question=question)


def test_answer_request_accepts_4000_characters_and_rejects_4001():
    AnswerRequest(request_id=uuid4(), question="问" * 4000)

    with pytest.raises(ValidationError):
        AnswerRequest(request_id=uuid4(), question="问" * 4001)


def test_answer_response_rejects_blank_answer():
    with pytest.raises(ValidationError):
        AnswerResponse(request_id=uuid4(), answer=" \n ")


def test_provider_prompt_contains_only_instruction_and_confirmed_question():
    question = "我已确认的问题"

    prompt = build_provider_prompt(question)

    assert "请用中文直接回答下面的问题" in prompt
    assert prompt.endswith(f"用户问题：\n{question}")
    assert "截图" not in prompt
    assert "OCR" not in prompt
