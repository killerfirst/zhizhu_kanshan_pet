from uuid import uuid4

import pytest
from kanshan_pet.domain.question import (
    NoRecognizedText,
    OCRItem,
    OCRResult,
    QuestionContext,
    QuestionContextBuilder,
)
from kanshan_pet.domain.task import TaskState
from pydantic import ValidationError


def test_question_context_strips_text_and_keeps_source_task_id():
    task_id = str(uuid4())

    context = QuestionContext(text="  这是什么？  ", source_task_id=task_id)

    assert context.text == "这是什么？"
    assert str(context.source_task_id) == task_id


@pytest.mark.parametrize("text", ["", " \n\t "])
def test_question_context_rejects_empty_text(text):
    with pytest.raises(ValidationError):
        QuestionContext(text=text, source_task_id=str(uuid4()))


def test_question_context_builder_uses_ocr_text_as_editable_draft():
    result = OCRResult(task_id=str(uuid4()), text="  识别出的全文\n第二行  ")

    draft = QuestionContextBuilder.build(result)

    assert draft.source_task_id == result.task_id
    assert draft.text == "识别出的全文\n第二行"
    assert draft.quality_warning == "score_unavailable"


def test_question_context_builder_prefers_structured_text_and_keeps_original_scores():
    result = OCRResult(
        task_id=str(uuid4()),
        text="原始行顺序",
        structured_text="结构化阅读顺序",
        items=(OCRItem(text="原始行顺序", score=0.74),),
    )

    draft = QuestionContextBuilder.build(result)

    assert draft.text == "结构化阅读顺序"
    assert draft.source_task_id == result.task_id
    assert draft.quality_warning == "low_confidence"
    assert result.text == "原始行顺序"
    assert result.items[0].score == 0.74


@pytest.mark.parametrize("structured_text", ["", " \n "])
def test_question_context_builder_falls_back_to_original_text(structured_text):
    result = OCRResult(task_id=str(uuid4()), text="原始 OCR 文本", structured_text=structured_text)

    assert QuestionContextBuilder.build(result).text == "原始 OCR 文本"


def test_question_context_builder_reports_no_text_when_both_views_are_empty():
    result = OCRResult(task_id=str(uuid4()), text=" \n ", structured_text="  ")

    with pytest.raises(NoRecognizedText):
        QuestionContextBuilder.build(result)


def test_question_context_builder_marks_low_score_without_removing_text():
    result = OCRResult(
        task_id=str(uuid4()),
        text="高分行\n低分行",
        items=(OCRItem(text="高分行", score=0.99), OCRItem(text="低分行", score=0.70)),
    )

    draft = QuestionContextBuilder.build(result)

    assert draft.text == "高分行\n低分行"
    assert draft.quality_warning == "low_confidence"


def test_question_context_builder_does_not_warn_at_threshold_boundary():
    result = OCRResult(
        task_id=str(uuid4()),
        text="边界文本",
        items=(OCRItem(text="边界文本", score=0.98),),
    )

    draft = QuestionContextBuilder.build(result)

    assert draft.quality_warning is None


def test_question_context_builder_marks_missing_scores_for_manual_review():
    result = OCRResult(task_id=str(uuid4()), text="旧版 OCR 文本")

    draft = QuestionContextBuilder.build(result)

    assert draft.text == "旧版 OCR 文本"
    assert draft.quality_warning == "score_unavailable"


def test_question_context_builder_reports_no_recognized_text():
    result = OCRResult(task_id=str(uuid4()), text=" \n ")

    with pytest.raises(NoRecognizedText):
        QuestionContextBuilder.build(result)


def test_ocr_result_preserves_per_line_text_and_real_scores():
    task_id = str(uuid4())
    items = (OCRItem(text="第一行", score=0.91), OCRItem(text="第二行", score=0.78))

    result = OCRResult(task_id=task_id, text="第一行\n第二行", items=items)

    assert result.items == items
    assert result.text == "第一行\n第二行"


def test_ocr_result_keeps_legacy_text_without_items_compatible():
    result = OCRResult(task_id=str(uuid4()), text="旧版结果")

    assert result.text == "旧版结果"
    assert result.items == ()


@pytest.mark.parametrize("score", [-0.01, 1.01, float("nan"), float("inf"), -float("inf")])
def test_ocr_item_rejects_non_finite_or_out_of_range_score(score):
    with pytest.raises(ValidationError):
        OCRItem(text="候选行", score=score)


def test_ocr_result_rejects_items_that_do_not_match_combined_text():
    with pytest.raises(ValidationError):
        OCRResult(
            task_id=str(uuid4()),
            text="不同内容",
            items=(OCRItem(text="候选行", score=0.9),),
        )


def test_task_state_exposes_capture_review_and_terminal_states():
    assert {state.value for state in TaskState} >= {
        "idle",
        "capturing",
        "ocr_pending",
        "review_required",
        "cancelled",
        "failed",
    }
