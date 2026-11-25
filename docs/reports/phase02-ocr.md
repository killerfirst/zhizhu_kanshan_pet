# Phase 02：主动截图与本地 OCR 交付记录

## 范围

实现用户主动单屏框选与取消、常驻 RapidOCR + ONNX Runtime Worker、本地审核草稿，以及应用级启动和关闭。没有接入网络服务、历史存储或自动问题抽取；没有新增依赖，也没有复制上游源码。`dsh-pet-indesktop` 的 OCR 实现按已批准的复用评估仅作参考。

截图经 QScreen 捕获后复制为进程内 QImage；IPC 使用 PNG + Base64，每张 PNG 最大 32 MiB。`OCRService` 异步管理一个活动请求和一个待处理请求，按 task ID 过滤取消/过期结果。失败请求不重放；Worker 异常时最多自动恢复一次。审核面板可编辑识别文本，也允许手工输入和重新截图。

## 验证

Windows（当前工作环境），Python 3.12.13；依赖使用项目 `uv.lock` 锁定版本。真实 Worker 和 OCRService 使用测试合成 PNG `tests/assets/synthetic_world.png`，内容为 `WORLD 456`，不含真实桌面截图。

| 命令/测量 | 结果 |
|---|---|
| `uv lock --check` | 通过；解析 47 个包 |
| `uv sync --locked` | 通过；检查 41 个已安装包 |
| `uv run --locked ruff check .` | 通过 |
| `uv run --locked ruff format --check .` | 通过，47 个文件已格式化 |
| `uv run --locked pytest -q` | 109 passed |
| 真实 Worker + RapidOCR（同一进程连续识别两次） | 两次均得到 `WORLD\n456`；协议只输出 JSON 行 |
| OCRService 实际 QProcess 计时 | Worker ready 1,298.76 ms；连续请求 1,264.23 ms、621.90 ms |
| OCRService 关闭 | `stopped` 信号完成后 `process_id=0` |

计时来自单次本机合成样本运行，包含 Worker 初始化/IPC 的实际用户等待时间；不代表稳定性能分位数或稳态内存/CPU 上限。Phase 01 已记录独立 PoC 的内存与连续请求测量，不能替代本实现的长期压力测量。

## Windows 实机人工验收

2026-11-21，用户确认以下产品入口验收均通过：右键菜单触发截图、物理拖框选择、OCR 结果进入可编辑审核面板、Escape 取消，以及关闭看山。用户报告前述交互步骤通过。

关闭后由开发环境查询 Windows `Win32_Process`：未发现命令行包含 `kanshan_pet.ocr.worker_main` 的进程，也未发现项目 Python 进程。该结果与自动化真实 QProcess 测试在 `stopped` 后 `process_id=0` 相符。该查询证明检查时无残留进程；自动化关闭测试提供了正常 shutdown 的进程回收证据。

## 未验证边界

后续 OCR 低分/无文本反馈增补已单独实现并完成 Windows 人工验收，逐行分数、阈值校准及对应证据见 [OCR 质量反馈报告](ocr-confidence-feedback.md)。该增补不改变本报告中截图/OCR 基础流程的验收边界。

- 未验证多屏、多个缩放档位、打包运行；这些仍按 Phase 02 已批准范围排除或后续验证。
- 不发送截图或文本到外部服务；本次也未发起任何知乎请求。
