# 看山 GIF 动画接入与验证记录

> 2026-11-20；按用户审查通过的三 GIF 开发方案实施。测试和 Windows 观察为本次记录；用户人工观感验收仍待进行。未提交 Git。

## 范围、素材与复用

- 用户提供 `kanshan_pet/assets/characters/kanshan/animations/` 下 `idle.gif`（304,045 B）、`clicked.gif`（292,867 B）、`dragging.gif`（269,053 B），配置在同角色包 `manifest.json`。素材源于用户提供的看山原图并由用户生成；本次未核实正式使用授权，因此 `ROADMAP.md` Phase 03 的授权核查仍未勾选。未导入上游项目的素材。
- Qt `QImageReader` 能解码三个 GIF：`idle` 313×418、12 帧、200 ms/帧；`clicked` 313×627、8 帧、80 ms/帧；`dragging` 313×627、8 帧、120 ms/帧。三者编码循环次数均为 -1。播放器对 `clicked` 以完整一轮帧序列收尾，并设置有界超时；待机和拖拽持续循环。
- 按各素材帧的可见区域在配置中声明 `source_box`，保持纵横比、统一底部位置，显示到 128×128 Qt 逻辑像素画布；每帧由透明像素生成窗口命中区域。图片边缘透明，所有帧的可见区域均在各自配置范围内。
- 参考 `MerZlin/dsh-pet-indesktop` 的素材目录、状态切换与播放资源关闭思路；根据 `.scratch/pet/REUSE.md` 仍为 **REFERENCE**。直接复用源码：无；改编上游源码：无；本项目独立实现素材配置与播放器。使用现有 PySide6 `QMovie`、`QImageReader`，未增加或升级依赖。无需因上游源码产生新的第三方代码声明；素材权利另待核查。
- 不修改 OCR、截图、问答、数据库和服务端边界。GIF 无法加载时保留可互动的中性占位角色；配置变体可在现有状态间轮换，配置待机动作可定时播放一次性动画。

## 文件

新增：`kanshan_pet/assets/characters/kanshan/manifest.json`、上述三个 GIF、`kanshan_pet/ui/animation_catalog.py`、`kanshan_pet/ui/animation_player.py`、`tests/test_pet_animations.py`、本报告。修改：`kanshan_pet/ui/pet_window.py`、`tests/test_pet_window.py`、`tests/test_app_entrypoint.py`、`README.md`、`docs/INDEX.md`、`ROADMAP.md`。本次未改 `pyproject.toml`、`uv.lock` 或公共 OCR/服务端接口。

## Red → Green → Refactor → Verify

先写素材目录测试，因 `animation_catalog` 缺失而失败；实现配置校验后通过。先写播放器测试，因 `animation_player` 缺失而失败；实现一次性播放、逐帧透明区和切换清理后通过。先调整窗口交互测试，因窗口尚无播放器而失败；接入后通过。再以失败测试驱动变体轮换、待机小动作、占位回退，以及异常配置和素材在加载后消失时的安全回退。既有入口测试中两项旧的占位颜色/计时器断言不再符合 GIF 行为，已改为验证真实帧差异、播放状态和关闭资源；未跳过或弱化交互与退出断言。格式整理后复跑聚焦和全量测试。

## 自动验证与运行观察

| 检查 | 实际结果 |
|---|---|
| `uv lock --check` / `uv sync --locked` | 通过；47 个解析包，41 个已同步包 |
| `uv run --locked ruff check .` | 通过 |
| `uv run --locked ruff format --check .` | 通过；12 个 Python 文件已格式化 |
| `uv run --locked pytest -q` | 34 passed in 4.25s；失败 0、跳过 0；Qt 自动测试为 offscreen |
| Windows Qt 平台渲染 | 单屏 DPR 1.25，窗口 128×128，待机 GIF 帧 2 可见，中心不透明、左上角透明；程序触发点击为 `clicked`、越过阈值拖拽为 `dragging` 且窗口移动、松手回 `idle`，三个状态角落均透明；窗口关闭后播放器停止。截图保存在被 Git 忽略的 `.scratch/pet/gif_preview.png`、`gif_clicked_preview.png`、`gif_dragging_preview.png` |
| Windows 系统命中 | 以 `WindowFromPoint` 对实际窗口中心和左上角采样 20 次，中心 20/20 命中桌宠，透明角 0/20 命中桌宠。首次独立单次探测中心曾被其他窗口命中，随后独立复测和连续采样均符合预期；需用户用物理鼠标最终确认 |
| 真实入口启动与退出 | `uv run --locked python -m kanshan_pet` 启动后，Windows 枚举到实际 Python 进程 PID 35288 的可见窗口 1 个；中心命中、角落穿透；发送正常 `WM_CLOSE` 后入口退出码 0，启动器和实际 Python 进程均已退出。第一次外部入口探针误以 uv 的 Python 启动器 PID 是 GUI 进程 PID，因而未找到窗口；用子进程 PID 核实后排除应用故障 |

### 五分钟运行采样

使用真实 Windows Qt 平台的 `.scratch/pet/gif_runtime_probe.py`；单屏 DPR 1.25，源码工作区，运行 `uv run --locked python .scratch/pet/gif_runtime_probe.py`。启动后约 10 秒程序触发 50 次点击，随后连续待机至约 310 秒并正常关闭。探针记录 5 秒时 24 次帧回调、点击后 148 次、结束时 1606 次；结束状态为 `idle`，关闭后 `PLAYING=False`，退出码 0。下表通过 PowerShell `Get-Process -Id 29436` 在运行早期、中途和接近结束时取离散快照；CPU 为进程累计秒数，内存与句柄为单次快照。

| 采样点 | 累计 CPU 秒 | 私有内存 B | 工作集 B | 句柄 |
|---|---:|---:|---:|---:|
| 早期 | 1.0625 | 29,655,040 | 59,478,016 | 350 |
| 中途 | 2.140625 | 29,892,608 | 59,465,728 | 348 |
| 接近结束 | 5.5 | 29,515,776 | 59,457,536 | 342 |

早期至接近结束的累计 CPU 增加 4.4375 秒，私有内存减少 139,264 B；该单次运行未显示内存持续增长。离散快照不能证明长期稳定性或跨设备性能。关闭后探针进程正常结束。

## 待补验收与限制

- 用户需在 Windows 桌面人工查看三种动作的造型、大小、位置、是否闪烁/裁切，并确认右键退出、真实拖拽及透明区域能操作下层窗口；自动化输入和窗口截图不能代替主观观感。
- 当前实机只有单屏 125% DPR 1.25；100%/150% 和混合缩放多屏的本次 GIF 版本未实测，不能沿用占位角色版本的结论。
- 本次只在源码工作区用 `uv run` 启动。正式打包后的资源路径和刘看山 IP 使用授权仍需独立核查；未声称已完成 Phase 03。
