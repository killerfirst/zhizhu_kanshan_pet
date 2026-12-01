# 03.7 首次使用引导交付证据（已通过人工验收）

## 变更与边界

- 新增 `FirstTimeStore`：通过现有 PySide6 `QSettings` 的 INI 格式，在 `QStandardPaths.AppLocalDataLocation/first_time.ini` 只保存 `first_time/v1/completed=1`。只读检查不创建文件；无效值不覆盖；写入失败返回 `False`。
- 新增 `FirstTimeGuide`：桌宠旁可操作的两按钮窗口，说明由用户主动截图、检查文字和确认提问；在可用屏幕区域内定位，跟随桌宠移动。
- `PetWindow` 在空闲且可见时展示一次；确认、引导截图或菜单截图尝试写入完成标记。任务变化和退出收起窗口，写入失败只在本会话收起。`app.main()` 在窗口显示后注入存储。
- 未修改 OCR、问答、截图历史、气泡公共契约或网络数据流；无外部源码导入、第三方署名或新增依赖/许可证文本需求。参考仓库只作只读研究，分类见 [REUSE.md](../../.scratch/first_time/REUSE.md)。

## Red → Green → Refactor → Verify

1. `tests/test_first_time_store.py` 首次运行因模块缺失而收集失败；最小存储实现后 5 项通过。
2. `tests/test_first_time_guide.py` 首次运行因模块缺失而收集失败；控件实现后 2 项通过。窄可用区域新增测试先失败，限制宽度后 3 项通过。
3. `tests/test_pet_window.py -k first_time` 首次运行 4 项因公开接线方法缺失而失败；接线后通过。随后补菜单隐藏状态及移动/退出覆盖。已完成用户重复截图会重复写标记的测试先失败，修正后共 7 项通过。
4. `tests/test_app_entrypoint.py -k main_creates` 新断言先失败；应用接线后通过。真实独立进程以隔离路径验证首次提示、确认及两次重启不再提示。

## 实际命令与结果

执行环境：Windows、Python 3.12、PySide6 Qt `offscreen` 平台；独立进程测试通过显式临时路径隔离用户配置。

| 命令 | 结果 |
|---|---|
| `uv lock --check` | 通过，49 个包解析一致 |
| `uv sync --locked` | 通过；只同步客户端包 |
| `uv run --locked ruff check .` / `ruff format --check .` | 格式修正后均通过 |
| `uv run --locked pytest -q` | 首轮在服务端测试收集时因默认客户端环境缺少 `fastapi` 报 2 个错误；不是功能测试失败 |
| `uv sync --locked --all-packages` | 通过；从既有锁文件同步服务端依赖，无声明变更 |
| `uv run --locked --all-packages pytest -q` | **394 passed in 49.56s** |
| `uv run --locked pytest -q tests/test_app_entrypoint.py -k real_process_first_then_two_restarts` | 1 passed in 6.06s |

## 人工验收与剩余风险

自动化验证覆盖真实 Qt 事件循环、菜单、拖拽/移动、任务优先、失败写入和退出，以及真实进程跨重启标记。用户于 **2026-12-01** 明确确认 03.7 人工验收通过；本报告据此将 `ROADMAP.md` 03.7 标记完成。用户未提供逐项操作记录、显示器数量、DPI 档位或截图证据，因此这些实机配置不单独记为已验证；`offscreen` 自动化结果也不作为多屏/DPI 实测证据。真实知乎 API 未调用，本任务无需调用。引导窗口无新增定时器、线程或后台服务；本次未测稳态 CPU/内存。
