# Phase 01 高风险技术验证：阶段记录

> 2026-11-20。此报告记录已执行的技术实验与证据边界，**不是 Phase 01 完成声明**。原始脚本、合成样本和 JSON 位于本机被 Git 忽略的 `.scratch/check/`；逐条命令、原始数值与人工来源见该目录 `RESULTS.md`、`HANDOFF.md`。

## 范围和环境

用户批准本次不考虑多屏幕测试。C2 只验单屏缩放、物理框选、取消与边界；多屏、负坐标和混合 DPI 均不属于本次验收，单屏结论不得用于声称多屏兼容。`ROADMAP.md` 与 `docs/ARCHITECTURE.md` 第 10 节已同步该范围。用户设备只有一块实体屏幕。

Windows，项目受控 Python 3.12，锁定 PySide6 6.12.0、RapidOCR 3.10.0、ONNX Runtime 1.32.0、httpx 0.28.1。脚本只使用合成图像/文本与本机假 HTTP 服务；未接入产品源码，未发真实知乎请求，未使用 Access Secret。`docs/INTERFACES.md` 当前不存在，架构中的公共接口仍为草案。

## C1：直答 Agent（证据不足，尚未验证通过；未判定不可接入）

用户提供的 `docs/references/zhihuAgent.md` 写明 `POST https://developer.zhihu.com/v1/chat/completions`、Bearer Access Secret、秒级 `X-Request-Timestamp`、`model/messages/stream` 和非流式/流式错误示例。公开[开发平台](https://developer.zhihu.com/)与[额度文档](https://developer.zhihu.com/docs?key=quota)支持鉴权方向与 `zhida_openai` 额度项；用户报告当前账号已开通能力。未获取本项目 Access Secret，也未实际调用；租户模型权限、HTTP 状态、额度归属与比赛评价期额度仍未实测。用户已明确本项目不用知乎 CLI 或工作台 Token。**结论：证据不足，尚未验证通过；这不是“不可接入”的判定。**

## C2：单屏截图

在单屏逻辑 1536×960、DPR 1.25 下，自动裁剪合成目标矩形 240×120 逻辑像素，得到 300×150 设备像素，中心与边框色匹配。用户人工框选同一合成色块，实际选区 249×127 逻辑像素、输出 311×159 设备像素；中心为蓝色，左上为合成灰底，保存图像目视可见完整紫框与蓝色内块。这个差异来自实际鼠标框比目标大，不能视为坐标换算误差。用户报告物理框选通过。**目前仅有 125% 档位的人工证据；100%、150%、175%、200% 尚未实际运行。**

用户反馈按 Esc 无法退出，点击“取消并退出”可退出。原实验脚本只在框选层处理 Esc，画布拥有焦点时不会响应；现已加入应用范围 Esc 快捷键、框选层激活和重复完成保护。自动按键在画布与框选层两种焦点下均得到 `cancelled`、退出码 0；修复后的物理 Esc 尚待复核。取消 JSON 无图像路径，未触发 OCR。

## C3：常驻 RapidOCR Worker

只读评估的上游 `dsh-pet-indesktop` 为每图一次性进程，与本项目常驻 Worker 架构不同；分类 REFERENCE，没有复制源码。独立 PoC 使用真实 `QProcess` 和 RapidOCR，一次加载后连续三次识别，得到 `HELLO/123` 与 `WORLD/456` 的实际结果。默认 ONNX Runtime 配置下模型加载 823.48 ms，三次 RTT 为 1056.81/531.22/614.97 ms；三次后 Worker 私有内存 623,964,160 B，CPU 累计 17.000 s。限制为 2 线程的单轮比较中，三次 RTT 为 1156.78/661.51/641.22 ms，CPU 累计 5.578 s；这表明线程数需要按 CPU/延迟目标进一步选型，不能直接定为生产值。

坏 JSON、协议版本不匹配、坏图像、注入启动失败、强杀、超时和重启均有独立状态/错误输出；诊断走 stderr。正常、强杀、重启后和超时强杀的真实 Worker PID 均回收。Windows 下 `QProcess.processId()` 为 Python 启动器 PID，与实际 Worker PID 不同，正式关闭设计需考虑这一层。IPC 帧、自动重启预算、临时文件 ACL/清理失败、GUI 异步过期 ID 过滤和长期稳态仍待设计评审与验证。**结论：常驻进程路线具备 PoC 可行性，正式契约未冻结。**

补充的路径传输实验用 8813 B 合成 PNG 创建真正临时文件，文件路径请求消息 105 B，识别后删除耗时 0.53 ms 且路径不存在；模拟挂起请求被强杀后，实际 Worker PID 消失，取消临时文件也已删除。ACL、删除失败和多任务竞争仍未测。文件路径消息更小，但它的文件创建、权限与清理责任不能因消息大小被忽略。

## C4：Qt 与 httpx

在真实 Qt 事件循环内，以一个专用 asyncio 线程复用 `httpx.AsyncClient`，访问本机假服务。自动实验正确接受当前任务的成功/超时/503，忽略取消与窗口关闭后的旧结果；10 ms 心跳最大间隔 12.99 ms，关闭请求至网络线程关闭信号 4.74 ms，网络与服务线程均结束。取消只阻止本地旧结果更新，不能推断服务端没有收到请求或额度已退回。

用户按人工入口操作后的 JSON 显示：本机 10 秒延迟请求最终成功，桌宠位置变化，退出后窗口不可见，网络及假服务线程不存活；心跳最大间隔 18.64 ms，关闭信号 11.94 ms。记录没有保存拖拽相对请求开始/结束的时间戳，也没有 GIF 观感字段，不能仅凭 JSON 证明拖拽发生在网络等待期间或动画视觉质量。**结论：自动异步/取消/退出路径通过 PoC；物理等待期交互还缺可审计时序或明确人工观察记录。**

后续人工入口已增加移动发生在请求待完成期间的时间、完成回调时间、退出来源和退出时请求是否仍待完成。程序化冒烟证明这些字段可记录，但不代替物理操作。

## 后续实现边界

- 本报告仅把已经观察到的平台/依赖行为提供给后续开发者；不直接批准正式截图 UI、OCR IPC 字段、服务端路由、重试策略或线程数。
- Roadmap 已按用户决定勾选 C2（单屏范围）、C3 和 C4；C1 保持未勾选，状态为“证据不足，尚未验证通过”，不代表不可接入。后续 C1 需安全配置 Access Secret 并经批准进行一次合成调用；C3 的生产临时文件 ACL/清理责任仍待设计审查。多屏明确不在本阶段范围。
- `.scratch/check/` 是本阶段验证工作区，不是应用开发目录。正式功能开发仍遵守 `AGENTS.md` 的接口审批、Red → Green → Refactor → Verify、真实边界测试和隐私约束。

## 2026-11-20 Post-fix physical Escape retest

The user confirmed that pressing Escape during selection now exits successfully. Record `capture_samples/manual_selection_20261120_223708_855600.json` shows DISPLAY1, DPR 1.25, `status=cancelled`, and no output image. The user later explicitly accepted the single-screen Roadmap item as passed; untested scale levels remain a measurement limitation, and multi-screen behavior is excluded.


## 2026-11-20 Follow-up: accepted C2 scope and C3/C4 reruns

The user explicitly accepted the Roadmap C2 item as passed for single-screen use and excluded multi-screen testing. Evidence covers 125% physical selection and corrected Escape cancellation. Other scale levels were not individually tested; the user accepted the single-screen item without requiring a full scale matrix. This does not establish multi-screen compatibility.

C3 was rerun with `uv run --locked python -u .scratch/check/ocr_probe.py` (exit 0). The real QProcess/RapidOCR worker loaded in 986.97 ms; three sequential recognitions returned in 1,248.65/622.50/581.51 ms. Base64 request sizes were 7,553/11,765 bytes versus 105 bytes for a temporary path. Success cleanup took 0.45 ms; cancellation cleanup after a 500 ms no-response interval completed in 506.75 ms. Invalid JSON, version mismatch, and invalid image produced explicit errors. Normal shutdown and forced-kill PIDs were reaped; a new worker successfully recognized after the forced kill. Private bytes after requests were 623,927,296 in this run. This proves the standalone probe can relaunch a worker; it does not prove a production service's automatic restart budget. ACL hardening and delete-failure injection remain untested.

C4 was rerun with the real Qt event loop and local fake HTTP service. `network_probe.py` exited 0: current success/fresh results were accepted, stale/closing results ignored, timeout and 503 mapped to `ReadTimeout` and `HTTPStatusError`, callback-thread assertions passed, 37 Qt ticks had a maximum 12.62 ms interval, shutdown signal took 6.68 ms, and both network/server threads ended. The separate auto manual probe recorded movement 109.38 ms after request start and closure while the request was pending; shutdown took 16.35 ms, maximum tick interval was 24.27 ms, and no threads remained. User-provided physical evidence `network_manual_20261120_222705_858500.json` records successful response, position change, and clean exit; it does not encode drag timestamp or a subjective GIF assessment. The user had confirmed carrying out the requested physical steps.

The three checked Roadmap entries are C2 (single-screen scope accepted by user), C3, and C4. C1 remains unchecked pending later authorized real-account/credential verification. Phase 01 is therefore not complete. These are technology-verification findings only; no application source or interface contract was implemented or frozen.

C3 supplemental checks: `ocr_async_stale_probe.py` used the real QProcess worker and Qt event loop. While the worker was processing `old-task`, the probe changed the active task to `new-task` and queued a second request. The old result was discarded, only the new result accepted, callbacks ran on the Qt main thread, and the worker exited normally. This verifies the PoC filtering pattern, not a product service. On Windows, deleting an open temp file failed with PermissionError/WinError 32 and succeeded after closing the handle. This confirms a possible cleanup race; a retry/ownership policy and restrictive ACL expectations remain unresolved, so no production temp-file policy is approved.

Final repository checks on 2026-11-20: `.scratch/check` Ruff check passed; format check reported 8 files already formatted; full pytest passed 70 tests in 7.61s; `git diff --check` exited 0 with line-ending warnings only. No application source, dependency, or lockfile was changed.
