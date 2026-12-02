"""Local synthetic provider for manually checking the Phase 05 desktop flow."""

from types import SimpleNamespace
from uuid import UUID

from server.kanshan_api.app import create_app


class DemoProvider:
    async def ask(self, question: str, request_id: UUID) -> SimpleNamespace:
        if question.startswith("任务：把以下对话整理"):
            text = (
                "条件概率知识笔记\n"
                "条件事件的概率必须大于零。先确定已知事件，再计算它与目标事件同时发生的概率。"
            )
        elif question.startswith("请回答本轮追问"):
            text = "给定事件指已经知道发生的事件。例如，已知掷出的点数为偶数。"
        else:
            text = "条件概率是在已知一件事发生时，另一件事发生的概率。"
        return SimpleNamespace(text=text)

    async def aclose(self) -> None:
        pass


app = create_app(adapter=DemoProvider())
