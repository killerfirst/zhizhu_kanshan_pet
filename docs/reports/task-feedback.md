# 03.5 任务状态反馈交付记录

状态：2026-11-30 代码与自动化验证完成；用户确认 Windows 桌面人工验收通过，Roadmap 03.5 已勾选。用户未提供逐项观察记录或截图，以下实测数据仍仅来自自动化与合成性能测试。

## 改动与边界

- 新增 `domain/animation_state.py`：纯函数把 8 个现有 `TaskState` 映射到已批准的逻辑动作；`QuestionController` 仍是任务状态唯一所有者。
- 扩展 `ui/animation_catalog.py`：三张核心 GIF 仍必选；只允许 `reading`、`thinking`、`answering`、`error` 四个可选键。保留路径、裁剪框、循环和有限时长验证。
- `ui/pet_window.py` 用当前 task ID 与公开状态过滤信号，驱动当前素材包的任务动作或 `idle` 回退。点击、拖拽、鼠标抓取丢失后读取最新状态；新任务清理旧审阅面板和提示；取消、失败、回答、关闭有明确收口。
- `ui/dialogue_bubble.py` 增加向后兼容的 `status`、`task_id`、只读 `message_task_id`、`dismiss_task`。回答、长等待选择与错误高于状态短提示，日常台词低于状态短提示。
- 四张用户提供的任务 GIF 已加入当前包，并在 `manifest.json` 配置逐帧核对的 `source_box`、循环标志与有限播放时长。新增/扩展状态映射、素材清单、气泡、Qt 窗口和真实 `QuestionController` 集成测试。未修改 OCR 进程、IPC、网络服务、历史、依赖或已批准架构。

## 复用与许可

按已批准的 [REUSE](../../.scratch/move/REUSE.md) 方案复用本项目 `TaskState`、状态信号、`AnimationPlayer`、`QuestionPanel` 和气泡组件。上游项目只作设计参考；本次未移植外部源码或增加依赖。四张 GIF 由用户提供，用户说明无需图片署名；本次未新增第三方源码许可条目。现有三张 GIF 与版权声明保持原样。

## 新素材配置

| 动作 | 画布/帧数/总时长 | 清单裁剪框 `[x,y,w,h]` | 播放 |
|---|---|---|---|
| `reading.gif` | 313×418 / 12 帧 / 2400 ms | `[54,29,214,365]` | 循环，OCR 与审阅 |
| `thinking.gif` | 443×443 / 8 帧 / 960 ms | `[80,25,271,389]` | 循环，确认后的等待 |
| `answering.gif` | 313×418 / 12 帧 / 2040 ms | `[37,16,270,386]` | 一次，2600 ms 上限 |
| `error.gif` | 313×418 / 12 帧 / 2040 ms | `[14,53,272,343]` | 一次，2600 ms 上限 |

使用 Qt `QImageReader` 逐帧读取，四张均可解码，角落 alpha 为 0，可见像素范围均在配置裁剪框内。抽查首帧、中帧、末帧及实际 128×128 缩放输出，动作分别为放大镜阅读、灯泡思考、抬手彩纸回应和灯泡变暗后的摊手；缩放后角色完整可见。逐帧裁剪、透明和真实播放器结束/循环另有自动化测试。用户确认 Windows 整体人工验收通过；长时间播放未单独测量。

动作扩展仍按已批准的边界进行：七个已配置动作可替换同名 GIF，或为已有动作在 `variants` 增加独立文件名的变体，保持相同循环策略并重新验证裁剪和时长；还可沿现有 `idle_actions` 机制增加一次性待机小动作。全新动作名、鼠标事件或业务阶段需要修改允许键、状态映射或事件接线及相应测试，不能仅靠清单增加。通用装扮包编辑器属于后续 Phase 04.1。

## 验证

环境：Windows，Python 3.12，PySide6 Qt offscreen，uv 锁文件；合成截图帧、OCR 文本和知识服务替身，无真实截图、模型推理或知乎 API 请求。

| 命令 | 实际结果 |
|---|---|
| `uv lock --check` | 通过，49 个锁定包 |
| `uv sync --locked` | 通过；默认客户端环境移除了服务端专属包 |
| `uv sync --locked --all-packages` | 通过；恢复工作区服务端包以运行全量测试 |
| `uv run --locked ruff check .` | 通过 |
| `uv run --locked ruff format --check .` | 通过，87 文件已格式化 |
| `uv run --locked --all-packages pytest -q` | 通过，342 passed in 32.79s |

标准 `uv run --locked pytest -q` 在默认客户端环境因服务端测试导入 `fastapi` 失败于收集阶段，2 个错误、无测试运行。补充 `--all-packages` 使用锁定的工作区依赖，未增加或更新依赖。聚焦测试覆盖正常链路、确认前请求为零、空 OCR、知识服务失败与重试、长等待继续、取消、旧任务信号、审阅面清理、GIF 回退、动作结束和退出计时器。没有跳过或禁用测试。

## 合成性能观察

执行 `$env:PYTHONPATH = (Get-Location).Path; $env:UV_CACHE_DIR = Join-Path (Get-Location) '.uv-cache'; uv run --locked --all-packages python .scratch/move/perf_probe.py`。接入四张 GIF 后单次合成样本：500 次状态切换含 Qt 事件处理，墙钟 1582.15 ms、进程 CPU 1546.88 ms；进程工作集由 62.49 MiB 到 66.27 MiB。随后 1006.69 ms 的 offscreen 空闲期记录 CPU 0.0 ms、工作集 66.51 MiB；关闭后工作集 66.54 MiB，播放器和气泡打字/隐藏计时器均停止。此前缺图回退样本为 500 次 1449.65 ms 墙钟、1421.88 ms CPU、62.66→63.61 MiB；两次均是单次运行，不能作为稳定差值或真实桌面性能结论。该脚本只测合成 UI 状态反馈，不包含真实 OCR、Windows 桌面渲染、长期内存稳定性；关闭后内存未回到初值，Qt/Python 缓存可能保留，未据此声称无泄漏。

## 人工验收与素材

当前正式素材包共七张 GIF，四张任务素材已配置。可选键保留缺图时同包 `idle` 回退的兼容行为。用户确认 Windows 整体人工验收通过；未提供逐项 GIF 观察或显示缩放记录，不将这些内容写成独立测量结论。

Windows 单屏验收清单包括主动截图/取消、OCR 与审阅、确认前无知识服务请求、长等待继续/停止、回答与失败、任务中点击和拖拽、重拍、新任务、退出。用户于 2026-11-30 确认本次人工验收通过；详细清单和证据边界见任务 [HANDOFF](../../.scratch/move/HANDOFF.md)。

## 人工验收发现的终态动作回放问题

用户报告回答后日常点击与拖拽会重播 `answering`。检查确认三个 GIF 文件及动作画面各不相同；失败回归测试复现：回答或错误动画结束后，点击结束又进入 `answering`/`error`。原因是控制器保留 `ANSWER_READY`/`FAILED` 终态，临时动作结束时的恢复路径再次映射到终态动画。`PetWindow` 现按 task ID 和终态记录反应是否已播放，避免重复；新任务和重试仍可触发新反应，回答在点击期间到达时也会在点击后播放一次。未改变业务状态、公共接口、素材清单或依赖。

修复验证：先有 2 个预期失败；修复后 `uv run --locked pytest -q tests/test_pet_window.py` 为 39 passed，`uv run --locked pytest -q` 为 343 passed in 34.30s；Ruff 检查及格式检查通过。此处记录的是修复当时的自动化结果；用户随后确认整体人工验收通过。

人工验收时另遇到客户端显示“知识服务暂不可用”：本机后端 `/health` 返回 200，但 HTTPX 继承 Windows 系统代理访问回环地址得到 502。客户端已对本地 HTTP 回环地址绕过环境代理，远程 HTTPS 代理行为不变；无效代理下连接本地 HTTP 替身服务的问答回归通过。该连接修复详见任务 [HANDOFF](../../.scratch/move/HANDOFF.md) 和 [服务端排查说明](../../server/README.md)。修复后全量测试 345 passed；用户随后确认整体人工验收通过，未另存真实回答样本或请求日志。
