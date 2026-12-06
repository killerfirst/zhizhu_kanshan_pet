# 技术路线与模块设计

> 状态：技术选型方向已确认；具体版本、接口能力和打包方式仍需验证。详细职责与数据边界见 [ARCHITECTURE.md](ARCHITECTURE.md)。

| 模块 | 已选技术 | 职责与边界 |
|---|---|---|
| 桌面客户端与交互 | Python + PySide6 | Windows 桌面宠物、GUI 和用户交互 |
| 屏幕截图 | PySide6 + QScreen | 仅响应用户主动触发的区域截图 |
| 本地 OCR | RapidOCR + ONNX Runtime + QProcess | OCRService 独占管理本地 Worker；当前应用启动即常驻，已批准后续改为首次有效识别时启动、空闲超时退出（待实现和验证） |
| 问题整理与确认 | Python + Pydantic | 整理识别上下文、校验并呈现用户确认流程 |
| 知识服务客户端 | httpx | 桌面客户端请求本项目 FastAPI 后端并接收回答；不得直接调用知乎服务 |
| 知识服务后端 | FastAPI + httpx + Uvicorn | FastAPI 承载自有问答 API，httpx 调用知乎直答 Agent，Uvicorn 提供 ASGI HTTP 运行；知乎凭据只由服务端持有 |
| 识别历史与全文检索 | SQLite + FTS5 | 本地历史数据方向；字段、保存时机、删除和保留策略尚待确定 |

## 工作链路（目标方向）

用户主动选区 → 本机 OCR → 用户审阅/确认问题内容 → 客户端通过 httpx 请求本项目 FastAPI → 后端调用知乎直答 Agent → 客户端展示回答。截图原图默认不离开设备，未经确认的识别内容不得发送。

## 已确认的服务端运行配置

- Uvicorn 作为服务端专属 ASGI 运行器，已批准并加入 `server/pyproject.toml`；当前锁定版本见 `uv.lock`。未启用可选 `standard` extra；运行器不进入桌面客户端依赖。
- 桌面端知识服务地址可由 `KNOWLEDGE_API_BASE_URL` 覆盖；源码及便携版读取各自的 `knowledge_service.json`，缺少配置时回退 `http://127.0.0.1:8000`。远程部署应优先配置 HTTPS；比赛联调可在 JSON 显式开启 `allow_insecure_http`。知乎 Access Secret 仅在服务端配置。
- 服务端最多 5 个 Access Secret 放在 Git 忽略的 `server/.secrets/zhihu-agent-secrets.json`；按顺序加载，只有 401/403 时回退。超过 30 秒仍等待时桌宠提示用户继续或停止，总请求硬上限 305 秒。目录和设置说明见 `server/README.md`。

## 尚未确定

- 知乎直答 Agent 的当前账号授权、模型可用性、额度和真实上游调用结果仍须通过安全凭据及授权验证；本地 mock 不构成真实接口验证。
- 用户确认交互细节、OCR 低置信度处理、历史字段/生命周期、动画方案和打包方案仍待设计或验证。
- 本文不将个人知识库、收藏、系统托盘、快捷键、配置存储、安装包视为已批准的 V0 必需功能。
- Python 暂定 3.12；精确依赖版本以兼容性验证和 `uv.lock` 为准。

第三方代码和素材复用前，依照根目录 `AGENTS.md` 核查来源、提交、许可证、依赖及兼容性。
