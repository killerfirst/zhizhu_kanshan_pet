"""Deterministic local hints and text assembly for reviewed OCR material."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

from kanshan_pet.domain.question import AnswerMode


class ContentKind(StrEnum):
    CODE = "代码"
    ERROR = "报错"
    ARTICLE = "文章/段落"
    TABLE = "表格"
    FORMULA = "公式"
    OTHER = "其他/不确定"


class Intent(StrEnum):
    SIMPLE_EXPLAIN = "简单解释"
    DEEP_EXPLAIN = "深入解释"
    CHECK = "找错/检查"
    SUMMARIZE = "总结"
    TRANSLATE = "翻译"
    EXTRACT = "提取信息"

    @property
    def answer_mode(self) -> AnswerMode | None:
        if self is Intent.SIMPLE_EXPLAIN:
            return "fast"
        if self is Intent.DEEP_EXPLAIN:
            return "deep"
        return None


@dataclass(frozen=True)
class IntentAdvice:
    content_kind: ContentKind
    recommended: tuple[Intent, ...]
    remaining: tuple[Intent, ...]


_RECOMMENDATIONS = {
    ContentKind.ERROR: (Intent.CHECK, Intent.SIMPLE_EXPLAIN, Intent.DEEP_EXPLAIN),
    ContentKind.CODE: (Intent.SIMPLE_EXPLAIN, Intent.DEEP_EXPLAIN, Intent.CHECK),
    ContentKind.TABLE: (Intent.EXTRACT, Intent.SIMPLE_EXPLAIN, Intent.DEEP_EXPLAIN),
    ContentKind.FORMULA: (Intent.SIMPLE_EXPLAIN, Intent.DEEP_EXPLAIN, Intent.CHECK),
    ContentKind.ARTICLE: (Intent.SUMMARIZE, Intent.SIMPLE_EXPLAIN, Intent.DEEP_EXPLAIN),
    ContentKind.OTHER: (Intent.SIMPLE_EXPLAIN, Intent.DEEP_EXPLAIN, Intent.SUMMARIZE),
}

_ERROR_MARKER = re.compile(r"Traceback|\b\w*(?:Error|Exception)\b|\braise\b|报错|异常|错误", re.I)
_CODE_MARKER = re.compile(
    r"^\s*(?:def|class|import|from|return|if|for|while|function|const|let)\b", re.M
)
_FORMULA_MARKER = re.compile(r"(?:[A-Za-zα-ωΑ-Ω]\s*=\s*[^=\n]+|\\frac|[∑∫√])")


def suggest_intents(text: str) -> IntentAdvice:
    """Classify only this draft text; the result is advice, never a selection."""
    material = text.strip()
    lines = [line for line in material.splitlines() if line.strip()]
    if _ERROR_MARKER.search(material):
        kind = ContentKind.ERROR
    elif _CODE_MARKER.search(material):
        kind = ContentKind.CODE
    elif len(lines) >= 2 and (
        all("\t" in line for line in lines[:2]) or all(line.count("|") >= 2 for line in lines[:2])
    ):
        kind = ContentKind.TABLE
    elif _FORMULA_MARKER.search(material):
        kind = ContentKind.FORMULA
    elif len(material) >= 40:
        kind = ContentKind.ARTICLE
    else:
        kind = ContentKind.OTHER
    recommended = _RECOMMENDATIONS[kind]
    remaining = tuple(intent for intent in Intent if intent not in recommended)
    return IntentAdvice(kind, recommended, remaining)


def compose_question_text(material: str, intent: Intent | None, supplement: str) -> str:
    """Assemble one reviewed plain-text request without truncating user input."""
    material = material.strip()
    supplement = supplement.strip()
    if not material and not supplement:
        return ""
    if intent is None and not supplement:
        return material
    if intent is None and not material:
        return supplement
    parts = []
    if intent is not None:
        parts.append(f"任务：{intent.value}")
    if material:
        parts.append(f"识别材料：\n{material}")
    if supplement:
        parts.append(f"补充问题：\n{supplement}")
    return "\n".join(parts)
