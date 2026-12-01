# 04.1 装扮包格式交付证据（用户已确认人工验收通过）

> 2026-12-01。代码和自动化验证已执行；用户确认人工验收通过，`ROADMAP.md` 04.1 已勾选。用户为简化交付未提供逐项结果或显示配置，以下仅记录确认结论，不推断具体观察。

## 改动与边界

- `kanshan_pet/domain/outfit.py` 定义九种逻辑状态、装扮 catalog 数据及同包 `resolve_animation`。`ui/animation_catalog.py` 兼容原 v1 入口并解析 v2；v2 增 `display_name`，ID 取目录名；旧类型导入路径仍可用。
- 新格式仅加载调用者指定的单个包；当前 `PetWindow` 仍使用根 v1 包。没有自动发现/切换、投喂触发、设置/偏好、后端/历史更改，也没有新依赖或新 GIF 素材。
- `docs/design/OUTFIT-PACK.md`、`ANIMATION-STATES.md` 和 README 给出目录、字段与状态规则。测试覆盖 v1/v2、无效清单、GIF/目录链接逃逸、当前包 idle 回退、Qt 播放与关闭。
- 外部 `dsh-pet-indesktop` 固定提交和许可评估见 `.scratch/dress-up pack/REUSE.md`。外部代码、测试和素材均未导入；`THIRD_PARTY_NOTICES.md` 无需修改。

## Red → Green 证据

- 新 v2 catalog 测试首次 `17 failed, 1 skipped`：缺元数据、`expected_display_size` 入口及 v2 解析。实现后同组连既有动画测试 `43 passed, 1 skipped`。
- 新 `resolve_animation` 测试在模块不存在时收集失败；实现后与 catalog 测试通过。
- Windows 目录 junction 测试分别先报 `DID NOT RAISE ValueError`，随后补装扮目录与 `animations/` 目录链接检查，各复验 `1 passed`。GIF 文件符号链接测试因本机缺创建权限跳过；代码用解析后的路径约束，仍需在支持符号链接的平台实测。
- 伪装为 `.gif` 的 PNG 测试先复现加载器接受该文件；增加 Qt 解码格式检查后，异常与正常包聚焦测试 `3 passed`。
- 未知状态原先被误报为“三核心动画缺失”；调整测试预期后先得到 `1 failed`，区分缺核心与未知状态错误后，catalog 与既有 GIF 测试 `46 passed, 1 skipped`。
- 新播放与窗口关闭测试直接由既有 `AnimationPlayer`/`PetWindow` 行为满足；为其增加回归覆盖，没有为制造红灯而改播放器或切换代码。

## 命令与结果

| 命令/范围 | 结果 |
|---|---|
| `uv lock --check` | 通过，49 packages 已解析 |
| `uv sync --locked` | 通过；默认仅同步客户端包，移除了服务端专属依赖 |
| `uv sync --locked --all-packages` | 通过；恢复同一锁文件中的服务端包，未改变依赖声明 |
| `uv run --locked ruff check .` | 通过，`All checks passed!` |
| `uv run --locked ruff format --check .` | 通过，98 files already formatted |
| `uv run --locked pytest -q tests/test_outfit_catalog.py tests/test_outfit_resolution.py tests/test_pet_animations.py tests/test_pet_window.py tests/test_animation_state.py tests/test_task_feedback.py --basetemp=.scratch/outfit-focused-final --tb=short` | 104 passed, 1 skipped，14.91 s；后续另加两个目录链接测试 |
| `uv run --locked --all-packages pytest -q --basetemp=.scratch/outfit-full-final-2 --tb=short` | **419 passed, 1 skipped，49.98 s** |
| `git diff --check` | 通过；Git 仅提示 CRLF 转换警告 |

首次不指定 `--basetemp` 的基线测试因系统 pytest 临时目录权限报错；指定仓库内临时目录仍受沙箱拒绝，获准在沙箱外执行后 `24 passed`。首次全量测试在仅同步客户端依赖的环境中因缺 `fastapi` 在收集阶段失败；`--all-packages` 同步后全量通过。两者均未通过改代码、安装未声明依赖或跳过用例掩盖。

## 性能与资源观测

环境：Windows 11 家庭版 10.0.26200，Python 3.12.13，锁定 uv 环境，仓库现有 GIF 的临时副本；命令 `uv run --locked python '.scratch/dress-up pack/perf_probe.py'`。每组连续加载 20 次，使用 `perf_counter` 计时、`tracemalloc` 记录 Python 分配峰值；每组播放一次 idle 后停止并销毁测试播放器。

| 包 | 中位加载 ms | 最大加载 ms | Python 分配峰值 KiB | 停止后活动播放/计时器 |
|---|---:|---:|---:|---|
| v1 七状态 | 6.412 | 13.376 | 44.3 | 无 |
| v2 最小三状态 | 3.388 | 4.142 | 14.2 | 无 |
| v2 全九状态 | 9.877 | 11.252 | 21.8 | 无 |

`AnimationPlayer.stop()` 后仍缓存 1 个 `QMovie`，直到播放器销毁；这是现有行为，04.2 切换时清理旧缓存另有任务。探针首次因未销毁测试播放器而无法清理 Windows 临时 GIF，修正探针销毁顺序后 exit 0。上述数字不代表进程总内存、稳态 CPU 或长期运行表现；这些未测。

## 人工验收与证据边界

- 用户于 2026-12-01 确认本任务人工验收通过；未提供逐项操作结果、屏幕缩放比例、截图或环境记录。因此不声称各动画、缺图回退与退出分别取得了可归档的实机观察数据。自动化 Qt offscreen 结果仍按上文单独记录。
- 当前 Windows 会话无法创建 GIF 文件符号链接，相关 1 项测试跳过；两个目录 junction 逃逸测试实际通过。可在具备符号链接权限的环境复测。
- v2 装扮的应用内发现与切换、缓存释放、任务不中断属于 04.2；投喂交互属于 05.4。本次不声称这些行为已实现。
