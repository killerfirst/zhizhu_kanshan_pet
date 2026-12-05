# 03.4 看山人格与任务化回答交付证据

> 2026-11-29；实现与本地自动化验证完成，用户已确认本地复跑和人工验收通过。用户未提供可归档的真实回答文本或 K/H/F 评分；实际模型效果和独立盲评不在现有证据中。依据为 `.scratch/change_personality/{SPEC,REUSE,PLAN}.md` 与 `docs/design/PERSONA.md`。

## 变更与接口

- `server/kanshan_api/prompt.py`：用 `build_provider_messages(question)` 构造固定 system 看山人格及五类任务规则、独立 user 确认文本；仅去除 user 文本首尾空白，不解析标签或截断正文。信息不足、OCR 歧义、伪指令与不可编造事项都写入 system 指令。
- `server/kanshan_api/provider/zhihu_agent.py`：在原有非流式 payload 中使用两条消息；密钥轮换、超时、错误映射、响应提取和 `aclose()` 路径不变。原内部 `build_provider_prompt` 被替换为 `build_provider_messages`；仓库内引用和测试已更新。V1 HTTP 请求/响应字段、模型名、客户端/服务端边界均未变化。
- `tests/server/test_prompt.py`（新增）、`test_contracts.py`、`test_provider_zhihu_agent.py`、`test_secret_rotation.py`、`test_answer_flow_integration.py`：验证构造、Provider 真实适配器至假上游、401 回退、异常、4001 字拒绝和 lifespan 关闭。客户端现有问答/取消测试作为回归执行。
- `README.md`、`docs/ARCHITECTURE.md`、`ROADMAP.md`、`docs/INDEX.md`：说明提示词调整方式，同步已实装范围及用户验收状态。`.scratch/change_personality/REVIEW-EVIDENCE.md` 列出 12 条合成评审样本；`HANDOFF.md` 记录恢复断点。

开源分类沿用已批准 `REUSE.md`：dsh-pet-indesktop、ScreenQA、Umi-OCR 均为 **REFERENCE**；外部源码直接 REUSE 与 ADAPT 均无。本次只改编项目内部代码并自主编写固定人格规则，因此没有新引入的第三方版权文本、许可证或依赖；现有 `THIRD_PARTY_NOTICES.md` 无需改动。ScreenQA 检出版本许可未知，其源码没有导入。

## Red → Green → Refactor → Verify

1. 先编写新消息契约测试及更新旧断言。Red：`uv run --locked --all-packages pytest -q tests/server/test_prompt.py tests/server/test_contracts.py` 在收集阶段因缺少 `build_provider_messages` 出现 2 个预期导入错误；实现纯构造后同命令 **17 passed**。随后先扩展 Provider、认证轮换和集成测试；适配器仍引用旧接口时，同批测试出现 3 个预期收集错误。仅替换适配器 import/payload 后，相关聚焦测试 **36 passed**。
2. 扩展 API 成功/失败及关闭路径，未改生产代码；新增测试直接通过，作为覆盖扩展，不虚称 Red。Refactor 仅修正提示词字符串排版和测试文件换行/导入顺序，未改契约语义。
3. 最终聚焦：`uv run --locked --all-packages pytest -q tests/server/test_prompt.py tests/server/test_contracts.py tests/server/test_provider_zhihu_agent.py tests/server/test_secret_rotation.py tests/server/test_answer_flow_integration.py tests/server/test_api.py` → **57 passed in 0.81s**。客户端聚焦：`uv run --locked --all-packages pytest -q tests/test_question_asking.py tests/test_knowledge_client.py` → **21 passed in 12.46s**。
4. `uv lock --check` → 49 packages resolved；`uv sync --locked --all-packages` → 47 packages checked；`uv run --locked --all-packages ruff check .` → All checks passed；`uv run --locked --all-packages ruff format --check .` → 84 files already formatted；`uv run --locked --all-packages pytest -q` → **314 passed in 24.50s**；`git diff --check` → 无空白错误。以上均于 Windows 11 / Python 3.12.13 执行，未跳过测试。

假上游用 `httpx.MockTransport` 捕获实际出站 JSON，断言恰好 `[system,user]`，任务/材料/补充问题全在 user 中；401 换 Secret 时两次 messages 相同。ASGI 集成断言 API V1 字段、纯文本 payload、只读 `message.content`、4001 字 422 且零上游调用、429/超时/无效响应安全错误、服务关闭后 httpx client 已关闭。既有测试还覆盖 Secret 缺失、请求取消/超时、任务 ID 和客户端确认边界。没有进行真实知乎请求、Windows GUI 人工操作或 OCR 子进程专项实机测量；本次没有改动这些运行路径。

## 性能与限制

本地 CPython 3.12.13 / Windows 11，用 4000 字合成 user 文本连续构造 100,000 次消息：总计 **0.021290 s**，平均 **0.213 µs/次**；固定 system 消息 **735 字符**。命令为 `uv run --locked --all-packages python -c "... timeit.timeit(lambda: build_provider_messages(q), number=100000) ..."`；这是单次本地微基准，只衡量 Python 消息构造，不代表网络延迟、模型耗时或内存稳态。新的固定 system 消息会增加上游输入文本，实际 token/额度成本须在获准真实接口后测量。

提示词与假上游测试只能证明发送了预期指令，不能证明真实模型不编造或能稳定体现看山人格。用户在本地复跑后于 2026-11-29 明确确认 03.4 人工验收通过；此结论按用户反馈登记，未收到具体回答、模型调用记录或 K/H/F 评分，不能扩写为“12 条样本通过”或“模型效果已独立验证”。`.scratch/change_personality/REVIEW-EVIDENCE.md` 的 12 条样本仍标为待评；03.1 遗留的独立盲评须在 03.8 前完成。用户曾反馈回答欠缺桌宠语气，但本次未提供可复核样本或要求实施新的提示词修改；未来可按 [开发与维护指南](../DEVELOPMENT.md#调整看山的回答语气) 的步骤调整。当前真实知识服务 502/504 故障单独跟踪，不作为本次人格效果结论。
