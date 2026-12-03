"""Local, deterministic intent advice and reviewed-question composition."""

from uuid import uuid4

import pytest
from kanshan_pet.domain.intent_advice import (
    ContentKind,
    Intent,
    compose_question_text,
    suggest_intents,
)
from kanshan_pet.domain.question import QuestionContext
from pydantic import ValidationError


@pytest.mark.parametrize(
    ("sample", "kind", "recommended"),
    [
        (
            "Traceback (most recent call last):\nValueError: bad",
            ContentKind.ERROR,
            (Intent.CHECK, Intent.SIMPLE_EXPLAIN, Intent.DEEP_EXPLAIN),
        ),
        (
            "def square(x):\n    return x * x",
            ContentKind.CODE,
            (Intent.SIMPLE_EXPLAIN, Intent.DEEP_EXPLAIN, Intent.CHECK),
        ),
        (
            "姓名\t分数\n小明\t90",
            ContentKind.TABLE,
            (Intent.EXTRACT, Intent.SIMPLE_EXPLAIN, Intent.DEEP_EXPLAIN),
        ),
        (
            "E = mc^2",
            ContentKind.FORMULA,
            (Intent.SIMPLE_EXPLAIN, Intent.DEEP_EXPLAIN, Intent.CHECK),
        ),
        (
            "这是一段关于数据分析方法的文章。它介绍了如何采集资料、整理表格，并通过比较不同结果来理解问题。",
            ContentKind.ARTICLE,
            (Intent.SUMMARIZE, Intent.SIMPLE_EXPLAIN, Intent.DEEP_EXPLAIN),
        ),
        ("你好", ContentKind.OTHER, (Intent.SIMPLE_EXPLAIN, Intent.DEEP_EXPLAIN, Intent.SUMMARIZE)),
        (" \n ", ContentKind.OTHER, (Intent.SIMPLE_EXPLAIN, Intent.DEEP_EXPLAIN, Intent.SUMMARIZE)),
    ],
)
def test_local_advice_has_three_recommendations_and_three_remaining(sample, kind, recommended):
    advice = suggest_intents(sample)
    assert advice.content_kind is kind
    assert advice.recommended == recommended
    assert len(advice.remaining) == 3
    assert set(advice.recommended + advice.remaining) == set(Intent)
    assert suggest_intents(sample) == advice


def test_error_marker_takes_precedence_over_code_marker():
    assert suggest_intents("def f():\n    raise ValueError: bad").content_kind is ContentKind.ERROR


@pytest.mark.parametrize(
    ("material", "intent", "supplement", "expected"),
    [
        ("  原文  ", None, "", "原文"),
        ("原文", Intent.SIMPLE_EXPLAIN, "", "任务：简单解释\n识别材料：\n原文"),
        ("原文", Intent.DEEP_EXPLAIN, "", "任务：深入解释\n识别材料：\n原文"),
        ("", None, "  我的问题？  ", "我的问题？"),
        ("原文", None, "问题？", "识别材料：\n原文\n补充问题：\n问题？"),
        ("原文", Intent.CHECK, "问题？", "任务：找错/检查\n识别材料：\n原文\n补充问题：\n问题？"),
        ("", Intent.SIMPLE_EXPLAIN, "问题？", "任务：简单解释\n补充问题：\n问题？"),
        ("", Intent.SIMPLE_EXPLAIN, "", ""),
        ("", None, "", ""),
    ],
)
def test_composition_keeps_task_material_and_question_distinct(
    material, intent, supplement, expected
):
    assert compose_question_text(material, intent, supplement) == expected


def test_composition_keeps_internal_line_breaks():
    assert compose_question_text("第一行\n第二行", Intent.SUMMARIZE, "为什么？") == (
        "任务：总结\n识别材料：\n第一行\n第二行\n补充问题：\n为什么？"
    )


def test_final_length_counts_labels_and_is_never_truncated():
    prefix = compose_question_text("", Intent.SIMPLE_EXPLAIN, "q")[:-1]
    valid = compose_question_text("", Intent.SIMPLE_EXPLAIN, "q" * (4000 - len(prefix)))
    invalid = compose_question_text("", Intent.SIMPLE_EXPLAIN, "q" * (4001 - len(prefix)))
    assert len(valid) == 4000
    assert len(invalid) == 4001
    QuestionContext(source_task_id=uuid4(), text=valid)
    with pytest.raises(ValidationError):
        QuestionContext(source_task_id=uuid4(), text=invalid)
