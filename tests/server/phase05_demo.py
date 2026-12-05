"""Local synthetic provider for manually checking the Phase 05 desktop flow."""

from types import SimpleNamespace
from uuid import UUID

from server.kanshan_api.app import create_app
from server.kanshan_api.contracts import AnswerMode


class DemoProvider:
    async def ask(
        self, question: str, request_id: UUID, *, answer_mode: AnswerMode | None = None
    ) -> SimpleNamespace:
        if question.startswith("任务：把以下对话整理"):
            text = (
                "条件概率知识笔记\n"
                "条件事件的概率必须大于零。先确定已知事件，再计算它与目标事件同时发生的概率。"
            )
        elif "贝叶斯" in question and "用户选择引用的历史笔记" in question:
            text = (
                "我们之前学过条件概率：P(A|B)=P(A∩B)/P(B)。"
                "贝叶斯公式交换条件与目标事件，P(A|B)=P(B|A)P(A)/P(B)，其中 P(B)>0。"
            )
        elif "贝叶斯" in question:
            text = "贝叶斯公式通过已知 P(B|A)、P(A) 和 P(B) 计算 P(A|B)。"
        elif answer_mode == "deep":
            text = (
                "## 条件概率\n\n"
                "在已知事件 B 发生的条件下，事件 A 发生的概率为 P(A∩B)/P(B)。\n\n"
                "- 前提：P(B) 大于零。\n"
                "- 例子：已知掷出的骰子点数为偶数，点数为 6 的概率是 1/3。"
            )
        elif question.startswith("请回答本轮追问"):
            text = "给定事件指已经知道发生的事件。例如，已知掷出的点数为偶数。"
        else:
            text = "条件概率是在已知一件事发生时，另一件事发生的概率。"
        return SimpleNamespace(text=text)

    async def aclose(self) -> None:
        pass


app = create_app(adapter=DemoProvider())
