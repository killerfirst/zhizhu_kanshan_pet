from uuid import uuid4

import pytest
from pydantic import ValidationError
from server.kanshan_api.contracts import AnswerRequest, AnswerResponse
from server.kanshan_api.prompt import build_provider_messages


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


def test_provider_messages_keep_confirmed_question_separate_from_instructions():
    question = "我已确认的问题"

    messages = build_provider_messages(question)

    assert [message["role"] for message in messages] == ["system", "user"]
    assert messages[1]["content"] == question
    assert "看山" in messages[0]["content"]
    assert question not in messages[0]["content"]


@pytest.mark.parametrize("mode", [None, "fast", "deep"])
def test_request_accepts_only_explicit_answer_modes(mode):
    request = AnswerRequest(request_id=uuid4(), question="synthetic", answer_mode=mode)
    assert request.answer_mode == mode


def test_request_rejects_arbitrary_model_id():
    with pytest.raises(ValidationError):
        AnswerRequest(request_id=uuid4(), question="synthetic", answer_mode="zhida-agent")
