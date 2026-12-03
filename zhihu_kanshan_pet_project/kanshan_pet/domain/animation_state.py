"""Pure mapping from question task state to the character's logical action."""

from kanshan_pet.domain.task import TaskState


def animation_for_task(state: TaskState) -> str:
    return {
        TaskState.IDLE: "idle",
        TaskState.CAPTURING: "idle",
        TaskState.OCR_PENDING: "reading",
        TaskState.REVIEW_REQUIRED: "reading",
        TaskState.ASK_PENDING: "thinking",
        TaskState.ANSWER_READY: "answering",
        TaskState.CANCELLED: "idle",
        TaskState.FAILED: "error",
    }[state]
