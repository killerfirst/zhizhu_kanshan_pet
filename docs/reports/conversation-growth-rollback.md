# 问答体验与成长知识方案回退记录

> 2026-11-25。用户未通过本轮人工验收，并明确否决当前对话中“问答体验与成长知识”的工作，要求恢复执行该任务前的代码。此记录只说明回退边界和实际验证，不把被否决的方案继续列为已批准需求。未提交、推送或合并。

## 回退边界

- 恢复 `DialogueBubble` 及其测试到成长任务前的 Git 版本：纯文字逐字分页，使用“下一页”“关闭”按钮；撤销 A1 尺寸修复及 A2 的 Markdown、直接点击翻页和上一页功能。
- `PetWindow` 仍保留先前已完成的截图历史菜单、问题确认、长等待和单轮问答接线；有效回答重新调用原有纯文字气泡入口。删除 A2 特有的页面状态、任务清理和大窗接线。`QuestionPanel` 保留问答提交/取消接口，但恢复基础审阅布局与文案，撤销 A3 的样式、窄屏重排、焦点规则和新增文案。
- 删除本轮新增的 `answer_pages.py` 及其测试、A1/A2/A3 专属测试、任务 `.scratch/improve/`、成长任务提案、ADR 0002/0004 和三份 A1/A2/A3 交付报告；清理本轮新增的 `.references/markdown-it-py`、`qiyu`、`warashi` 研究副本。原先已有的 `.references/dsh-pet-indesktop` 保留。
- 同步 `README.md`、`ROADMAP.md`、`docs/PRD.md`、`ARCHITECTURE.md`、`INDEX.md` 和先前问答接入报告。OCR 按需启动与空闲退出的独立**待实施设计**、先前的截图/OCR、截图历史、服务端多 Secret 和单轮问答代码不在本次回退范围。

## 依据与验证

最近 Git 提交 `61b7868` 早于已完成但尚未提交的截图历史和服务端问答工作，因此未对整仓执行 `git reset`/`git clean`。气泡文件可直接从 Git 恢复；`PetWindow` 和 `QuestionPanel` 的成长任务前状态与上述未提交功能混在同一文件，按既有接口和测试定点撤销。本次得到的是成长任务前的**功能基线**，不能声称对所有文件进行了逐字节快照还原。

| 命令 | 实际结果 |
|---|---|
| `uv run --locked --all-packages pytest -q tests/test_dialogue_bubble.py tests/test_question_panel.py tests/test_question_panel_asking.py tests/test_pet_window.py` | `47 passed in 6.90s` |
| `uv run --locked --all-packages pytest -q` | 最终复查 `251 passed in 24.25s`，0 failed、0 skipped；与成长任务实施前报告的全量数量一致 |
| `uv lock --check` | 退出码 0，49 个包解析一致 |
| `uv sync --locked --all-packages` | 退出码 0，47 个包检查完成 |
| `uv run --locked --all-packages ruff check .` | 退出码 0，`All checks passed!` |
| `uv run --locked --all-packages ruff format --check .` | 初次发现 `pet_window.py` 混合行尾，针对该文件格式化后最终退出码 0，`78 files already formatted` |
| `git diff --check` | 退出码 0；仅提示部分工作区文件将来 LF/CRLF 转换，无空白错误 |

上述测试只验证代码与 Qt 自动化；回退后的 Windows 实际桌宠流程尚未重新手工操作。此前用户反馈的回答末行遮挡、Markdown 原样显示、无法回翻和审阅窗设计问题重新成为未解决事项。用户否决的 A1/A2/A3 与成长知识方案不得从本记录推定为未来实施授权。
