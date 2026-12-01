# 04.2 装扮切换交付证据（用户已确认人工验收通过）

> 2026-12-01 用户确认首次验收问题修复后的复验通过；`ROADMAP.md` 04.2 已勾选。用户未提供逐项操作结果、Windows 版本或屏幕缩放记录，因此这些细节仍不能作为已测证据。自动化与资源测量结果见下文。

## 2026-12-01 首次可见界面验收反馈

用户截图显示选择器被完整清单错误路径撑宽，`qa_swap` 处于禁用状态。已核查用户按本报告旧版 PowerShell 命令生成的临时 `qa_swap/manifest.json`：文件以 `EF BB BF` 开头；Python `json.loads(..., encoding='utf-8')` 报 `Unexpected UTF-8 BOM`，因此加载器正确判定该包不可用。已仅移除该临时文件的 BOM，未修改其余清单内容；重新调用 `OutfitCatalogLoader.load('qa_swap')` 已成功。验收命令改为无 BOM UTF-8 写入。

选择器改为固定 320 px 宽；无效包按钮只显示“不可用”，完整错误原因放在悬停提示中。新增长路径回归测试先失败（弹窗宽 4390 px），修复后选择器测试 3 passed。完整回归 `uv run --locked --all-packages pytest -q --basetemp=.scratch/dressup-change/pytest-manual-feedback` 为 **436 passed, 1 skipped in 39.08s**；Ruff 检查及格式检查通过。用户随后确认复验通过；此前展示故障的截图只作为问题证据。

> SPEC 与 PLAN 已获用户批准；代码、自动化回归、离屏资源探针和用户人工验收确认均已记录。

## 改动与接口

- 新增 `ui/outfit_catalog_loader.py`：只发现现有角色根包 `classic` 和直接子目录 v2；调用 04.1 `load_catalog` 完整校验，按 ID 再加载时重新校验；拒绝链接的 `outfits/` 容器及混入其中的 v1 清单；无效包不影响其余包，`classic` 保留目录不会重复显示。
- 新增 `ui/outfit_picker.py`：右键“桌宠装扮”后的 320 px 宽选择列表；标识当前项、禁用无效项并在悬停提示中展示原因，不拥有活动装扮。
- 扩展 `AnimationPlayer.clear()`：停止并解除旧 `QMovie` 的父对象关系，再安排 Qt 延迟删除，清空播放器与帧缓存。`PetWindow.active_outfit_id` 和 `switch_outfit(outfit_id: str) -> bool` 管理会话内切换；成功时重置索引/计时器并按当前任务状态重播，失败回退旧包或占位角色。旧任务和知识请求契约未变。
- `PetWindow` 仍是活动 catalog 唯一所有者，调用 `resolve_animation(catalog, state)` 保证同包解析；没有创建并行可变的 `ActiveOutfitResolver`。此项是架构 §6 提案的最小落地方式，已同步 §6/§7.2；持久化仍留给 04.3。
- 更新 README、架构与文档索引。没有新 Python 依赖、正式 GIF、第三方源码/测试/素材，也没有更改 04.1 manifest、服务端、OCR 或历史协议。外部固定提交和 MIT/素材授权边界见 `.scratch/dressup-change/REUSE.md`；`THIRD_PARTY_NOTICES.md` 无新增义务。

## Red → Green 与问题处理

| 场景 | 失败证据 | 修复后证据 |
|---|---|---|
| 多包发现 | 新测试收集阶段缺 `outfit_catalog_loader` | 发现+04.1 回归 25 passed, 1 skipped |
| 旧播放器清理 | 新测试报 `AnimationPlayer` 缺 `clear` | `tests/test_pet_animations.py` 26 passed |
| Qt 延迟删除 | 首次播放器文件回归在随后 GIF 测试中进程中止；单测独立通过、与后续测试成对复现 | `QMovie` 安排删除前脱离即将销毁的父对象；成对 2 passed，整文件 26 passed |
| 窗口切换 | 新测试因缺 `OutfitCatalogLoader` 接线失败 | 窗口与问答相关回归 76 passed |
| 占位角色回退 | 同步播放失败时旧 catalog 为 `None`，报 `AttributeError` | 切换测试 5 passed，失效播放保持占位角色 |
| 保留 ID | `outfits/classic/` 导致列表重复 `classic` | 发现测试 5 passed，根包只显示一次 |
| 菜单入口 | 新选择器测试收集阶段缺 `outfit_picker` | 菜单/切换测试 10 passed |
| 答案保留 | 切换失败时旧错误反馈会覆盖短回答气泡 | 错误改用 `QToolTip`，切换测试 6 passed，现有回答保持可见 |
| 目录边界 | `outfits/` junction 指向角色根目录外时能加载外部包 | 边界测试先失败，再拒绝链接的容器；发现测试 7 passed |
| v2 限定 | v1 清单放入 `outfits/winter/` 时可被当成可选装扮 | 边界测试先失败，再核对加载所得 catalog ID；发现测试 7 passed |

初次切换测试另因测试假控制器缺 Qt 信号、Windows 路径分隔符断言不匹配而失败；修正测试夹具和路径比较后复跑。这两项不是产品故障。测试没有跳过、放宽目标断言或引入依赖来消除失败。

## 最终自动化与运行证据

环境：Windows 11 10.0.26200、Python 3.12.13、PySide6 6.12.0、Qt `offscreen` 测试平台、uv 锁定环境。

| 命令 | 实际结果 |
|---|---|
| `uv lock --check` | 通过，49 packages |
| `uv sync --locked --all-packages` | 通过；uv 因缓存/目标磁盘硬链接不可用而回退复制，无依赖声明改动 |
| `uv run --locked ruff check .` | 最终复跑通过，`All checks passed!` |
| `uv run --locked ruff format --check .` | 曾因混合换行失败；针对受影响文件格式化后最终复跑通过，103 files already formatted |
| `uv run --locked pytest -q tests/test_outfit_discovery.py tests/test_outfit_picker.py tests/test_outfit_switching.py tests/test_outfit_catalog.py tests/test_outfit_resolution.py tests/test_pet_animations.py tests/test_pet_action_menu.py tests/test_pet_window.py tests/test_task_feedback.py tests/test_answer_display.py --basetemp=.scratch/dressup-change/pytest-focused` | 136 passed，1 skipped，15.77 s；之后增加占位角色与保留 ID 回归，最终全量结果见下 |
| `uv run --locked --all-packages pytest -q --basetemp=.scratch/dressup-change/pytest-full` | 431 passed，1 skipped，48.74 s；之后仅做解析器原位复用整理及保留 ID 修复，最终复跑记录于 HANDOFF |
| `uv run --locked --all-packages pytest -q --basetemp=.scratch/dressup-change/pytest-full-final` | 432 passed，1 skipped，42.87 s；随后新增三项边界回归 |
| `uv run --locked --all-packages pytest -q --basetemp=.scratch/dressup-change/pytest-full-boundary-final` | **435 passed，1 skipped，46.56 s**，包含短回答保留、目录链接和 v1 子包回归 |
| `git diff --check` | 通过；仅有 Git 提示工作区 LF 将在后续写入时转为 CRLF |

跳过项为 `tests/test_outfit_catalog.py` 的 GIF 文件符号链接逃逸测试：当前 Windows 会话缺创建符号链接权限（WinError 1314）。既有目录 junction 逃逸测试已在全量回归中通过；不能把跳过项当成实测通过。

## 资源测量

命令：`uv run --locked python -c "import runpy; runpy.run_path('.scratch/dressup-change/perf_probe.py')"`。探针用本仓库现有 GIF 的临时副本生成 `classic`、`winter`、`spring` 三套包，在同一离屏 Qt 事件循环执行 60 次切换，每次处理 Qt 延迟删除事件；测量发现耗时、切换耗时、Windows 进程工作集和播放器缓存。

| 指标 | 数值 |
|---|---:|
| 发现 3 包 | 23.077 ms |
| 60 次切换中位 / 最大 | 11.677 / 14.311 ms |
| 切换前 / 后进程工作集 | 75.602 / 75.430 MiB |
| 窗口关闭后工作集 | 74.277 MiB |
| 切换期间最多缓存 `QMovie` / 帧 | 1 / 2 |
| 关闭后缓存 `QMovie` | 0 |

探针第一次运行因 `ctypes` Windows 句柄类型声明错误失败，且异常清理时有 GIF 文件句柄未释放；修正句柄类型及 `try/finally` 后完成。第一次成功探针未主动排空 Qt 延迟删除队列，工作集从 75.957 升到 140.699 MiB；加入与真实事件循环等价的延迟删除处理后得到上表。此测量只覆盖临时包、单次短时运行及离屏 Qt；长期稳态、不同素材体积和可见 Windows 界面尚未测量，不能据此声称所有配置下无卡顿。

## 人工复验步骤（供后续回归使用）

1. 在仓库根目录用以下 PowerShell 命令创建一套仅用于验收的 v2 包；命令会在目标目录已存在时停止，不覆盖既有装扮。它只复制本仓库 GIF，并交换待机/点击的文件引用，使画面易于区分。验收后仅移除自行新建的 `qa_swap` 目录，不动根包或用户历史。

   ```powershell
   $characterRoot = (Resolve-Path 'kanshan_pet/assets/characters/kanshan').Path
   $qaPack = Join-Path $characterRoot 'outfits/qa_swap'
   if (Test-Path -LiteralPath $qaPack) { throw "测试目录已存在：$qaPack" }
   New-Item -ItemType Directory -Path (Join-Path $qaPack 'animations') -Force | Out-Null
   Copy-Item -Path (Join-Path $characterRoot 'animations/*.gif') -Destination (Join-Path $qaPack 'animations')
   $qaManifest = Get-Content (Join-Path $characterRoot 'manifest.json') -Raw -Encoding UTF8 | ConvertFrom-Json
   $qaManifest.schema_version = 2
   $qaManifest | Add-Member -NotePropertyName display_name -NotePropertyValue '验收测试装扮'
   $qaManifest.animations.idle = [pscustomobject]@{file='clicked.gif'; repeat=$true; source_box=@(15,103,274,414)}
   $qaManifest.animations.clicked = [pscustomobject]@{file='idle.gif'; repeat=$false; source_box=@(41,43,233,351); max_duration_ms=1600}
   $utf8NoBom = New-Object System.Text.UTF8Encoding $false
   [System.IO.File]::WriteAllText((Join-Path $qaPack 'manifest.json'), ($qaManifest | ConvertTo-Json -Depth 10), $utf8NoBom)
   ```
2. 运行 `uv run --locked python -m kanshan_pet`。右键看山 → “桌宠装扮”，确认 `classic` 为当前项、`qa_swap` 可选；切到 `qa_swap`，观察待机和点击画面变化，拖动看山并核对位置/大小/透明命中区域。切回 `classic`，确认原动画恢复。
3. 主动截图并进入 OCR 审阅；切换装扮，确认审阅内容保留、桌宠能继续互动。确认提问后在等待回答期间再次切换，确认等待反馈来自新包（缺 `thinking` 时应使用新包待机）、回答仍能正常显示，取消/重试仍可用。无需为验收反复调用真实知乎 API；可在现有本地假服务配置下验证问答路径。
4. 另建一个缺少 `idle.gif` 的无效 v2 目录，重开装扮列表，确认它不可选择且有原因，原装扮仍可用。测试列表打开后删除 `qa_swap/animations/idle.gif` 再选择该包，确认失败反馈且原包、当前问答和窗口保持可用；恢复文件后可再次选择。
5. 连续切换数次并退出；确认无残留窗口、异常 GIF 播放或卡顿。后续复验应记录 Windows 版本、屏幕分辨率/缩放、各步骤实际结果与未测项。

人工测试目录位于项目资源目录中，确保只创建自有临时素材并在测试后移除；不要覆盖根包、原有 GIF 或用户截图历史。用户已确认 04.2 复验通过；逐项实机记录和显示配置未提供。
