# OCR 质量反馈实现与验证报告

## 状态

自动化实现、验证及 Windows 实机人工验收完成。用户于 2026-11-21 确认通过。未提交。

## 实现内容

- RapidOCR Worker 使用 `Global.text_score=0.0` 保留候选行，并将真实逐行文本/分数通过现有 IPC 返回；无分数旧响应继续兼容。
- OCR 领域结果校验分数范围、有限性及文本行一致性。应用使用已批准的固定提示阈值 `T_review=0.98`：低分文本完整进入可编辑草稿并提示检查；无可用文本则发出独立反馈事件。
- OCR 无文本固定反馈与日常随机互动台词分离。气泡优先级保证当前 OCR 反馈不会被日常互动覆盖。
- 未增加依赖，未改变 Worker 所有权/生命周期、外部传输策略或已验收的截图流程。未导入上游源码；复用既有 RapidOCR 和桌宠对话实现，仅按已审查方案适配。
- 本地配置调整阈值登记为 ROADMAP 后续扩展，默认值仍为 `0.98`；本次未实现配置读写。

## 验证证据

合成校准使用 RapidOCR 3.10.0、ONNX Runtime 1.32.0、Pillow 13.0.0：60 个合成输入中 39 个精确匹配、21 个不匹配；阈值 0.98 提醒 11/21 个不匹配，误提醒 0/39 个精确匹配，但仍漏过 10 个错误样本。此结果只用于保守提示决策，不代表真实场景准确率。

真实 QProcess 连续请求测量（合成图 `tests/assets/synthetic_world.png`，Windows CPU）：Worker ready 1.344 s；首个识别 1.354 s；第二个识别 0.578 s；正常 shutdown 后 exit code 0。仅为单次样本测量，未测 CPU/内存稳态或统计波动。

最终验证命令及结果：

```text
uv lock --check                         Resolved 47 packages
uv sync --locked                        Resolved 47 packages / Checked 41 packages
uv run --locked ruff check .            All checks passed
uv run --locked ruff format --check .   47 files already formatted
uv run --locked pytest -q               135 passed
git diff --check                        passed
```

全量测试在文档收尾后重新执行，结果为 135 passed；`git diff --check` 通过（Git 仅提示仓库约定的 CRLF 转换，不是空白错误）。

## Windows 实机人工验收

2026-11-21，用户确认本次人工验收通过：空结果重拍反馈、低分识别文本保留并可编辑、桌宠日常互动未被 OCR 反馈破坏、程序关闭后无残留 OCR Worker。未保存真实桌面内容。未提供单独的逐项截图或命令输出，因此本记录以用户验收确认为证据，不声称独立复测。

## 限制

- 校准样本仅为可复现合成文本，字体和遮挡形态有限；高分错误仍存在，阈值不能判断识别是否正确。
- Worker 性能只做单次首请求/连续请求计时，未采集内存和 CPU 数据。
