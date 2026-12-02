# 04.3 待机与偏好交付记录

> 2026-12-01，用户确认人工验收通过，`ROADMAP.md` 04.3 已完成。

## 变更证据

- 新增 `infrastructure/preferences.py`：`PetPreferences`、`PreferenceLoadResult`、`PreferenceStore`、`PreferenceSaveError`。JSON v1 只含 `schema_version`、`active_outfit`、`idle_variant`、`idle_actions_enabled`；读入严格校验，写入同目录临时文件并原子替换。损坏文件在用户主动保存前复制备份；不可读和更高版本拒绝覆盖。
- 适配 `ui/pet_window.py`：启动恢复装扮/待机/开关，固定当前包待机序号，控制小动作计时；成功操作立即尝试保存，保存失败提示会话有效。切换装扮重置序号并关闭旧待机弹窗；任务状态优先，退出清理计时器和播放器。
- 新增 `ui/idle_preference_picker.py`，在 `ui/pet_action_menu.py` 增加“待机设置”入口；原“设置”仍属 04.4。新增三份聚焦测试并扩展菜单与装扮回归测试。
- 更新 `README.md`、`docs/ARCHITECTURE.md`、`docs/INDEX.md` 和本报告；长期复用决策见 [复用记录](../reuse/pet-preferences.md)。没有更改 OCR IPC、HTTP API、装扮 manifest、历史数据、依赖声明或锁文件。

**复用和许可：** 直接复用的是本项目已有组件；外部项目仅研究参考，没有导入代码、测试或素材，因此无新增第三方版权/许可证声明。详细分类见 [REUSE.md](../../.scratch/preference/REUSE.md)。

## 测试与运行证据

人工验收反馈“待机小动作”点击后看不出变化。原生 Windows Qt 回归复现了偏好已保存但界面缺少反馈的情况。弹窗现在保留并即时显示开关状态，当前装扮无素材时也会提示。鼠标回归覆盖无素材时切换和保存，以及有素材时启动、停止计时器。用户在修复后确认人工验收通过。

本次修复后，原生 Windows Qt 的弹窗和偏好集成测试 15 通过。`uv run --locked --all-packages pytest -q --basetemp=.scratch/preference/pytest-toggle-full` 全量 472 通过、1 跳过，耗时 52.89 秒，跳过项需要 Windows 符号链接权限。改动文件的 Ruff 代码和格式检查均通过。

- Red → Green：偏好存储、窗口恢复与待机行为、弹窗入口均先以失败测试确认新契约；旧弹窗跨装扮保留问题也经失败测试复现后修复。任务反馈单帧合成素材会立即结束，回归用受控任务状态验证终态记录和偏好更改后的优先级。
- 最终聚焦及相关回归：`uv run --locked pytest -q tests/test_preferences.py tests/test_idle_preference_picker.py tests/test_pet_preferences_integration.py tests/test_pet_action_menu.py tests/test_outfit_switching.py tests/test_pet_window.py tests/test_pet_animations.py tests/test_task_feedback.py --basetemp=.scratch/preference/pytest-final-focused`，**121 通过**。其后补充的存储和失效资源边界测试：对应两文件，**32 通过**。
- 全量：`uv run --locked --all-packages pytest -q --basetemp=.scratch/preference/pytest-final-complete`，**471 通过、1 跳过**，58.57 秒。跳过 `tests/test_outfit_catalog.py:168`：当前 Windows 用户缺少创建符号链接权限，WinError 1314。
- 原生 Windows Qt 平台：`QT_QPA_PLATFORM=windows` 下运行待机集成和选择弹窗测试，**14 通过**，1.49 秒。此项是自动化平台测试，不等于可见桌面人工验收。
- `uv lock --check` 通过（49 个包）；`uv sync --locked` 通过；`ruff check . --extend-exclude .pytest-tmp` 通过；`ruff format --check . --extend-exclude .pytest-tmp` 通过（108 个文件）。常规 `ruff check .` 曾因既有 `.pytest-tmp/` 权限拒绝访问而退出 1；指定排除后源码检查通过。`git diff --check` 通过。

## 性能与资源证据

环境：Windows 11 家庭中文版 build 26200；本项目锁定 uv 环境；Qt offscreen；合成 `winter` 包使用仓库内测试 GIF。命令：`PYTHONPATH=<仓库根目录> uv run --locked python .scratch/preference/perf_probe.py`。50 次偏好读写、60 次两套装扮交替切换，测得：

| 指标 | 本次实测 |
|---|---:|
| 偏好读取中位 / 最大 | 0.153 / 0.298 ms |
| 偏好写入中位 / 最大 | 2.149 / 3.147 ms |
| `PetWindow` 构建 | 56.272 ms |
| 装扮切换中位 / 最大 | 16.037 / 20.181 ms |
| 启动、60 次切换与关闭期间进程 CPU 时间 | 937.500 ms |
| `tracemalloc` Python 堆峰值 | 0.514 MiB |
| 关闭前 / 关闭后播放器缓存数 | 1 / 0 |
| 关闭后待机计时器活动 | `False` |

这是短时合成负载，不能推断长期稳态 CPU/内存、真实多显示器或高 DPI 行为；没有网络或 OCR 性能影响的测量必要，因为本次未改变其路径。

## 验收记录与已知限制

- 人工验收结论来自用户确认，逐项结果和显示器缩放配置未单独提供。
- 偏好序号依赖当前包 `variants["idle"]` 的顺序，作者重排变体可能改变选中画面；若要稳定 ID，须另行批准 manifest 契约变更。
- 存储仅支持当前单进程单写者；若未来引入设置子进程或并发写者，须另行设计一致性策略。
- `.scratch/` 被 `.gitignore` 忽略，任务 SPEC/REUSE/PLAN/HANDOFF 和探针当前仅在工作区。

2026-12-02，用户再次确认新版经典装扮随机待机、点击及功能动画优先级的人工验收通过。新的调度契约和验证范围见 [动画状态](../design/ANIMATION-STATES.md) 与 [Phase 05 验收记录](phase05-history-and-feeding.md)。上文实测性能数据属于原有版本，不作为新版动画性能数据。
