from uuid import uuid4

import pytest
from kanshan_pet.domain.question import Answer
from pydantic import ValidationError


def test_answer_value_carries_task_id_and_non_empty_text():
    task_id = uuid4()

    answer = Answer(task_id=task_id, text="经过校验的回答")

    assert answer.task_id == task_id
    assert answer.text == "经过校验的回答"


@pytest.mark.parametrize("text", ["", " \n\t "])
def test_answer_rejects_empty_text(text):
    with pytest.raises(ValidationError):
        Answer(task_id=uuid4(), text=text)
