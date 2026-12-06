<div align="center">

# 看山桌宠 · 知芽

**Kanshan Desktop Pet · Zhiya**

让每一次好奇，都成为成长的种子。

![Windows](https://img.shields.io/badge/Platform-Windows-0078D4?style=flat-square&logo=windows&logoColor=white)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white)
![PySide6](https://img.shields.io/badge/GUI-PySide6-41CD52?style=flat-square&logo=qt&logoColor=white)
![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![RapidOCR](https://img.shields.io/badge/OCR-RapidOCR-6750A4?style=flat-square)
![Development](https://img.shields.io/badge/Status-Development-E0A040?style=flat-square)

<img src="docs/reports/assets/readme/overview.webp" alt="看山桌宠主菜单、像素看山与知识成长展示" width="900" />

[核心特性](#核心特性) · [快速开始](#快速开始) · [发行下载](https://github.com/killerfirst/zhizhu_kanshan_pet/releases) · [系统架构](#系统架构) · [开发文档](#开发文档)

</div>

**看山桌宠 · 知芽** 是一个面向 Windows 的 AI 桌面陪伴与知识成长工具。遇到不懂的内容，截图问看山；学到新知识，就投喂给它，让每一份理解变成书架上的一本书，并在下一次探索中重新唤醒已有知识。知芽寓意知识从好奇中萌芽，在陪伴中不断成长。

## 核心特性

- **桌面陪伴**：常驻桌面、点击互动、自由拖拽、边缘吸附，以及丰富的待机和功能动画。
- **截图即问**：通过全局快捷键主动截图，本地 OCR 识别文字，审阅和编辑后再向看山提问。
- **智能问答**：提供简单解释、深入解释和不设应用次数上限的连续追问，按回答内容展示短气泡或长回答卡片。
- **知识投喂**：从短回答气泡、长回答卡片或截图历史拖动像素饼干，投喂看山并自动整理知识笔记；相同内容重复投喂复用已有笔记。
- **知识书架**：每条实际保存的笔记化为一本像素书，封面随笔记变化；投喂成功时新书入架并短暂闪亮。书架随知识积累扩展，点击书籍即可阅读完整笔记、查看学习时间或删除。
- **知识成长**：首页和知识书架展示真实已学知识总数、今日新增和最近主题，并支持回忆一条；新截图审阅时，本地推荐相关笔记，用户可主动选择引用并预览外发文本。
- **个性装扮**：内置经典看山、像素看山、圣诞围巾看山和打工看山四套装扮，支持待机偏好与扩展装扮。
- **本地历史与隐私**：截图及 OCR 在本机处理，支持中文问答历史搜索、原图查看和删除；截图原图不上传。

## 使用流程

1. 从主窗口点击「开始截图」，或按 **Alt + Shift + G** 框选屏幕文字（Esc 取消）；主窗口仅在框选期间临时避让，选区结束后恢复原状态。
2. 在审阅界面检查 OCR 内容，选择简单解释、深入解释或补充问题，确认后发送。
3. 阅读看山的回答，选择预设追问或打开「继续追问」进行多轮对话。
4. 按住回答中的像素饼干，拖给看山；也可从「截图历史」长按有问答的缩略图投喂。
5. 从首页「查看书架」或左侧「知识书架」查看成长记录，悬停书籍查看标题、点击阅读，或选择「回忆一条」。下次学习相关内容时，可在审阅页选择引用此前学过的笔记片段，确认后再发送。
6. 从「桌宠装扮」「待机设置」自定义看山。

首次启动提供三步像素风高光教程，支持在真实界面实操、前后翻页和跳过，不需要等待 OCR、问答或投喂完成；可在主窗口随时重看。关闭主窗口后，可通过桌宠右键菜单或系统托盘重新打开。

## 快速开始

Windows x64 的 ZIP 便携版与 EXE 安装版（v1.0.0）均已在本地构建完成，包含 Nuitka Standalone 客户端、独立 OCR Worker 与离线模型，不含服务端。两个发行候选仍待人工端到端、安装及卸载验收，尚未正式发布。便携版须完整解压后运行 `KanshanPet.exe`；安装版可自选安装目录（包括 D 盘），安装后从开始菜单启动。构建步骤、服务器地址配置和验证状态见 [Windows 打包记录](docs/reports/phase06-windows-packaging.md)。

源码开发需要 Windows、Git（获取源码）和 [uv](https://docs.astral.sh/uv/)；Python 版本固定为 3.12。

比赛产品官网已完成本地开发与发布配置，待视觉验收和发布授权。可在浏览器打开 `website/index.html` 预览；[官网与 Pages/Releases 发布指南](website/README.md)。当前不提供正式客户端下载。

### 启动客户端

获取本仓库源码后，在仓库根目录打开 PowerShell：

```powershell
uv sync --locked
uv run --locked python -m kanshan_pet
```

桌宠互动、截图、本地 OCR 和历史功能可独立体验，无需启动知识服务。

### 启动知识服务

源码客户端及便携版默认使用 `packaging/knowledge_service.json` 中的比赛后端地址；已部署服务可用时，无需在本地启动后端。若要本地开发、自行测试真实知乎问答或生成知识笔记，须配置有权限的知乎 Access Secret，并在另一个 PowerShell 中启动本项目服务端。

```powershell
uv sync --locked --package kanshan-pet-server
uv run --locked --package kanshan-pet-server uvicorn kanshan_api.app:app --app-dir server --host 127.0.0.1 --port 8000
```

本地开发时，在启动客户端的 PowerShell 中执行 `$env:KNOWLEDGE_API_BASE_URL = 'http://127.0.0.1:8000'` 再启动客户端。便携版可修改 EXE 同级 `knowledge_service.json` 后重启。远程地址应优先使用 HTTPS；当前比赛联调配置显式开启 `allow_insecure_http`，HTTP 不加密，请勿传输敏感文本。凭据仅在后端配置，禁止放入客户端或 Git。完整配置、远程部署安全边界和故障排查见 [服务端说明](server/README.md)。

没有知乎凭据时，可使用 [本地合成回答演示](docs/DEVELOPMENT.md#无密钥演示) 体验问答与投喂。

## 技术栈

| 模块 | 技术 |
| --- | --- |
| Windows 桌面与截图 | Python 3.12 · PySide6 · QScreen |
| 本地 OCR | RapidOCR · ONNX Runtime · QProcess |
| 本地数据与检索 | SQLite · FTS5 |
| 知识服务 | FastAPI · Uvicorn · httpx · 知乎直答 Agent |
| 依赖管理与测试 | uv · Pydantic · pytest · Ruff |
| 客户端打包 | Nuitka（计划中） |

## 系统架构

```mermaid
flowchart TD
    U[用户] --> A[看山桌宠 · PySide6]
    subgraph Local[Windows 本地客户端]
        A --> B[区域截图 · QScreen]
        B --> C[本地 OCR Worker]
        C --> D[审阅与确认问题]
        A <-->|历史与笔记| E[SQLite · FTS5]
        E -->|本地相关笔记推荐| D
        F[回答与知识笔记] --> A
    end
    D -->|确认后的必要文本| G[FastAPI 知识服务]
    A -->|主动追问或投喂文本| G
    G <-->|文本请求与响应| H[知乎直答 Agent]
    G --> F
```

OCR Worker 按需启动、连续识别时复用，空闲到期后退出以释放资源；相关实现与验证边界见 [OCR 生命周期 ADR](docs/adr/0003-ocr-idle-lifecycle.md)。知识服务独立运行，客户端依赖与服务端专属依赖分离。

### 数据与隐私

- 截图原图、已确认的识别文本及问答历史保存在本机；截图及关联问答保留 90 天，支持单条或全部删除。
- 仅在用户确认提问、主动追问或有效投喂时发送必要文本，不发送原图。
- 知识笔记独立保留，删除原截图不会删除已保存笔记；用户可手动删除笔记。
- 知识推荐在本机完成，不调用额外模型。默认不引用任何笔记，只有用户勾选并确认的必要片段才加入本轮请求（总长不超过 4000 字符）；这是上下文增强，不是模型训练。

## 项目结构

```text
kanshan_pet/          # 客户端：桌宠、UI、截图、OCR、历史与素材
server/               # FastAPI 服务端与知识服务适配器
tests/                # 客户端与服务端测试
docs/                 # 架构、设计、开发指南与验收记录
website/              # 独立静态产品官网、Pages 发布准备
pyproject.toml        # 客户端依赖与 workspace 配置
uv.lock               # 共享依赖锁文件
```

## 开发进度

| 阶段 | 状态 |
| --- | --- |
| 核心桌宠与截图识别 | 已实现 |
| AI 问答与交互体验 | 已实现 |
| 多装扮与个性设置 | 已实现 |
| 连续问答与知识历史（Phase 05） | 已完成人工验收 |
| 稳定性与交付（Phase 06） | 进行中；OCR 生命周期已实现，最终回归待完成 |
| 知识成长闭环（06.2a） | 已通过人工验收：知识记忆回流、即时投喂、知识成长展示 |
| 像素知识书架（06.2b） | 已实现，Windows 原生 Qt 验证完成，待用户人工验收：[界面截图与验收步骤](docs/reports/phase06-knowledge-bookshelf.md) |
| Windows 端到端验收与 Nuitka 打包 | 待完成 |

后续功能、最新验收状态和证据范围以 [Roadmap](ROADMAP.md) 为准。

## 开发文档

- [开发与维护指南](docs/DEVELOPMENT.md)：本地演示、配置、测试与维护操作。
- [装扮包格式](docs/design/OUTFIT-PACK.md) · [动画状态与调度](docs/design/ANIMATION-STATES.md)：素材更新与扩展。
- [架构设计](docs/ARCHITECTURE.md) · [产品需求](docs/PRD.md) · [文档索引](docs/INDEX.md)。
- [工程协作约束](AGENTS.md) · [开发路线图](ROADMAP.md) · [服务端说明](server/README.md)。

常用检查（包含客户端及服务端测试）：

```powershell
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked --all-packages pytest -q
```

## 致谢与许可

- [dsh-pet-indesktop](https://github.com/MerZlin/dsh-pet-indesktop)：桌宠交互的参考项目，局部气泡定位代码遵循其 MIT 许可。
- 感谢知乎看山角色及比赛素材的提供方。

**版权声明：**本项目为知乎黑客松 S3 · 湾区共创季参赛作品。刘看山角色、官方素材及相关衍生美术资源的权利归相应权利人所有，不纳入本项目的代码开源许可范围。
