# 看山截图桌宠：详细架构设计

> 状态：Phase 00 详细设计已通过审查；下列核心边界作为已批准架构约束。
> 范围：作为后续初始化与分阶段实现的架构依据；未决事项仍须验证或另行审查，不因本文获批而自动确定。
> 2026-11-26 更新：Phase 03 核心体验与 Phase 04 桌宠表现/装扮/菜单已选为当前功能路线；具体回答分流规则、视觉设计及新增接口仍须在任务规格中审查。各项增补按对应任务状态实施，不改变已批准的核心边界。
> 2026-11-29 更新：03.4 服务端 system 人格 + user 确认文本消息已实现并通过本地假上游契约测试；用户已确认人工验收通过。可归档的真实模型回答样本和独立盲评仍待补齐。
> 2026-11-30 更新：03.6 用户批准回答气泡单页最多十行，普通互动/反馈/状态仍最多四行；`fits_answer_on_one_page` 与 `show_message(kind="answer")` 共用同一度量。服务端 system 人格提示词加入简单问题优先单段纯文本、复杂回答按需 Markdown 的格式指导，不修改已确认 user 文本、V1 API、任务所有权或第三方调用次数。用户已确认 03.6 人工验收通过；分档与逐题证据未提供，见 `docs/reports/answer-display.md`。

## 1. 依据、决策状态与范围

### 已确认（来自项目指南/用户确认）

- Windows 桌面陪伴与用户主动截图问答是产品方向；截图本地 OCR，问题上下文经确认后才可对外传输，策略获批前不得自动发送。
- 用户确认知乎直答 Agent 仅接受文本输入；本设计不规划图片输入、视觉模型或把截图原图发送到任何模型。
- 客户端采用 Python、PySide6、QScreen、Pydantic、httpx；OCR 采用 RapidOCR、ONNX Runtime，由 QProcess 管理的独立 Worker 执行。已实现首次有效识别时启动、空闲超时后退出（待最终验收）；本地历史方向为 SQLite + FTS5。
- 知乎 Agent 凭据留在服务端；GUI 主线程不能执行阻塞推理或网络请求；应用退出须回收自建资源。
- `AppController` 拥有应用级 `OCRService` 生命周期；`QuestionController` 不直接管理 OCR 引擎或进程。

### 已批准的架构边界

- 将应用组织为桌面客户端 + FastAPI 知识服务两个职责边界。客户端通过 httpx 请求本项目服务，不直连知乎。服务端凭据和第三方协议由后端适配器持有。
- 知识服务只接收用户明确确认后的纯文本任务上下文（任务标签、结构化 OCR 材料、可选补充问题）；不传截图原图；材料受长度上限约束；服务端不持久化、不在日志记录正文。用户确认前不发生网络请求。
- 初版串行处理一个 OCR 请求及一个问答请求；新任务开始时旧任务取消/失效，结果必须携带任务 ID，过期结果不得更新当前 UI。
- 历史方向为 SQLite + FTS5；本地完整截图历史已实现并通过 Windows 人工验收，保留 90 天并自动清理。存储契约见 `.scratch/screenshot-history/SPEC.md`，交付证据见 `docs/reports/screenshot-history.md`。Phase 05 已完成关联问答字段及 FTS5 中文全文检索，具体契约见下文同截图追问、历史检索与投喂。
- 桌宠动画/装扮采用数据驱动契约：一套装扮 = 一个目录 + manifest + GIF；同一套装扮内解析全部逻辑状态；新增装扮不要求新代码；禁止跨装扮取动画。

### 未确认/不得当作既定事实

- 04.4 授权 Windows 全局截图快捷键及可发现的主窗口入口。独立主窗口和托盘属于客户端界面；其余功能按 Roadmap 的各项范围交付。
- 知乎直答 Agent 的正式 API、认证、授权、请求/响应格式、限额和可商用条件均未核实。当前 C1 状态为“证据不足、尚未验证通过”，并非判定不可接入；不得据模块表推断本项目账号已具备可用 API 权限。
- Python 3.12 是暂定版本；依赖版本、RapidOCR 调用签名、Qt 对话框在目标单屏缩放下的行为、具体打包方式均待 PoC。

## 2. 需求/技术路线冲突与处理建议

| 发现 | 冲突/风险 | 本设计处理 |
|---|---|---|
| TECH-STACK 描述桌面端接入知乎 Agent；项目指南定义 FastAPI + httpx 后端代理 | 两处部署边界和密钥责任不一致 | 采纳指南的 FastAPI 服务端代理方向作为提案；桌面端只调用自有 API。第三方能力核实前不定义供应商专属字段 |
| TECH-STACK 含“个人知识库、收藏、全文检索”，指南只确认识别历史方向且保存范围待定 | 扩大需求并预设保存/删除策略 | 本阶段只设计历史最小边界；知识库、收藏、自动保存均列为非目标/待产品决定 |
| TECH-STACK 说系统托盘、快捷键、JSON 配置及安装包 | 04.4 已授权全局截图快捷键和可发现的主窗口入口 | 客户端注册 Windows 快捷键；托盘可重开主窗口；安装包另行实施 |
| OCR 初始 UML 只有 AppController、QuestionController、OCRService、OCRWorker | 缺少截图、问题确认、网络服务、历史边界及错误契约 | 保留既有 OCR 所有权；补充最少的场景编排和端口，不增加通用事件总线/插件层 |
| `TECH-STACK.md` “Agent API/知乎官方 API”没有来源或协议证据 | 可能是未经验证的能力假设 | 先核对官方渠道及竞赛授权；如果不存在适用接口，提交替代方案供批准，不在客户端逆向或抓取 |

## 3. 目标与非目标

目标是把“主动截图 → 本地识别 → 用户审阅 → 获得回答 → 可选保存”的职责、数据边界、异步行为和关闭路径定义清楚。桌宠独立互动不依赖网络或 OCR 成功。

本阶段不设计登录/账号、个人知识库、收藏、自动截图、后台截图、远程存储、正式安装器、完整聊天工作台、图片输入或视觉模型。允许后续 Phase 05 设计**同一截图上下文**的连续追问（具体次数与交互以 Phase 05 约定为准）；动画状态库在 Phase 03.5 定义契约、Phase 04 做装扮扩展。未明确的 UI 表现由后续产品设计决定。

## 4. 模块边界与依赖方向

```mermaid
flowchart LR
  UI[PySide6 UI / PetWindow / CaptureOverlay]
  App[AppController / QuestionController]
  Domain[QuestionContext / TaskState / OCR DTO]
  Capture[CaptureService]
  OCR[OCRService]
  Worker[OCR Worker process]
  Knowledge[KnowledgeClient]
  API[FastAPI knowledge API]
  Provider[Zhihu Agent adapter]
  History[HistoryRepository]
  DB[(SQLite / FTS5)]
  UI --> App
  App --> Domain
  App --> Capture
  App --> OCR
  App --> Knowledge
  App --> History
  OCR --> Worker
  Knowledge --> API
  API --> Provider
  History --> DB
```

- `domain` 只含值对象、状态和校验规则，不依赖 Qt、SQLite、httpx 或 RapidOCR。
- `application` 编排用例，依赖面向本项目的端口；生产实现由 `infrastructure` 提供。UI 调用 application 并订阅有限的 Qt 信号，不访问基础设施私有状态。
- OCR 子进程仅由桌面端 `OCRService` 创建/停止；Worker 不反向调用 GUI。
- 后端为独立应用。桌面客户端只知道自有 HTTP 契约；知乎适配器与凭据留在服务端。
- `HistoryRepository` 是历史数据的唯一写入者。UI 不直接执行 SQL、修改数据库文件或保存图片文件。

## 5. 核心数据契约

以下 Python 类型表达各自状态；当前 Server 问答实现的契约值以 `.scratch/server/SPEC.md`、`PLAN.md` 和实现测试为准。知乎账号授权、额度和真实上游行为仍未验证。

| 类型 | 字段/含义 | 约束 |
|---|---|---|
| `TaskId` | UUID 字符串 | 每次截图问答流程唯一；所有异步结果回带 ID |
| `ImageFrame` | `QImage`（进程内） | 有效、非空、具有捕获时的屏幕坐标元数据；不序列化到知识服务 |
| `OCRItem` | `text: str`, `score: float`（RapidOCR 的逐行真实分数） | 分数范围按引擎契约校验；它是模型分数，不是识别正确率，不得伪造或单独作为自动确认依据 |
| `OCRResult` | `text: str`, `items: tuple[OCRItem,...]`, `structured_text: str = ""`, `task_id` | `text` 保持现有阅读顺序全文；有识别项时逐项保留真实分数；`structured_text` 是 Worker 基于 RapidOCR 框/行生成的版式增强文本，缺失/异常时回退 `text`；空结果返回空文本/空项 |
| `QuestionContext` | `text`, `source_task_id`, `material`, `intent`, `question`, `answer_mode` | material/intent/question 用于本地历史。`text` 是确认正文，HTTP 发送 `{request_id, question}` 及可选 `answer_mode`；模式不新增持久字段 |
| `AnimationState` | `idle / clicked / dragging / reading / thinking / answering / error` | 逻辑动画状态；`TaskState` 映射到它；缺可选状态时用**当前装扮 idle**，禁止跨装扮 |
| `OutfitManifest` | `display_size`, `animations`（核心必选 + 可选状态）, `variants`, `idle_actions`, `preview` | 一套装扮的动画清单；核心必选 `idle/clicked/dragging`；文件必须在当前装扮目录内；路径/尺寸校验 |
| `PetPreferences` | `active_outfit`, `idle_variant`, `idle_actions_enabled` | 本地 JSON 偏好；原子写；损坏可恢复；不含密钥/截图/识别内容 |
| `Answer` | `task_id: TaskId`, `text: str` | 文本去除首尾空白且非空；携带任务 ID 供客户端校验 |
| `ScreenshotHistoryItem` / `QuestionTurn` | 截图 ID、时间、相对路径和尺寸；按轮次关联已确认的识别文本、意图、问题和回答 | 保留 90 天，随截图删除或到期清理同步删除问答及 FTS5 索引 |
| `KnowledgeNote` | 独立 ID、保存时间、生成正文 | 库中另存查重摘要，按条手动删除，独立于历史截图保留 |
| `KnowledgeError` | `code`, `message`, `retryable` | 对 UI 隐去服务端密钥、堆栈和供应商内部响应 |

## 6. 核心类职责与公共接口（提案）

表中 `async` 操作必须异步完成；Qt 层用信号/槽将完成结果送回 GUI 线程。取消通过 `TaskId` 精确定位。类型名是设计契约，不代表文件或实现已存在。

| 类 | 职责 | 公开方法/契约 |
|---|---|---|
| `AppController` | 应用组合根；唯一持有应用级服务；启动和关闭协调 | `start() -> None` 幂等；`shutdown() -> None` 幂等且有界，停止接受新任务，取消用例并按序关闭资源 |
| `QuestionController` | 驱动一次截图问答状态流；持有当前任务 ID 和状态 | `begin_capture() -> TaskId`; `cancel(task_id: TaskId) -> bool`; `confirm_and_ask(task_id: TaskId, context: QuestionContext) -> bool`; `continue_wait(task_id: TaskId) -> bool`; 发出问答状态、回答/错误和长等待继续提示信号 |
| `CaptureService` | 管理区域选择 UI 生命周期并产出本地图像 | `capture() -> CaptureHandle`; `CaptureHandle.cancel() -> None`; 完成信号返回 `ImageFrame`，用户取消为 `CaptureCancelled`，捕获失败为 `CaptureFailure` |
| `OCRService` | QProcess 生命周期、单请求分发、IPC 编解码、超时和有界恢复；按需启动与空闲退出 | 当前公开入口 `start() -> None`; `recognize(task_id: TaskId, image: ImageFrame) -> bool`; `cancel(task_id: TaskId) -> bool`; `shutdown() -> None`; `state` 只读；响应信号带 task_id。`recognize` 为正常业务启动入口，空闲阈值暂为内部常量；调用不阻塞 GUI |
| `OCRWorker` | 从 stdin 接受协议帧、模型初始化一次、逐条识别、stdout 输出协议帧 | `run() -> int`; 单请求输入包含版本、request_id 和图像字节/路径载荷（具体编码待 PoC）；结果/错误输出严格一行 JSON；诊断日志写 stderr |
| `QuestionContextBuilder` | 从 OCR 结果生成可审阅草稿，不自行外发、不推断问题 | `build(result: OCRResult) -> QuestionContextDraft`; 优先使用 `structured_text`，缺失回退 `text`；输入无可用文本返回 `NoRecognizedText` |
| `KnowledgeClient` | 调用自有 FastAPI 知识服务，硬超时、取消和响应校验 | `ask(context: QuestionContext, task_id: TaskId) -> bool`; `cancel(task_id: TaskId) -> bool`; 请求只含确认后的问题文本、关联 ID 与可选回答模式；服务错误转为 `KnowledgeError`；默认为请求设 305 秒总上限 |
| `HistoryRepository` | 历史记录唯一读写边界 | `save(entry: HistoryEntry) -> None`; `get(entry_id: str) -> HistoryEntry | None`; `search(query: str, limit: int) -> Sequence[HistoryEntry]`; `delete(entry_id: str) -> bool`; SQL/迁移错误显式上抛 `HistoryError`。此接口待保存策略批准 |
| `OutfitCatalogLoader`（04.2 已验收） | 在现有角色根目录发现 `classic` 与 `outfits/*`，调用 04.1 单包加载器校验；失败不加载半套 | `discover() -> tuple[OutfitChoice, ...]`；`load(outfit_id) -> CharacterCatalog`，未知/非法包抛 `ValueError`；v2 使用根包尺寸校验 |
| 活动装扮解析（04.2 已验收） | `PetWindow` 唯一持有活动 `CharacterCatalog`；`domain/outfit.py` 的 `resolve_animation(catalog, state)` 只解析传入的包 | 缺可选状态返回活动包 `idle`，禁止跨装扮；未另建第二份可变 `ActiveOutfitResolver` |
| `AnimationPlayer`（04.2 已验收） | 播放当前装扮动画；切换时清理缓存 | 保留 `play/stop`；`clear()` 停止并释放 `QMovie`/帧缓存；切换/退出调用 |
| `PetWindow`（04.2 已验收） | 活动装扮、基础/临时状态、菜单入口 | `switch_outfit(outfit_id: str) -> bool`、`active_outfit_id: str`；切换不取消任务、不改变几何；点击/拖拽为临时动作 |
| `PetActionMenu`（04.4） | 桌宠右键的截图和主窗口入口 | 调用统一截图入口或打开主窗口 |
| `MainWindow`（04.4） | 独立主窗口，内嵌历史、装扮、待机设置 | 由 `PetWindow` 统一关闭，关闭主窗口可继续使用桌宠 |
| `WindowsCaptureHotkey`（04.4） | GUI 线程注册、过滤和释放 Win32 截图快捷键 | 与主窗口按钮和桌宠右键走同一截图入口；冲突时首页显示提示 |
| `ScreenshotHistoryWindow`（04.5） | 内嵌截图列表、缩略图、原图预览 | 历史线程逐张派生内存缩略图；删除和 90 天过期沿用原图规则 |
| `AnswerCard`（Phase 03.6，已实现且获用户人工验收确认） | 长回答阅读面 | `show_answer` / `reposition` / `copy_full_answer` / `hide_card`；Qt 只读 Markdown、滚动、选中/复制、关闭/重开；`PetWindow` 持有；显示不主动激活，点击正文后可聚焦。分流与视觉依据见 `docs/design/ANSWER-DISPLAY.md`、`.scratch/answer_show/SPEC.md` |
| `Knowledge API` | 校验客户端输入、调用服务器端适配器、返回标准响应 | `POST /v1/answers` 请求 `{request_id: UUID, question: str, answer_mode?: "fast" / "deep"}`，响应 `{request_id: UUID, answer: str}`；问题首尾去空白后限 1–4000 字符；2026-12-03 扩展可选模式，缺省沿用深度模型，非法值返回 422；响应形状不变；服务端把固定人格、任务及模式指导放在 system 消息，确认文本放在 user 消息；不接收图像；错误形状为 `{error: {code, message, retryable}}`。输入 422、缺少服务端密钥 503、上游限流 429、上游超时 504、认证 Secret 全部拒绝 `provider_secrets_exhausted` 502、其他上游错误 502 |
| `ZhihuAgentAdapter` | 服务端供应商协议转换及凭据注入 | `ask(question: str, request_id: UUID, *, answer_mode: AnswerMode \| None = None) -> ProviderAnswer`; 只由后端调用；最多 5 个密钥在应用启动时从 `server/.secrets/zhihu-agent-secrets.json` 加载；兼容独立部署包内 `.secrets/zhihu-agent-secrets.json`（两者均存在时包内优先）；仅 401/403 按配置顺序尝试下一个密钥；限流、服务错误、网络错误、超时和无效响应立即失败；每次请求从首项开始；按模式选择 `zhida-fast-1p5` / `zhida-thinking-1p5` 非流式请求，缺省仍为深度；不接受客户端直接指定模型，不自动降级；messages 为 system 人格 + user 任务/材料；无图像分支；连接阶段超时 5 秒、单次 Provider 尝试绝对时限 60 秒、响应上限 1 MiB |

Server 问答契约（2026-11-21，密钥配置扩展于 2026-11-22）：客户端只向自有服务发送确认后的问题、任务 UUID 与可选回答模式；服务端从被 Git 忽略的本地 JSON 文件读取最多 5 个 Access Secret。应用启动时校验配置，修改后重启生效；缺失/空配置时健康检查仍可用，问答返回配置错误。只有上游 401/403 会逐项回退，其他失败立即返回。客户端请求超过 30 秒时桌宠说明仍在等待并允许继续或停止；总请求最长 305 秒，Qt 界面不阻塞。上游成功时只提取 `choices[0].message.content`，不将 `reasoning_content` 展示为回答。以上自动化测试不证明知乎实际账号已获授权或真实接口调用成功。

### 本地截图历史与可扩展菜单（已实现并通过 Windows 人工验收）

- 范围为本地保存用户主动框选的完整原图、菜单打开历史列表、查看单张原图、删除单条及经确认删除全部历史；成功截图后立即保存，OCR 失败不取消归档；现有框选取消流程不变。
- 原图作为客户端本地 PNG 文件保存在 `QStandardPaths.AppLocalDataLocation/screenshots/`。SQLite 保存图片元数据及问答历史，90 天后自动清理。图片不上传网络。
- 数据访问由应用层协调，UI 不直接读写 SQLite 或图片文件。既有唯一写入边界 `HistoryRepository` 管理截图元数据和对应原图；删除操作保持两者一致，失败明确呈现，避免静默制造孤立历史记录。
- 图片/数据库 I/O 不阻塞 GUI。`AppController` 持有 `HistoryController`，后者管理单一历史工作线程及其 Repository；请求/结果经 Qt 信号返回 GUI 线程，并由应用退出流程有界关闭。
- 04.4 的统一入口接收主窗口、右键、首次引导和 Win32 快捷键的主动事件。打开选区时收起主窗口和旧任务提示，选区自身提供操作引导。工作线程、OCR IPC 和请求协议沿用既有契约。
  - 首次引导位于主窗口内部，由 `PetWindow` 接入现有 `FirstTimeStore`。`FirstTimeGuide` 独立维护会话内活动状态及步骤，提示卡在主窗口布局中占位，高光层透明于输入；`MainWindow.guide_targets()` 提供真实控件位置。只有截图选区暂时隐藏主窗口，退出选区时恢复同一教程步骤，不等待其他任务状态。完成、跳过才写入既有标记，手动回看不重置标记。不创建桌面蒙层或新增后台任务。
  - 普通主窗口与教程统一由 `PetWindow` 管理截图避让：在进入 `CAPTURING`、获取屏幕图像前临时隐藏原本可见且未最小化的主窗口；离开 `CAPTURING`（成功、取消、失败）时消费一次恢复标记，不等待 OCR 或服务响应。不因失焦误判可见性；框选期间主动打开主窗口的请求延后执行。后续业务状态不控制主窗口显隐，用户主动关闭的窗口不会因迟到回答重新弹出。
- 04.5 在历史线程通过现有 Repository 读取原图，逐张下采样为 `QImage`，GUI 收到信号后显示。离开历史页时释放列表中的内存缩略图，再次浏览时从有效原图生成。原图删除与 90 天过期由现有 Repository 执行。2026-12-03 新增全部删除：确认后在历史线程中停止待处理缩略图，校验所有记录的原图路径并将存在的原图暂存为 `.delete`，在单个 SQLite 事务中删除全部截图及级联问答/FTS5 索引，提交后清理暂存文件；事务或移动失败恢复已暂存原图，提交后清理失败沿用启动恢复机制。界面禁用重复提交，废弃旧查询/预览结果并重新加载。独立笔记不删除，存储格式不变。

### 同截图追问、历史检索与投喂（Phase 05，已实现并获用户人工验收确认）

- `QuestionController` 保留截图流程 ID 和首轮确认文本，完成的问答轮次不设应用上限。每次追问及失败后的重发分配独立请求 UUID。到达的回答先校验当前请求，再写入获得回答的轮次。气泡与回答卡片中的预设点击是用户主动发送动作；自定义追问窗口增量展示完整本地对话，提供实际外发文本预览，并保持单请求等待与取消。现有单次 4000 字符边界不变：长会话请求优先选择首轮确认文本和最近的完整问答轮次，必要时截断正文并标记未发送的较早轮次，知识笔记同样受长度边界约束。取消或失败恢复上一条回答，重新截图会结束旧会话。
- `FeedingThumbnail` 通过 120 ms 单次定时器与系统拖动距离判定手势；在同一原生 QDrag 中仅携带原有本地截图 ID，以像素饼干 pixmap 替代缩略图。独立的输入透明星星动画窗口仅在拖放期间运行，结束、取消或失败后释放；不能更新装饰动画时，平台原生饼干拖动图仍随鼠标显示。
- `SqliteHistoryRepository` 在现有历史线程中以事务迁移未编号的旧库到版本 1。新写入的问答和索引在同一事务中提交，删除截图时通过外键级联及删除触发器一起清理。检索先做 NFKC、大小写折叠，再对字母和数字按字符建立 FTS5 连续匹配，支持汉字短词与连续句子。迁移或完整性检查失败时保留现存原图。
- `FeedingController` 复用历史线程与现有 `KnowledgeClient`。有效松手即用户主动发送，投喂读取有效问答、计算既有摘要查重；无对应笔记时直接发起 `POST /v1/answers`，不打开重复确认窗。命中已存笔记时不发外部请求或重复保存，播放已学过反馈。历史查询在数据库所有者线程使用相同摘要判定当前对话版本是否已投喂，保存/删除笔记及新增问答后刷新列表，不改变数据库格式。控制器拥有一个不阻塞事件循环的精确定时器：成功结果在发送至少 2000 ms 后才进入保存，慢请求无需额外等待；取消、失败和退出停止定时器并作废结果。笔记只保存模型生成结果、ID、时间和查重摘要，自动保存成功后由桌宠播放约 1800 ms 庆祝反馈。已提交到历史线程的本地事务会完成后再关闭数据库。

### 知识成长闭环（06.2a，已实现并通过人工验收）

- `SqliteHistoryRepository.search_notes` 在原有历史线程内从 `notes` 创建连接级 TEMP FTS5 索引；与问答历史相同的 NFKC、大小写和逐字符分词，结合问题关键词、中文双字片段及少量固定关联词扩展，以 BM25 排序返回最多三条笔记及真实正文片段（每条最多 360 字符）。索引在新增/删除后标记为待重建，查询时重建；关闭连接自然释放，不修改原数据库 schema、保留规则或引入外部服务。该方法是词面相关性检索，无法保证所有语义关联。
- `QuestionPanel` 用 250 ms 防抖及独立请求 ID 向 `HistoryController` 发起本地查询，编辑/取消/切换草稿与笔记删除时清除旧选择，丢弃过期响应。勾选的标题及片段由 `domain.memory.with_memories` 追加到原确认文本，显示精确长度/外发预览，超 4000 字符不发送。`QuestionContext`、HTTP API、服务端模型及模式保持不变；检索失败不阻断确认流程。
- `AnswerCookie` 复用 `FeedingThumbnail` 的按住、像素饼干拖动与星光效果；拖动捕获当前截图 ID 与完整已完成轮次快照。`PetWindow` 验证来源、任务和当前轮次，`FeedingController` 通过已有历史线程读取已保存问答并比较快照后才进入原查重及生成路径，避免未保存或已过期问答被投喂。QDrag MIME 仍仅携带本地截图 ID。历史投喂保持原有行为。
- `KnowledgeGrowth` 由 `KnowledgeNotesPage` 读取真实笔记列表，同步刷新首页和知识页；本地时间计算今日新增，最新笔记标题为最近学习主题。保存成功、删除及打开知识页后更新，无派生持久字段、虚拟成长值或额外模型调用。首次引导期间首页成长卡隐藏，以保留高光教学空间。

### 像素知识书架（06.2b，已实现，待人工验收）

- 保留 `KnowledgeNotesPage`、主窗口页面索引及既有 `HistoryController` 异步操作和请求 ID 校验。页面内部使用 `QStackedWidget` 切换书架与只读正文；`KnowledgeBookshelf` 使用 `QListView`、`QAbstractListModel`、自绘 item delegate，实现每个真实笔记一行模型记录、按视口宽度换列及垂直滚动，而非每本书创建 QWidget。书板、封面、描边和装饰采用原生 Qt 像素几何绘制；BLAKE2b 从笔记 ID 派生稳定外观，不写入数据库。
- `FeedingController.note_saved`（仅实际保存成功）触发既有异步读取；对最近一次成功读取的 ID 集合取差得到新书，初始装载、重复投喂和失败不制造新书。页面拥有 1.8 秒 `QVariantAnimation`，仅在书架可见时运行，隐藏时停止、再显示时播放待展示高亮；阅读中刷新不跳出正文。
- 删除仍须用户确认且仅允许一个删除任务进行，成功后移除相应缓存再重新查询；查询失败保留上次成功内容、统计显示未知并允许重试，删除失败保留内容及重试入口。书架、首页 `KnowledgeGrowth` 和学习记录仍共享同一笔记来源。保持 GUI 线程绘制、现有数据/IPC/API/检索/隐私边界，无新资源所有权或生产依赖。

### 桌宠边缘吸附与对话展示增补（设计已批准，当前参数与验收状态见交付报告）

- `PetWindow` 仍是单个角色窗口，负责鼠标输入与本地角色状态。真实拖拽释放时可调用纯位置计算，根据当前屏幕可用区域和已批准阈值决定贴边；点击、拖拽中断和程序关闭不得触发吸附。吸附仅改变 UI 位置，不改变 GIF 素材、OCR 或后端接口。
- 由 `PetWindow` 持有并关闭一个独立 `DialogueBubble` 顶层 Qt 窗口，避免把文字塞进固定 128×128 的角色窗口。它负责漫画风格绘制、文本度量/分页、逐字显示、跟随定位、隐藏和定时器释放；所有 QWidget 操作限定 GUI 线程。用户已确认本轮 Windows 人工验收通过；本次收尾未重复执行。
- UI 展示入口 `PetWindow.show_message(text: str, *, kind: Literal["interaction", "answer", "feedback", "status"] = "interaction", task_id: str | None = None) -> None` 用于本地台词、任务反馈及短纯文字回答。`QuestionController` 校验为当前任务的 `answer_ready(task_id, answer)` 经 `AppController` 到 `PetWindow._show_answer`，后者按结构与 `DialogueBubble.fits_answer_on_one_page` 的实际分页能力分流。短答进入气泡，长答进入按需创建的 `AnswerCard`。当前回答作为 `Answer | None` 保存在 `PetWindow` 内。主窗口「查看当前回答」可重开气泡或结果卡。新任务、失败、取消及应用退出清理当前回答与入口。结果卡只负责展示，日常台词不抢占回答气泡。当前问答接线见 `.scratch/server/SPEC.md` 和 `docs/reports/server-answer-integration.md`，03.6 实施证据见 `docs/reports/answer-display.md`。
- 本地日常台词选择是 UI 内的有限、可测试互动策略；按 click/drag_release 选择各自台词池并以既有 30% 概率触发；`PetWindow` 持有会话级 `DialogueLineSelector`，复用 `ShuffleBag` 为两类互动独立维护剩余索引，初始化过滤空白和重复台词。未触发及任务反馈阻止展示时不抽取，切换装扮沿用台词池，重启重新洗牌；不扩展 `QuestionController` 的业务状态，不创建通用事件总线。对话框尺寸以全文和屏幕可用区预先计算，逐字更新只改变可见文字，不让外框每字抖动；长文本完整分页，不静默丢失内容。

### OCR 质量反馈增补（产品需求及默认提示阈值已批准）

- Worker 结果通过现有 `OCRResult.items` 提供每行真实 `text` 与 RapidOCR `score`；不传截图或识别文本到外部服务。Worker 当前使用 `Global.text_score=0.0` 保留待审核候选，产品提示阈值 `T_review=0.98` 在应用层独立判断；两者是不同概念。
- 无任何可用文本时，QuestionController 保持现有空草稿/可恢复审核路径，并触发独立 `ocr_no_text` 桌宠固定反馈；不把空文本当成 IPC/引擎故障，也不进入知识提交。
- 有文字时，识别结果始终保留在可编辑草稿中。若任一行分数低于已批准默认值 `T_review=0.98`，则向审核面板给出检查/重拍提示；分数不得清除内容或触发自动确认。该分数是模型信号，不代表准确率，不能保证发现所有错误识别。Worker 使用 `Global.text_score=0.0` 保留候选，和应用提示阈值分离。
- 非空旧式 OCR 结果若没有 `items`/分数，按“分数不可用”提醒人工检查；不得伪装为高分，也不得误归类成“无可用文字”。
- OCR 反馈台词与 click/drag_release 日常台词池分开；由当前 OCR 结果事件直接选择，不通过日常互动的随机触发概率。当前任务反馈可替换旧气泡并阻止日常台词覆盖；旧 task ID 不产生反馈。
- 本增补复用既定 `AppController`、`OCRService`、`QuestionController` 和 `PetWindow` 所有权，不改变进程边界、线程模型、隐私边界或新增依赖；IPC 结果字段及 DTO 的实现细节需测试并记录在新任务交付材料中。无需新增架构 ADR。

详细产品验收、阈值证据和测试计划见 `.scratch/ocr-confidence-feedback/SPEC.md`、`PLAN.md` 与 `SCORE-CALIBRATION.md`。自动化实现、验证及 Windows 实机人工验收已完成（2026-11-21）；Phase 02 更大的问答状态反馈条目仍待其余流程实现。用户可通过本地配置调整阈值是后续独立扩展，不改变本次固定默认值的实现范围。

该增补的窗口所有权和替代方案见 [ADR 0001](adr/0001-pet-dialogue-window.md)。本段不改变前文已批准的 OCR、隐私、客户端/服务端边界；自动化与实机验证范围见 [交付报告](reports/pet-edge-dialogue.md)。

当前代码的吸附默认阈值为 48 Qt 逻辑像素；用户确认当前功能全部人工验收通过后，本任务规格及 48/49 像素边界测试已同步，全量回归 70 passed。几何函数与窗口所有权架构未变；人工验收的显示器配置和逐项原始记录未另行提供，证据边界见交付报告。

### OCR IPC 最小协议提案

Worker 启动后先输出 `{"v":1,"type":"ready"}` 或 `{"v":1,"type":"startup_error","code":"..."}`。请求：`{"v":1,"type":"recognize","id":"...","image":"..."}`；响应：`{"v":1,"type":"result","id":"...","text":"...","items":[]}` 或 `{"v":1,"type":"error","id":"...","code":"...","message":"..."}`。每条消息一行 UTF-8 JSON，stdout 不得有非协议输出，消息大小上限和图像载荷格式按已验证实现执行。OCR 质量反馈按该既有提案在 result 中使用可选 `items` 字段；每个 item 的 text/score 配对契约见 OCR-FEEDBACK SPEC。该字段为向后兼容的增补，不改变 v1 的既有字段含义；协议测试须覆盖缺少 items 的旧式结果和含 items 的结果。

2026-11-21：用户批准 `image` 使用内存 PNG 字节的 Base64 编码；不创建临时图片文件。实现限制单张 PNG 解码前的字节大小为 32 MiB，协议行大小按 Base64 膨胀比例及 JSON 固定字段开销计算并限制。该选择用于本项目客户端与独立 Worker 的本地 IPC，不改变外部服务隐私边界。

## 7. 状态所有权、流程和时序

`QuestionController` 是问答用例状态唯一所有者；`OCRService` 只拥有 OCR 子进程健康状态；`AppController` 拥有服务生命周期。UI 展示状态但不维护第二份可变业务状态。推荐状态：`IDLE → CAPTURING → OCR_PENDING → REVIEW_REQUIRED → ASK_PENDING → ANSWER_READY`；终止状态 `CANCELLED`、`FAILED`。新任务开始时令前一任务失效并取消可取消操作；每次回调先比对 task_id 和终止态。

```mermaid
sequenceDiagram
  actor User
  participant UI as PetWindow / CaptureOverlay
  participant Q as QuestionController
  participant C as CaptureService
  participant O as OCRService
  participant W as OCR Worker
  participant K as KnowledgeClient
  participant API as FastAPI
  participant Z as Agent adapter
  User->>UI: 主动触发截图
  UI->>Q: begin_capture()
  Q->>C: capture()
  User->>C: 框选或取消
  C-->>Q: ImageFrame / CaptureCancelled
  Q->>O: recognize(task_id, frame)
  Note over O,W: 按需启动：Worker 未运行时先启动并等待 ready
  O->>W: recognize IPC
  W-->>O: result / error
  O-->>Q: OCRResult(task_id)
  Q-->>UI: 展示可编辑草稿，要求确认
  User->>UI: 编辑并确认发送
  UI->>Q: confirm_and_ask(task_id, context)
  Q->>K: ask(confirmed context)
  K->>API: POST /v1/answers
  API->>Z: ask(question)
  Z-->>API: ProviderAnswer
  API-->>K: Answer / KnowledgeError
  K-->>Q: 完成结果(task_id)
  Q-->>UI: 展示回答并提供可选保存入口
```

流程规则：取消框选不启动 OCR；空 OCR 结果进入可重试/手工输入状态，不提交空问题；提交外部请求只发生于明确确认动作；回答失败不破坏桌宠基础互动；用户点击保存才进入历史存储（如该策略获批）。

### 7.1 意图确认（Phase 03，03.3 已完成人工验收）

- `QuestionController` 在 `REVIEW_REQUIRED` 之前只做 OCR；UI 用结构化文本和本地规则生成内容类型/意图建议，不发网络。
- 用户选择意图或输入补充问题后，UI 组装 `QuestionContext.text`（任务 + 材料 + 补充问题），再调用现有 `confirm_and_ask`。
- 确认前零请求；不新增 `TaskState`；不新增第二次模型调用。

### 7.2 装扮切换（Phase 04.2，已获用户人工验收）

- `PetWindow` 持有当前 `CharacterCatalog`；通过 `resolve_animation(catalog, state)` 只在当前装扮内解析，缺可选状态用当前装扮 `idle`。
- 切换时序：完整加载/校验 → 失败保留当前 → 停止播放器、清理缓存、重置索引/计时器 → 换 catalog → 按当前基础状态重播 → 保持窗口位置/尺寸/命中区域。04.3 在成功切换后保存活动装扮并将待机序号重置为基础项；失败保留原偏好。
- 切换不取消当前截图/问答任务；旧任务 ID/取消/超时机制不变。

### 7.3 待机与本地偏好（Phase 04.3，用户已确认人工验收通过）

- `PreferenceStore` 在 Qt `AppLocalDataLocation/preferences.json` 读写版本化 JSON：`schema_version=1`、`active_outfit`、`idle_variant`、`idle_actions_enabled`。写入使用同目录唯一临时文件和 `os.replace`；损坏文件在用户主动保存前备份，不可读或较新版本拒绝覆盖。无密钥、截图或识别文本。
- `PetWindow` 启动时加载偏好，活动装扮由 `OutfitCatalogLoader` 校验；不存在或失效时回退 `classic`，基础包也失效时沿现有占位角色路径。`idle_variant` 是当前包基础待机加 `variants["idle"]` 的零基序号；超范围回退 0。启动回退不改写原偏好。
- 固定序号只用于待机；点击和随机待机小动作分别由 `ShuffleBag` 洗牌随机抽取，同轮不重复、跨轮避免连续重复。`idle_actions_enabled` 只控制当前包的自动小动作计时，间隔在清单所设最短时长至其两倍之间随机抽取。优先级为功能状态 > 用户拖拽/点击 > 随机待机 > 基础待机；点击可替换当前点击动画而不排队，功能状态期间可移动宠物但不覆盖功能动画。切换装扮重置动作池与计时器，退出停止计时并清理播放器。详见 [动画状态](design/ANIMATION-STATES.md)。菜单中的最小 `IdlePreferencePicker` 负责发出选择信号，`PetWindow` 应用并保存；完整 `PetSettingsDialog` 与菜单分组仍属于 04.4 提案。

## 8. 并发、取消、异常与资源生命周期

- Qt GUI 对象及所有 Widget 仅在 GUI 线程操作。区域选择结束后立刻复制捕获图像，避免依赖失效的屏幕缓冲区。QProcess 信号在 GUI 线程异步处理；解析和协调须限制单次工作量，重解析/重型转换不得堵塞事件循环。
- 第一阶段 OCR 设为单飞：Worker 忙时不并发写入 stdin；最多允许一个待处理识别。新任务取消旧请求，若底层推理不可中断，丢弃旧结果，完成后再处理当前请求。是否需要请求队列由测量决定。
- 网络调用使用异步 Qt 网络或 `asyncio` 与 Qt 的经验证集成方案；不得在 GUI 回调中调用阻塞 `httpx.Client`。若集成复杂，采用单个专用网络线程/事件循环作为应用级资源，仍通过信号回传；由最小 PoC 决定，禁止每个请求新建线程。
- OCR 启动/识别设有限时；进程异常退出时只进行有界次数重启（拟议：一次自动恢复，仍失败则进入 `FAILED` 并等待用户重试），不得无限重启。超时后的请求标记失败；重启后只重放明确仍有效且未完成的请求一次，具体策略需实测。
- Worker stderr 单独读取并按大小截断；stdout 仅协议。输出缓冲设上限，错误不得包含截图内容或全文识别结果。
- 服务端连接超时、响应超时及响应体上限均需配置；默认不自动重试非幂等问答调用。若服务契约保证 request_id 幂等，再评估单次重试。
- 历史 SQLite 写入串行化（同一连接归属单一 repository/线程），事务失败回滚并保留原数据；损坏/迁移失败明确报错，不静默重建数据库。保存和删除规则批准前不实现清理任务。
- 关闭顺序：拒绝新任务 → 取消当前捕获/问答 → 使 task_id 失效并停止回调更新 → 请求 OCR Worker 正常退出 → 有界等待后终止本应用启动的进程 → 关闭网络客户端 → 关闭数据库连接 → 销毁窗口和 Qt 应用。不得使用 GUI 线程的无期限 `waitForFinished`。
- Phase 03/04 增补：结构化文本在 Worker 内生成，`to_markdown()` 失败回退，不使 OCR 失败；本地意图建议纯 CPU、无网络；装扮校验/切换在 GUI 线程做轻量工作，单次校验过久时移后台并显示加载状态，禁止并发切换；`AnimationPlayer.clear()` 在切换/退出调用，释放旧 `QMovie`/帧缓存；缩略图在历史工作线程生成；结果卡/设置窗遵守关闭顺序，不阻塞基础互动。

Phase 02 落地约束：`OCRService` 在 GUI 线程异步管理单个 `QProcess`，最多保留一个活动请求和一个待处理请求；超时或进程故障使相关请求失败，自动恢复最多一次，不重放已失败请求。活动请求取消后仍让 Worker 排空该响应，但按 task ID 丢弃结果。Worker stderr 由服务读取并保留不超过 16 KiB 的诊断尾部；协议 stdout 单帧及未完成缓冲均受 IPC 大小上限约束。`AppController` 在最后窗口关闭后等待 Worker 的有界正常退出/终止信号，再结束 Qt 事件循环。

### OCR 资源生命周期变更（已实现，待最终验收）

- `AppController` 仍唯一持有 `OCRService`，但应用启动不应加载 OCR 模型或创建运行中的 Worker。首次成功框选形成的有效 `recognize(task_id, frame)` 请求启动 Worker；取消/失败框选不触发启动。`QuestionController` 保持任务 ID 和业务状态所有权，Worker 的创建、空闲计时与退出仅由 `OCRService` 管理。
- Worker 启动后仍一次加载模型，按现有 IPC v1 串行处理请求。最后一个活动请求完成、取消请求的响应排空且待处理队列为空时，才开始空闲计时；新请求取消计时并复用运行中的 Worker。到期仅在无活动/待处理请求时发送正常 `shutdown`，有界等待后回收进程。Worker 停止期间的新请求须待其完全退出后再启动，保持同一时刻至多一个 Worker。
- 空闲退出是预期状态转移，不是故障；不得消耗故障恢复预算或使任务失败。故障、启动失败与请求超时仍沿用有界恢复语义。空闲退出完成与应用最终 `shutdown()` 完成必须可区分，避免 `AppController` 提前结束 Qt 事件循环。新一轮 Worker 启动时须清理上轮 IPC 缓冲与计时状态，过期结果仍按 task ID 丢弃。
- 本轮内部空闲阈值 `_IDLE_TIMEOUT_MS` 默认为 5 分钟，使用缩短阈值验证；公开配置、设置界面和持久化须另行确认。与 OCR 行分数提示阈值 `T_review` 独立。Windows 开发环境直接管理实际 Python 解释器进程，避免仅终止虚拟环境启动器而留下模型进程；保持项目虚拟环境。
- 这项变更不改 OCR IPC 消息格式、`OCRResult`、截图本地处理、外发确认、后端 API 或截图历史存储。详见 [ADR 0003](adr/0003-ocr-idle-lifecycle.md)；现有 Phase 01/02 常驻 Worker 报告记录的是旧实现证据。

## 9. 仓库目录映射

以下第一段是后续业务模块的建议布局，尚未创建；之后列出当前仓库的实际结构。

```text
kanshan_pet/ (后续业务模块按需增加)
  app.py                    # QApplication 创建与组合根
  application/
    app_controller.py
    question_controller.py
    ports.py                # 仅必要的应用端口
  domain/
    question.py             # QuestionContext / OCR DTO / Answer
    task.py                 # TaskId / TaskState / 错误类型
  ui/
    pet_window.py
    capture_overlay.py
    question_panel.py
  capture/
    capture_service.py
  ocr/
    service.py
    protocol.py
    worker_main.py
  infrastructure/
    knowledge_client.py
    history_sqlite.py
  resources/                # 授权核查后的素材；实际打包方式待定
server/kanshan_api/
  app.py                    # FastAPI 路由/启动
  contracts.py
  provider/zhihu_agent.py   # 仅核实接口与许可后实现
tests/
  unit/
  integration/
  desktop/                  # 真实 Qt/进程边界测试按阶段建立
docs/
  ARCHITECTURE.md
  INDEX.md
  adr/                      # 决策获批时记录
```

当前目录映射已更新在下方：

```text
.
  kanshan_pet/               # 客户端；__main__.py 启动入口，app.py 最小 PySide6 应用
  server/kanshan_api/        # FastAPI 问答 API、契约和知乎 Agent 适配器
  server/pyproject.toml      # 服务端依赖声明
  tests/                     # pytest 测试
  docs/                      # 架构、技术路线和文档索引
  pyproject.toml             # 客户端依赖、uv workspace、Ruff/pytest 配置
  uv.lock                    # 两个 workspace 包共用的依赖锁
  .python-version            # uv 使用的 Python 版本
```

客户端/服务端目录已按当前实现建立；Uvicorn 是服务端专属 ASGI 运行器，启动方式见 `server/README.md`。不要为预留而提前创建空业务模块。客户端发布配置不得把仅服务端需要的依赖打入桌面应用。

### 9.1 Phase 03/04 新增目录（拟建，不预建空模块）

```text
kanshan_pet/
  domain/animation_state.py        # AnimationState + TaskState 映射
  domain/outfit.py                 # OutfitManifest/Catalog/校验（纯逻辑）
  infrastructure/preferences.py    # PetPreferences（本地 JSON）
  ui/pet_settings_dialog.py        # 最小设置
  ui/answer_card.py                # 长回答结果卡
  assets/characters/kanshan/
    character.json                 # 可选：default_outfit / outfits
    manifest.json                  # classic（兼容现有）
    animations/
    outfits/<outfit_id>/           # outfit.json + manifest.json + animations/
docs/design/
  PERSONA.md
  UX-FLOW.md
  ANSWER-CONTRACT.md
  OUTFIT-PACK.md
  ANIMATION-STATES.md
```

以上仅在对应任务实施时创建；当前不创建空目录/空模块。装扮目录契约见 `docs/design/OUTFIT-PACK.md`（Phase 04.1 产出）。

## 10. 未决事项与最小验证实验

| 优先级 | 问题 | 最小实验/证据 | 决策门槛 |
|---|---|---|---|
| P0 | 知乎直答 Agent 是否有获准且可用的服务端接口及授权 | 查验官方文档/竞赛资料；若获准，发一条合成问题请求，记录字段、认证、限额、错误和条款，不用真实用户内容 | 无正式接口/授权则暂停服务接入并提交替代选择 |
| P0 | 区域截图在目标 Windows 单屏缩放和 DPI 下坐标是否一致 | 在用户设备可配置的 100%/125%/150%/175%/200% 缩放下物理框选已知色块，核对裁剪区域及设备像素尺寸；取消与屏幕边界单独检查 | 各实际测试比例的选区与结果像素一致，无越界崩溃；未执行比例不能声称通过 |

| P0 | RapidOCR 当前兼容版本和运行时能否在长期 QProcess Worker 稳定启动、请求和退出 | 锁定候选版本；真实子进程启动一次模型，执行连续两张合成图、坏输入、超时/强退和关闭；记录加载/重复耗时及内存 | 多轮消息可解析，退出无遗留进程，错误不污染 stdout；性能目标由产品给出 |
| P1 | IPC 图像传输格式 | 对比 stdin 内嵌 base64 与临时文件路径两种单图方案，测序列化开销、清理、权限和并发取消 | 选择复杂度最低且能满足图像大小与隐私要求的方案 |
| P1 | UI 主线程与异步 httpx 的整合 | 在 Qt 事件循环 PoC 中发送延迟可控的假服务请求，同时拖动/动画窗口并取消；测量 UI 响应和退出 | 网络等待期间 GUI 可交互，关闭有界，无销毁对象回调 |
| P1 | 结构化 OCR + 本地意图建议 | 用 5 类合成/脱敏样本（代码/报错/文章/表格/公式）比较“原始 OCR 文本”与“RapidOCR `to_markdown` 结构化文本 + 本地意图建议”；记录 Top-1 意图命中、确认耗时、超长比例 | 确认前零请求；材料明显更可读；不依据未验证置信度自动外发；`to_markdown` 失败回退原文 |
| P1 | 短回答气泡与长回答结果卡 | 用不同信息量、结构和阅读场景的样本确定分流条件，并在 100%/125%/150% 单屏缩放下评审两种界面的视觉、可读性、裁剪和操作成本 | 两种展示均能在合适样本中触发，不因固定分流规则被长期闲置；长回答可读完/复制/重开；正文无裁剪 |
| P1 | 看山人格 prompt | 用假 Provider 做 10 条样本盲评（像看山/有用/不编造）；真实知乎样本待 C1 | 人格 golden test；不编造；信息不足先问；长度默认 3–6 句 |
| P1 | 装扮包 drop-in 与状态映射 | 两套合成装扮（不同颜色/不同 idle）按 manifest 放入；不改代码发现/切换；覆盖 reading/thinking/answering/error；缺状态用当前装扮 idle；切换中任务不丢 | 所有状态只在当前装扮解析；不跨装扮；旧缓存释放；切换不取消任务 |
| P1 | 菜单/偏好/缩略图 | 菜单切换装扮/待机/设置；偏好重启恢复；缩略图生成/列表/删除/90 天一致 | 非法装扮保留当前；设置只存本地偏好；缩略图不孤立 |
| P1 | 历史保存字段、删除和保留期限 | 产品审查数据字段与生命周期；小型 SQLite/FTS5 schema PoC 验证 Unicode 搜索、事务、删除缩略图一致性 | 未明确期限、用户可删除性和迁移策略前不启用持久保存 |
| P2 | Windows 打包路线和子进程 Python 入口 | 在依赖与资源清单确定后，对候选打包方式做最小启动、OCR 子进程、模型和素材加载试包 | 有可复现的安装/卸载、模型加载和进程回收证据后再选型 |

图片输入：不适用；知乎模型仅文本，不作为验证项。UIA/第二次模型调用不排期。

2026-11-20 用户决定截图验证聚焦单屏；当前产品路线的 Windows 实机验收也按单屏范围执行。

Phase 01 已执行的单屏 125% 截图、常驻 RapidOCR Worker、Qt/httpx 本机假服务实验和未验证边界见 `docs/reports/phase01-risk-validation.md`。这些结果是实现输入，不自动冻结本节以外的 IPC 字段、线程数、网络策略或供应商契约。

## 11. 项目专属工程不变量（拟议，待采纳）

1. 只有 `AppController` 创建并关闭应用级 `OCRService`；只有 `OCRService` 创建、重启和终止 OCR Worker。
2. 每条 OCR IPC 消息有协议版本和请求 ID；Worker stdout 只含协议帧，日志走 stderr；请求大小、等待时间和重启次数有界。
3. 任何 OCR、网络或数据库异步完成事件携带 task/request ID；非当前或已取消任务不能更新 UI 或写历史。
4. 截图只能由明确用户动作发起；确认提交之前，OCR 内容不得流向知识服务；服务请求不包含截图原图。
5. Qt Widget 仅由 GUI 线程操作；耗时推理、I/O、网络等待不在 GUI 线程同步执行。
6. 知乎凭据只存在后端运行环境，不进入客户端配置、日志、测试夹具或打包产物。
7. 历史唯一写入入口是 `HistoryRepository`；没有已批准的保存/删除/保留策略时不得启用持久化。
8. 进程退出路径关闭本应用创建的子进程；启动、取消、超时、崩溃和正常退出均有明确终态且不无限等待。
9. 所有第三方实现或素材在导入前记录来源、提交/版本、许可证、依赖和适配范围；参考仓库按只读资料处理。
10. 截图原图不离开本机；只发送用户确认后的纯文本任务上下文；意图建议默认本地；不新增视觉模型输入。
11. 结构化 OCR 是本地文本增强，不改变 OCR 进程边界；`items` 的 text/score 语义不变。
12. 桌宠动画/装扮必须数据驱动：一套装扮 = 目录 + manifest + GIF；新增装扮不要求新代码。
13. 所有逻辑状态动画只在当前装扮内解析；缺可选状态用当前装扮 idle；禁止跨装扮 fallback。
14. 核心状态 `idle/clicked/dragging` 必选；可选 `reading/thinking/answering/error`；同一角色所有装扮 `display_size` 一致。
15. 切换装扮必须清理旧播放器缓存、保持窗口几何、不取消当前任务、不留下旧计时器。
16. 短回答气泡与长回答结果卡所有权明确；分流条件和视觉方案须经样本评审，两种展示均可实际触发；结果卡不阻塞基础互动。
17. 服务端不持久化/不日志正文；长度上限显式校验，不静默截断。
18. `PetPreferences` 只存本地偏好，不存密钥/截图/识别内容；原子写；损坏可恢复。

## 12. ADR 与 AGENTS.md 建议

核心架构方向已获审查通过。本次不创建 Accepted 状态 ADR：当前没有经过实验后需要冻结的新技术选择；知乎 API、网络执行细节、历史保存策略与打包方案仍未决。若后续对已批准边界作重大变更，或实验形成需长期追踪的决定，再新增 ADR。

本次将已批准且跨任务适用的约束合并到根目录 `AGENTS.md`。仍未验证的细节不写入为强制规则：

- UI 只能通过 `QuestionController` 发起截图问答；`OCRService` 是 Worker 进程唯一所有者。
- OCR/网络结果必须关联任务 ID，过期结果不得落 UI/库。
- 客户端只调用自有知识服务，且仅发送用户确认的最小文本；在外部接口核实前禁止真实接口调用。
- IPC 诊断日志走 stderr，stdout 保留协议用途。

详细规则以 `AGENTS.md` 为准。Server 问答协议和本地假服务验证状态见本章及 `docs/reports/server-answer-integration.md`；这些证据不代表知乎真实授权或真实上游调用已经验证。

2026-11-26 说明：Phase 03/04 的新增约束（文本-only、意图确认、回答卡、动画/装扮契约、PetPreferences）目前记录于本文 §1/§5/§6/§7/§8/§11；`AGENTS.md` 尚未同步这些新增约束，待团队审查后再合并。以下 ADR 建议在对应任务实施时创建：

- **ADR：文本-only 截图理解、意图建议与确认边界**（不猜意图、建议 + 确认、不发原图、V1 不改契约）。
- **ADR：回答卡与气泡分层**（长/短回答、所有权、关闭顺序、不抢焦点）。
- **ADR：动画状态与装扮包契约**（目录/manifest/核心状态/同装扮兜底/禁止跨装扮）。
- **ADR：PetPreferences 本地偏好**（最小字段、原子写、损坏恢复）。
