"""Approved mapping from question task states to character actions."""

from kanshan_pet.domain.task import TaskState


def test_all_task_states_have_approved_animation():
    from kanshan_pet.domain.animation_state import animation_for_task

    expected = {
        TaskState.IDLE: "idle",
        TaskState.CAPTURING: "idle",
        TaskState.OCR_PENDING: "reading",
        TaskState.REVIEW_REQUIRED: "reading",
        TaskState.ASK_PENDING: "thinking",
        TaskState.ANSWER_READY: "answering",
        TaskState.CANCELLED: "idle",
        TaskState.FAILED: "error",
    }
    assert set(expected) == set(TaskState)
    assert {state: animation_for_task(state) for state in TaskState} == expected


def test_animation_mapping_is_repeatable_without_qt():
    from kanshan_pet.domain.animation_state import animation_for_task

    assert [animation_for_task(TaskState.ASK_PENDING) for _ in range(3)] == ["thinking"] * 3
