# 06.4-A Windows 便携版试包（进行中）

2026-12-06，按用户已确认的 Nuitka Standalone 方案准备试包。此处为阶段交接记录，不代表已经产生可分发的 EXE；06.2、06.3、06.4 的人工与完整回归门槛仍保留。

## 已实现的试包准备

- 主程序与 OCR Worker 使用两个编译入口（`packaging/desktop_entry.py`、`packaging/ocr_entry.py`）。发布时 `OCRService` 由 QProcess 直接启动绝对路径 `worker/KanshanOCR.exe`，源码开发仍通过 Python 模块启动；IPC v1、按需启动、五分钟空闲回收与退出契约不变。
- Worker 的三个 ONNX 模型随包分发，在编译模式明确传入本地模型路径；构建脚本检查 RapidOCR 3.10.0 对应的三份模型 SHA256，不从用户数据目录复制任何文件。
- 发布目录与可执行文件同级的 `knowledge_service.json` 只含 `base_url`，默认连接本地开发服务。启动时优先构造参数、`KNOWLEDGE_API_BASE_URL`，再读发布目录 JSON；缺失时采用原默认值，损坏时问答给出配置失败且不发送请求。JSON 中远程地址仅允许 HTTPS，本地回环允许 HTTP。该文件无密钥；重启后生效，不需要重新编译。源码模式保持原环境变量配置。
- `packaging/build_windows.ps1` 在独立 `build/venv-nuitka` 环境同步客户端锁定依赖，编译 Worker 后验证合成 OCR 消息，再编译 UI，组装时间戳隔离的 `dist/portable/KanshanPet-*` 而不覆盖旧版本。构建前后检查服务端依赖与私密文件排除。暂不制作安装器。
- `packaging/smoke_worker.py` 检查真实编译 Worker 的 `ready`、两次识别、`stopped` 及进程退出；打包运行产物暂未生成，待实际执行。

## 构建和试用

在普通 Windows PowerShell 中开启网络并准备 MSVC Build Tools（或由 Nuitka 下载其支持的 MinGW64 工具链）。只需首次把 Nuitka 加入开发依赖，锁必须通过 uv 更新：

```powershell
cd E:\projects\zhihu_kanshan_pet
$env:UV_CACHE_DIR = "$PWD\.uv-cache"
$env:UV_PROJECT_ENVIRONMENT = "build/venv-nuitka"
uv add --dev nuitka
```

然后执行：

```powershell
.\packaging\build_windows.ps1
# 无 MSVC 时，在已确认可获取 Nuitka 支持的编译器后使用：
# .\packaging\build_windows.ps1 -Compiler mingw64
```

脚本完成时输出实际的 `Candidate` 和 `Launch` 路径；双击同级 `KanshanPet.exe`，保留整个目录。外部服务器上线后修改该目录 `knowledge_service.json` 的 `base_url`，保存并重启。普通用户不应自行启动 Worker EXE。源码启动仍为 `uv run --locked python -m kanshan_pet`。不应把尚未通过构建验证的目录称为发行包。

## 当前实测与阻塞

- 36 项路径、Worker、OCRService 与截图识别聚焦回归通过；其中包含真实本地 OCR 子进程。随后补充编译路径检测案例，路径测试单独 9 项通过。测试使用项目内短临时路径以规避 Windows 沙箱路径超长。
- 改动 Python 文件 Ruff check 和 format check 通过；构建 PowerShell 脚本静态解析通过；`uv lock --check --offline` 通过。
- `uv sync --locked --offline --package kanshan-pet-client` 在短临时目录与独立构建环境完成；实测 FastAPI、Uvicorn 未安装，三份本地 ONNX 模型散列与构建脚本一致。
- 在源码环境模拟发行目录，使用显式本地模型路径启动真实 RapidOCR 并识别 `synthetic_world.png` 成功（不是已编译 Worker 的证据）。
- HTTP 聚焦回归在当前环境卡于 Windows `asyncio.new_event_loop()` 的环回 socket 初始化，已通过 5 秒有界诊断定位到 `socket.accept()`，停止测试；不宣称通过。需正常网络环境补测。
- 初次 `uv add --dev nuitka` 因 DNS 11001 失败；用户随后在正常 PowerShell 完成安装和锁定（Nuitka 4.4.1），`uv lock --check --offline` 与独立环境同步通过，未手工修改锁文件。13 项路径及冒烟输出校验测试通过。Nuitka 缓存已移入 `build/nuitka-cache`，关闭自动版本检查，避免沙箱缓存写入失败。
- MSVC 未发现完整工具链。最小 Standalone 编译探针已进入 Nuitka 编译，但在 Dependency Walker 首次下载阶段遇到 DNS 11001；需先由正常网络环境跑通探针、缓存编译辅助工具和 MinGW64。编译产物、窗口实测、干净电脑验证、完整回归和正式安装卸载仍待完成。

下一步：在正常网络环境完成编译探针，执行构建脚本并修复真实编译与模型加载问题；清点实际动态依赖及对应许可证，完成编译产物的 IPC、原生 Qt/快捷键/知识书架/历史兼容、故障恢复、5 分钟回收、无 Python 环境验收，再进入安装器及正式分发。未获许可前不对外发布角色素材或模型。
