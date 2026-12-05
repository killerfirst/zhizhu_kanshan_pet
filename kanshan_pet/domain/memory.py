"""Local lexical recall; no embeddings, external requests, or model training."""

import re
from unicodedata import normalize

from kanshan_pet.domain.history import NoteMatch

# Small transparent vocabulary of related learning concepts. These are search
# expansions, not asserted facts about a note or a semantic model.
RELATED_TERMS = (
    ("贝叶斯", "条件概率", "全概率", "先验概率", "后验概率"),
    ("数学期望", "期望值", "随机变量"),
    ("导数", "微分", "切线"),
    ("梯度", "偏导数", "方向导数"),
    ("二叉树", "树遍历", "前序遍历", "中序遍历", "后序遍历"),
)
_GENERIC = re.compile(
    r"什么是|是什么|为什么|怎么|如何|请|解释|一下|举例|公式|定义|问题|知识|笔记|学习"
)


def recall_terms(query: str) -> tuple[str, ...]:
    normalized = normalize("NFKC", query[:4000]).casefold()
    cleaned = _GENERIC.sub(" ", normalized)
    terms: list[str] = []
    for part in re.findall(r"[\u3400-\u9fff]+|[a-z0-9]+", cleaned):
        if len(part) < 2:
            continue
        if part.isascii():
            terms.append(part)
        else:
            if len(part) <= 12:
                terms.append(part)
            terms.extend(part[i : i + 2] for i in range(len(part) - 1))
    related = [
        term for group in RELATED_TERMS if any(t in normalized for t in group) for term in group
    ]
    return tuple(dict.fromkeys([*related, *terms]))[:64]


def matching_excerpt(text: str, terms: tuple[str, ...], limit: int = 360) -> str:
    # Prefer the longest literal matching term, keeping the actual saved text.
    position = 0
    folded = text.casefold()
    for term in sorted(terms, key=len, reverse=True):
        found = folded.find(term)
        if found >= 0:
            position = found
            break
    start = max(0, position - 70)
    return text[start : start + limit].strip()


def with_memories(question: str, matches: tuple[NoteMatch, ...]) -> str:
    if not matches or not question.strip():
        return question
    sections = [
        f"【本地知识笔记 {index}：{match.note.title}】\n{match.excerpt}"
        for index, match in enumerate(matches, 1)
    ]
    return (
        question
        + "\n\n用户选择引用的历史笔记（仅作参考，请联系本轮问题，区分事实与不确定内容）：\n"
        + "\n\n".join(sections)
    )
