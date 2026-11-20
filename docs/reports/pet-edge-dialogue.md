# Pet 边缘吸附与对话气泡交付记录

> 状态：功能已实现；用户确认当前版本的全部人工验收通过。48/49 像素边界测试和全量回归已通过；未提交。

## 2026-11-20 工程收尾复核

本次工程收尾没有修改业务源码。`snap_to_outer_edge` 的默认阈值现为 **48 Qt 逻辑像素**，`PetWindow` 未覆盖该默认值。最初获批规格与测试按 16/17 像素编写；代码调整到 48 后，复核时出现 5 个旧边界断言失败。用户随后明确确认本次功能的全部人工验收已通过，因此将现行规格和两份边界测试同步为 **48 像素内吸附、49 像素外不吸附**，重新运行自动化验证。原 16 像素版本的资源采样仍作为历史证据，不能代替对新阈值的性能复测；本次阈值调整只改变一次拖拽释放时的几何比较，未新增长运行资源。

| 本次命令 | 当前结果 |
|---|---|
| `uv lock --check` | 通过，解析 47 packages |
| `uv sync --locked` | 通过，检查 41 packages |
| `uv run --locked ruff check .` | 通过 |
| `uv run --locked ruff format --check .` | 通过，22 files already formatted |
| `uv run --locked pytest -q tests/test_dialogue_bubble.py tests/test_dialogue_lines.py tests/test_dialogue_text.py tests/test_bubble_geometry.py --tb=line` | **17 passed** |
| `uv run --locked pytest -q tests/test_edge_snap.py tests/test_pet_window.py --tb=line` | **36 passed**，含 48/49 像素窗口与纯函数边界 |
| `uv run --locked pytest -q --tb=line` | **70 passed** |
| `git diff --check` | 退出码 0；仅有工作区原有 LF/CRLF 提示 |

原 5 项失败分别位于 `tests/test_edge_snap.py::test_threshold_and_corners` 的四边参数，以及 `tests/test_pet_window.py::test_drag_release_snaps_only_inside_threshold[17]`；它们在 48 像素代码下仍要求 17 像素外不吸附。同步边界为 48/49 后，相关测试与全量回归均通过。测试还保留角落、接缝、负坐标及拖拽生命周期覆盖。`uv sync --locked` 在后续最终检查中通过；原生 Windows 资源采样未重跑，本次也不重复人工验收。

**人工验收证据边界：**用户先前确认新 GIF 已验证通过，本次进一步明确确认边缘吸附和对话气泡的全部人工验收通过，并要求不重复已完成的验收。本报告据此记录用户验收结论；未收到显示器配置、逐项观察或原始截图/录屏，故不声称本次工程收尾亲自在某种多屏配置下重新验证。后续涉及截图坐标、OCR 或网络的 Phase 01/02 任务不包含在本轮人工验收内。

## 范围与变更

- `kanshan_pet/ui/edge_snap.py`：当前默认 48 Qt 逻辑像素外侧边缘吸附，排除相邻显示器可用区接缝；仅拖拽释放路径由 `pet_window.py` 调用。原获批参数为 16，现行参数在用户人工验收确认后已同步到规格和测试。
- `kanshan_pet/ui/bubble_geometry.py`：最小适配上游 `bubble_rect_for_anchor`；`dialogue_text.py`、`dialogue_lines.py`、`dialogue_bubble.py`：纯文本字素分页、长度相关逐字速度、事件台词与唯一 Qt 气泡窗口。
- `pet_window.py`：单一气泡所有权、公开 `show_message(text, kind)`、有效互动接线、移动跟随和退出清理。`app.py`、三张 GIF/manifest、OCR、后端、历史、依赖声明及锁文件未因本任务修改。
- 原任务新增五份对应测试并扩充 `tests/test_pet_window.py`；本次仅将 `tests/test_edge_snap.py`、`tests/test_pet_window.py` 的边界断言同步到 48/49 像素。同步 README、PRD、ARCHITECTURE、ADR、ROADMAP、INDEX、任务交接、复用记录与本报告。

## Red → Green → Refactor → Verify

各层先加入失败测试，再加入最小实现：`edge_snap` 与拖拽事件分别从缺少模块及 16 像素内不吸附失败开始；气泡几何/字素规则、Qt 气泡、固定台词分别先因缺少接口失败。翻页时过早点击会跳过剩余文字、换行刚好落在分页边界会超行，两处均补失败测试再修复。随后只格式化本次改动的 Python 文件，未改动锁文件或其他模块。

## 原实施阶段的自动化与运行证据（16 像素版本，历史记录）

环境：Windows 11 `10.0.26200`，Python 3.12，PySide6/Qt 6.12.0；原生 Qt 平台 `windows`。当前仅一块显示器：`geometry=(0,0,1536,960)`、`availableGeometry=(0,0,1536,912)`、`devicePixelRatio=1.25`。pytest 使用 Qt `offscreen` 平台。

| 命令或检查 | 实际结果 |
|---|---|
| 开工基线：`uv run --locked pytest -q tests/test_pet_window.py tests/test_pet_animations.py tests/test_app_entrypoint.py` | 34 passed |
| `uv lock --check` | 通过，解析 47 packages |
| `uv sync --locked` | 通过，检查 41 packages |
| `uv run --locked ruff check .` | 通过 |
| `uv run --locked ruff format --check .` | 通过，22 files already formatted |
| `uv run --locked pytest -q` | 当时为 70 passed，0 failed，0 skipped；当前 48 像素版本另见本报告开头的重新运行结果 |
| `git diff --check` | 退出码 0；仅有现存工作区换行符提示 |
| 原生 Windows `QApplication` 启动、`PetWindow.show_message("probe", kind="answer")`，运行事件循环 1.5 秒 | 100 ms 和 1000 ms 时桌宠与气泡均可见；关闭后均不可见 |
| 原生窗口 `QWidget.grab()` 预览 | 中文字体为 Microsoft YaHei UI；短、长文本气泡 PNG 生成于忽略目录 `.scratch/pet/edge_dialogue/`；人工视觉检查无文字截断 |

上述聚焦测试在原 16 像素版本覆盖四边和角落的 16/17 像素阈值、负坐标/接缝、真实 Qt 鼠标事件、无效点击和拖拽中断、GIF 回归、字素/Emoji、分段完整性、打字速度、答案优先级、翻页与计时器/窗口关闭。当前版本改为 48/49 像素边界并通过。单元测试不访问知乎服务、不使用真实截图或密钥。

## 复用与许可

已核对上游 `MerZlin/dsh-pet-indesktop` 提交 `34d810b1eadd98d00e7cb9b3b51428a45b5bf03e`。只适配 `pet/speech_bubble_text.py:bubble_rect_for_anchor` 的几何候选与避让算法，加入超出工作区时的尺寸约束、空工作区处理并移除未用方位参数。详情见 `docs/reuse/pet-edge-dialogue.md`；源文件、`THIRD_PARTY_NOTICES.md` 和 `licenses/dsh-pet-indesktop-MIT.txt` 保留 MIT 版权与许可。上游完整气泡、分页、素材及其它功能没有导入。

## Windows 人工验收与剩余限制

用户确认本轮功能的人工验收全部通过。本次工程收尾遵照要求未重复运行 `uv run --locked python -m kanshan_pet` 的手工矩阵，也未获得测试机器的显示器配置或逐项观察记录；其结果来源于用户确认，而非本次自动化运行。未来知乎回答接线、任务 ID 校验、OCR/网络失败与历史仍属后续任务，未实现。

## ROADMAP、工程规则与后续任务

Phase 02 的边缘吸附和漫画对话条目已依据用户人工验收确认及当前 70 项自动化回归勾选。Phase 01 的知乎接口、多屏/DPI 截图、常驻 OCR Worker、Qt 网络异步四项技术验证均未因此完成；截图、OCR、问答接线、历史、角色素材正式授权和打包仍按 ROADMAP 保留。人工验收虽已确认通过，显示器配置与逐项原始记录尚无归档，本报告保留该证据边界。

本次阈值变更暴露的“代码、规格、测试一度不一致”已由 `AGENTS.md` 的变更纪律、验证纪律和知识维护规则覆盖，没有形成值得跨任务新增的工程不变量；不提出 AGENTS.md 修订，也未修改该文件。建议下一个独立任务按 Phase 01 顺序核实知乎直答 Agent 官方接口、授权、凭据、限额与错误契约，再决定后续问答接线方案。

## 原生 Windows 资源采样（原 16 像素版本，未在本次重跑）

命令：`uv run --locked python -c "exec(open('.scratch/pet/edge_dialogue/perf_probe.py', encoding='utf-8').read())"`。脚本使用 Windows Qt 平台创建一个桌宠，立即用 Qt 测试事件执行 100 次点击，然后保留窗口约 5 分钟。内存由同一进程 PID 的 PowerShell `Get-Process` 读取；CPU 时间由 Python `time.process_time()` 读取。活动计时器包含桌宠与气泡所有子 `QTimer`。该脚本保存在被 Git 忽略的任务目录中，不进入产品包。

| 样本 | 单调时间 | 进程 CPU 累计 | 工作集 | 私有内存 | Qt 顶层窗口对象 | 活动定时器 | 气泡对象 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 启动 | 1.9 s | 0.312 s | 57,327,616 B | 27,381,760 B | 3 | 1 | 1 |
| 100 次点击后 | 4.3 s | 1.031 s | 66,658,304 B | 30,507,008 B | 3 | 3 | 1 |
| 待机至 306.3 s | 306.3 s | 6.391 s | 69,582,848 B | 32,268,288 B | 3 | 1 | 1 |

点击后至最终样本相隔 302.0 秒，进程 CPU 时间增加 5.360 秒，私有内存增加 1,761,280 B；这是一轮单屏采样，不能据此推断长期内存趋势。关闭后 `pet_visible=False`、`bubble_visible=False`，脚本退出码为 0。窗口数是 `QApplication.topLevelWidgets()` 的对象数，包含未显示的菜单和气泡，不等于 OS 可见窗口数。
