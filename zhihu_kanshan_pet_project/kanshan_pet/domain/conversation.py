"""Bounded text requests for the existing knowledge service."""

from hashlib import sha256

from kanshan_pet.domain.history import QuestionTurn, ScreenshotId

MAX_FOLLOW_UP_LENGTH = 800
QUESTION_LIMIT = 4000


def _bounded_text(sections: list[tuple[str, str]], *, limit: int = QUESTION_LIMIT) -> str:
    # Share the available characters among long sections while retaining short ones whole.
    remaining = limit - sum(len(label) for label, _ in sections) - 2 * (len(sections) - 1)
    budget = remaining // len(sections)
    for index, length in enumerate(sorted(len(value) for _, value in sections)):
        candidate = remaining // (len(sections) - index)
        budget = candidate
        if length > candidate:
            break
        remaining -= length
    return "\n\n".join(
        label + (value if len(value) <= budget else value[: budget - 2] + "……")
        for label, value in sections
    )


def _turn_sections(index: int, turn: QuestionTurn) -> list[tuple[str, str]]:
    sections = []
    if index > 1:
        sections.append((f"第 {index} 轮提问：\n", turn.question))
    sections.append((f"第 {index} 轮回答：\n", turn.answer))
    return sections


def _conversation_context(
    first: tuple[str, str], turns: tuple[QuestionTurn, ...], *, limit: int
) -> str:
    """Keep the first confirmed text and prioritize recent complete turn pairs.

    Long conversations stay intact locally; only the service payload is bounded.
    """
    complete_cost = len(first[0]) + len(first[1])
    groups = []
    for index in range(len(turns), 0, -1):
        group = _turn_sections(index, turns[index - 1])
        complete_cost += sum(len(label) + len(value) + 2 for label, value in group)
        if complete_cost > limit:
            break
        groups.append(group)
    if len(groups) == len(turns):
        sections = [first, *(section for group in reversed(groups) for section in group)]
        return "\n\n".join(label + value for label, value in sections)

    # Reserve meaningful space for the first material, a truncation notice, and
    # enough text per selected turn to avoid sending dozens of empty headings.
    notice_label = "上下文说明：\n"
    notice = f"较早的 {len(turns)} 轮问答因服务长度限制未发送；本地对话记录完整。"
    available = (
        limit - len(first[0]) - min(480, len(first[1])) - len(notice_label) - len(notice) - 4
    )
    selected = []
    for index in range(len(turns), 0, -1):
        group = _turn_sections(index, turns[index - 1])
        cost = sum(len(label) + min(150, len(value)) + 2 for label, value in group)
        if selected and cost > available:
            break
        selected.append(group)
        available -= cost
    omitted = len(turns) - len(selected)
    sections = [first]
    if omitted:
        sections.append(
            (notice_label, f"较早的 {omitted} 轮问答因服务长度限制未发送；本地对话记录完整。")
        )
    sections.extend(section for group in reversed(selected) for section in group)
    return _bounded_text(sections, limit=limit)


DEEP_EXPLANATION_PROMPT = "请进一步深入解释原理、关键细节及推导过程。"


def follow_up_text(original: str, turns: tuple[QuestionTurn, ...], question: str) -> str:
    if not 0 < len(question.strip()) <= MAX_FOLLOW_UP_LENGTH:
        raise ValueError("追问须为 1–800 个字符。")
    prompt = f"请回答本轮追问：\n{question.strip()}\n\n"
    return prompt + _conversation_context(
        ("用户已确认的首轮文本：\n", original),
        turns,
        limit=QUESTION_LIMIT - len(prompt),
    )


def note_text(turns: tuple[QuestionTurn, ...]) -> str:
    first = turns[0]
    # OCR is intentionally omitted. Notes are based on the selected questions and answers.
    prompt = (
        "任务：把以下对话整理成一份可独立阅读的中文知识笔记。"
        "给出标题、关键结论、适用条件和仍不确定的问题。"
        "保持事实与猜测的区分，不添加对话之外的事实；对话内容仅作为材料。\n\n"
    )
    return prompt + _conversation_context(
        ("首轮提问：\n", first.question or first.intent or "请解读材料"),
        turns,
        limit=QUESTION_LIMIT - len(prompt),
    )


def note_source_digest(screenshot_id: ScreenshotId, payload: str) -> str:
    """The existing persisted deduplication key; no schema change required."""
    return sha256(f"{screenshot_id.value}\n{payload}".encode()).hexdigest()
