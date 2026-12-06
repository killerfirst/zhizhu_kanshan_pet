# 06.4-A Windows 便携版试包（进行中）

2026-12-06，按用户已确认的 Nuitka Standalone 方案准备试包。此处为阶段交接记录，不代表已经产生可分发的 EXE；06.2、06.3、06.4 的人工与完整回归门槛仍保留。

## 已实现的试包准备

- 主程序与 OCR Worker 使用两个编译入口（`packaging/desktop_entry.py`、`packaging/ocr_entry.py`）。发布时 `OCRService` 由 QProcess 直接启动绝对路径 `worker/KanshanOCR.exe`，源码开发仍通过 Python 模块启动；IPC v1、按需启动、五分钟空闲回收与退出契约不变。
- Worker 的三个 ONNX 模型随包分发，在编译模式明确传入本地模型路径；构建脚本检查 RapidOCR 3.10.0 对应的三份模型 SHA256，不从用户数据目录复制任何文件。
- 发布目录与可执行文件同级的 `knowledge_service.json` 包含 `base_url` 和可选布尔值 `allow_insecure_http`；源码模式读取 `packaging/knowledge_service.json`。启动时优先构造参数、`KNOWLEDGE_API_BASE_URL`，再读对应 JSON；缺失时回退本地开发服务，损坏时问答给出配置失败且不发送请求。JSON 默认仅允许 HTTPS 或本地回环 HTTP，远程 HTTP 须显式开启 `allow_insecure_http`。该文件无密钥；重启后生效，不需要重新编译。比赛联调已配置队友提供的 HTTP 服务；HTTP 明文传输，不适合发送敏感文本，正式部署建议启用 HTTPS。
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

## 2026-12-06 15:11 正式便携版构建重试

用户确认剩余功能已完成后，选用最新 `274c04a` 知识书架提交作为基线；保留用户的未跟踪源码导出目录及 ZIP，不将其带入客户端。使用已锁定的 Nuitka 4.4.1、Windows x64 Python 3.12.13 和 MinGW64 方案执行 `packaging/build_windows.ps1 -Compiler mingw64`。

- 客户端独立环境和模型校验通过，OCR Worker 已进入 Nuitka 模块/本地 DLL 扫描。报告生成于 `build/windows-20261206-151129-278/ocr-report.xml`（不完整的编译报告，不能当作发行验收）。扫描报告含 977 个 module 节点，RapidOCR 83、ONNX Runtime 12、OpenCV 28；未发现 FastAPI、Uvicorn、kanshan_api 模块。
- 实际构建仍在获取 Dependency Walker 时因 DNS 11001 停止，未生成可执行程序。已请求用户在普通 PowerShell 中完成最小编译探针以预缓存辅助工具及 MinGW64；之后从当前基线重跑打包。
- 本轮重新执行 Ruff check 与 format check（142 个文件），以及打包路径、IPC 校验、真实 OCR/截图与 Worker 相关 41 项测试和原生 Windows 知识书架、成长、投喂 20 项测试，均通过。未重复此前已定位的沙箱环回 HTTP 阻塞测试，未消耗真实知乎 API 额度；不宣称全量回归或发行验收通过。

## 2026-12-06 比赛后端地址配置

- 按用户指示将 `packaging/knowledge_service.json` 配置为队友提供的 HTTP 服务，显式启用 `allow_insecure_http`；源码也读取该配置，环境变量仍可覆盖，便携版在 EXE 同级配置文件修改后重启生效。未修改后端实现、接口、代理策略或密钥。
- 新增地址校验与源码配置回归，先确认两个新增行为测试在修改前失败，修改后路径及打包冒烟测试合计 20 项通过；三个改动 Python 文件 Ruff check 与 format check 通过。源码及模拟发行目录实际解析到相同的远程地址。
- HTTP 客户端测试受当前环境限制，25 秒有界等待后终止；对远程 `/health` 的直连及默认代理环境访问均未能建立连接，尚不能确认服务器可达。没有发送真实问答或消耗知乎额度。正常网络下完成联网验收后再恢复正式打包。

## 2026-12-06 队友服务端合并与公开仓库准备

- 保持 `server/` 为唯一源码后端，将队友修改的 Secret 路径兼容逻辑合并；接口、提示词、依赖声明和客户端配置不变。原始交付目录移入已忽略的本地备份，未覆盖既有密钥；重复依赖清单不进入源码。
- `.gitignore` 覆盖任意层级 `.secrets/`、真实 Secret 文件及曾用的项目导出副本和 ZIP。核对当前可纳入 Git 的 200 个文本文件、历史 556 个文本 blob，未发现两份本地配置中长度至少 12 的凭据原文；当前与可达 Git 历史未发现敏感文件名。此检查不代表完整安全审计，不覆盖未知历史凭据、非文本文件及编码变体。
- 新增 4 项 Secret 路径兼容测试，修改前 2 项失败；修改后 Secret、契约、提示词聚焦测试共 40 项通过，Ruff check 与 format check（142 个文件）通过。全服务端回归在当前环境 25 秒有界等待后终止，未调用真实知乎服务。未提交或推送；公网 API 无客户端认证的上线限制仍有效。

## 2026-12-06 第一阶段构建恢复

- 按用户新指示重新执行 `packaging/build_windows.ps1 -Compiler mingw64`（uv 离线使用现有锁定缓存）。环境仍为 Windows x64 Python 3.12.13、Nuitka 4.4.1；锁检查、客户端独立环境检查、三个 OCR 模型 SHA256 校验均通过。客户端配置保留比赛后端地址及 HTTP 显式开关。
- 新构建位于 `build/windows-20261206-175910-703/`。OCR 编译报告扫描到 977 个模块节点（RapidOCR 83、ONNX Runtime 12、OpenCV 28），未发现 FastAPI/Uvicorn/kanshan_api。尚未进入成功的本地 C 编译：Dependency Walker 下载再次因 DNS 11001 失败，MinGW64 下载缓存为空，检查常见 MSVC 安装位置未找到 cl.exe。未生成 EXE 或 `dist/portable` 发行目录。旧构建未删除。
- 路径和打包冒烟相关测试 20 项通过，Ruff check、format check（142 个文件）通过；未调用真实知乎 API。下一步需在可联网的普通 PowerShell 执行同一构建脚本，取得所需编译工具后完成实际 Worker/主程序构建与验收；分发时压缩完整便携版目录，不单独复制主程序 EXE。

- 用户在普通 PowerShell 重试（`build/windows-20261206-180243-381/`），Dependency Walker 已下载和解压，OCR Worker 已完成 Python 阶段和 C 源码生成。MinGW64 ZIP 解压异常后被 Nuitka 自动删除；实际检查编译器缓存为空，未生成 EXE。当前 Codex 环境仍无法解析 github.com。下一步从 Nuitka 指定的 WinLibs 官方发行地址重新获取对应 ZIP，校验 ZIP 完整性并解压至 `build/nuitka-cache/downloads/gcc/x86_64/15.2.0posix-13.0.0-msvcrt-r6/`（应存在 `mingw64/bin/gcc.exe`），随后重跑原构建脚本。保留已有构建缓存。

## 2026-12-06 v1.0.0 便携版与安装版发行候选

- 用户在普通 PowerShell 成功完成 Nuitka 构建（`build/windows-20261206-181957-803/`），候选为 `dist/portable/KanshanPet-20261206-181957-803/`，259 个文件、474.1 MiB。编译 Worker 真实 IPC 冒烟测试通过：ready、两次识别、stopped、退出码 0。编译报告未包含服务端模块；离线 OCR 模型哈希通过检查。发行配置仅包含比赛服务地址及显式 HTTP 开关，不含服务端凭据。
- 便携 ZIP：`dist/portable/KanShanPet-v1.0.0-windows-x64-Portable.zip`（207,982,188 字节）。逐个读取 ZIP 内文件并计算 SHA256，259 个文件均与候选目录完全一致，无多余或缺失文件。解压整个 ZIP 后进入其唯一顶层目录启动 `KanshanPet.exe`。
- 安装版：`dist/installer/KanshanPet-v1.0.0-Windows-x64-Setup.exe`（183,182,803 字节），相邻 `.exe.sha256` 文件记录校验值 `28ec663a4b6bbb6c19cd6a77fe0bcc0be13e62de51f3c2869b4d4c18c0c71a01`。Inno Setup 6 编译成功，PE 文件头与文件哈希复核通过；未进行代码签名，可能触发 Windows SmartScreen 提示。安装器复用同一便携候选，不重复编译 Python，不含后端。安装向导在当前编译环境使用英文（未安装简体中文语言文件），桌宠应用本身仍为中文。
- 构建命令（已具备完整便携候选及 Inno Setup 6 编译器）：

  ```powershell
  .\packaging\build_installer.ps1 -Candidate 'dist/portable/KanshanPet-20261206-181957-803' -Version 1.0.0 -CompilerPath 'D:\ISCC编译器\Inno Setup 6\ISCC.exe'
  ```

  可追加 `-ValidateOnly` 预检候选。脚本拒绝覆盖现有安装器、检查模型校验值、编译报告与私密文件边界。其他机器请填写本机 ISCC.exe 路径；如其 `Languages/ChineseSimplified.isl` 已存在，构建时同时提供中文安装向导。
- 安装器默认使用当前用户的 `%LOCALAPPDATA%\Programs\KanshanPet`，可在安装向导中自选 D 盘等目录，不要求管理员权限，提供开始菜单、可选桌面快捷方式及系统卸载入口。升级保留已有 `knowledge_service.json`，未添加删除用户数据的规则。以上是安装器配置约定，实际安装/升级/卸载仍需验证。
- 最短人工验收：在干净 Windows x64 上分别解压便携版、安装 EXE 至自选目录并启动；检查三步教程、截图 OCR、在线提问和追问、历史投喂、书架、装扮、退出；确认独立 Worker 按契约退出。随后修改安装目录中的服务配置、以同版本重装检查配置保留，再从系统应用列表卸载、检查安装目录与捷径清理并确认本地用户数据未被删除。当前执行环境无法安全读取安装注册表，未执行真实安装、升级或卸载；未调用真实知乎 API，也未完成干净机器验收。因此 06.3/06.4 不勾选通过，两个本地发行候选待验收且未上传发布。
