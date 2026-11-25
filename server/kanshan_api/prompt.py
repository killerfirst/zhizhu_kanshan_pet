"""Provider prompt construction kept independent from HTTP and GUI layers."""

from __future__ import annotations


def build_provider_prompt(question: str) -> str:
    question = question.strip()
    return (
        "请用中文直接回答下面的问题：先给结论，再说明关键依据；"
        "信息不足时明确指出，不要编造。用户问题：\n"
        f"{question}"
    )
