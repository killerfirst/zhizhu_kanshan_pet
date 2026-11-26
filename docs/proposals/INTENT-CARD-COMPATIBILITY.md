# 意图建议卡与结构化 OCR：兼容性检查

> 日期：2026-11-25
> 范围：检查“意图建议卡 + 结构化 OCR + 两段式文本模型”方案与当前 RapidOCR/ONNX 设计、架构、模块、已实现功能、测试的兼容性。
> 状态：**只读分析，未修改任何代码、测试、依赖或 `ROADMAP.md`**。
> 2026-11-25 v2 更新：装扮/菜单/最小设置/截图历史缩略图已保留并排入更新方案的 Phase 04；本文件只讨论 OCR/意图/回答面，不重复装扮设计。UIA/二次模型调用仍不排期。
> 结论先行：**没有发现需要推翻现有 OCR/进程/服务端边界的硬冲突；绝大多数能力可以在现有架构内以“可选字段 + 新增 UI 组件”的方式增量实现。真正需要批准的是隐私口径、回答面契约、服务端提示词行为，以及 UIA/二次模型调用这两项扩展。**

---

## 1. 结论：三类影响

### 🟢 不冲突，可直接增量实现

| 能力 | 原因 |
|---|---|
| OCR 保留 bbox/版式 | RapidOCR 3.10.0 已返回 `boxes`，并自带 `to_markdown()` 版式重建；不需要换模型、换 OCR、加依赖 |
| Worker 增加结构化文本 | 只是 `result` 消息新增可选字段；现有 `items` 保持不变，旧客户端可忽略 |
| 本地内容分类与意图建议 | 纯 domain/UI 逻辑，不发网络、不改变任务状态机 |
| 在现有 `QuestionPanel` 上加意图 chip + 补充问题 | 保留 `review_ready`/`ask_requested`/`confirm_question` 接线；`QuestionContext.text` 可由 UI 组装成“任务 + 材料 + 问题” |
| 短回答继续用现有气泡 | 现有 `DialogueBubble` 与测试不动 |
| 截图历史 | 不新增字段，不改变现有保存/清理 |
| 客户端/服务端边界、密钥、任务 ID、OCR 生命周期 | 不变；本地建议不触网；OCR 进程模型不变 |

### 🟡 需要少量契约/测试调整，但不是架构冲突

| 能力 | 需要的调整 |
|---|---|
| `OCRResult` 增加 `structured_text` | 可选字段、默认空串；`items_match_text` 不变；旧结果照常工作 |
| `QuestionContextBuilder` 优先使用结构化文本 | 新增测试；原始 `text` 语义不变；无结构化时回退 |
| `QuestionPanel` 增加“补充问题”字段 | 现有测试保留；新增“选了 chip 时 text 带任务头”的测试 |
| 长回答改走结果卡 | 新增 `AnswerCard` 控件；`test_pet_window` 长回答用例需更新；短回答测试不动 |
| 服务端人格提示词 | 服务端行为变更；`test_provider_zhihu_agent` / `test_contracts` 的精确提示词断言需更新 |

### 🔴 需要明确批准/改文档，不能默认做

| 能力 | 冲突点 |
|---|---|
| 把 OCR 材料全文发给自有服务端 | `ARCHITECTURE.md:18` 写的是“知识服务只接收用户确认的最小问题文本；不传截图原图，**不默认传 OCR 全文**”。当前实现实际上已把 OCR 全文当 `question` 发送；方案只是把它正式化。需要明确修订隐私/最小化口径（见 §5.1） |
| 服务端人格 prompt 替换“固定提示词” | `ARCHITECTURE.md:107` 记录“固定提示词”；人格化是行为变更，需更新架构/测试与真实样本评审 |
| 长回答结果卡 | 新顶层窗口的所有权/生命周期需 ADR 或 ADR 0001 扩展；现有测试锁定“长回答进纯文本气泡” |
| 二次模型调用（“让看山猜猜”） | 新增一次 Provider 请求、额度、延迟、状态/超时；当前 `QuestionController` 单飞 `ASK_PENDING` 不适合直接复用 |
| 契约 v2（intent/material/question 分字段） | `AnswerRequest` 是 `extra="forbid"`，客户端/服务端必须同步改；V1 不需要 |
| 4000 字上限 | 结构化材料可能比原始 OCR 更长；当前 `QuestionContext` 和 `AnswerRequest` 都是 4000 字，超长会拒绝。需要预算/截断/缩小框选策略 |
| Windows UIA 无障碍树 | 新依赖/COM/权限/线程/打包；且 UIA 是整窗树，不是选区树，映射复杂；V1 不建议 |

### ⛔ 建议暂缓

- UIA 作为核心输入（可先做独立 PoC，不进入产品链路）。
- 模型生成建议问题作为默认路径（先本地规则；模型建议只做按需按钮）。
- “学习用户偏好”的意图排序（先静态规则；Phase 04.3 的最小偏好只存装扮/待机）。
- 多轮追问、问答历史字段扩展已移入更新方案 Phase 05（同一截图有限追问/问答历史），本文件不重复。
- 动画/装扮不在本文件范围；当前 `CharacterCatalog` 只支持三状态/单装扮，Phase 04 的状态契约与装扮包见更新方案 §1/§4。

---

## 2. 实测：RapidOCR 3.10 已经能提供结构化文本

本机 `rapidocr 3.10.0`（`pyproject.toml` 声明 `>=3.10`，锁文件为 3.10.0）对同一张合成截图返回：

- `result.boxes`：`numpy.ndarray`，形状 `(24, 4, 2)`，每行一个四点框；
- `result.txts` / `result.scores`：24 行文本/分数，与 boxes 一一对应；
- `result.to_markdown()`：**内置版式重建**，按 y 聚行、按 x 排序、按水平间隙补空格、按垂直间隙补空行；
- `result.to_json()`：每行 `{box, txt, score}`。

`to_markdown()` 在同一张两栏 + 表格样本上的实际输出：

```text
Traceback (most recent call last):
File "app.py", line 12, in <module>
load_config('config.json')
File "config-py", line 42, in load_config
return data['model']['name']
KeyError: 'model'

2026 年第三季度产品规划
目标：在控制成本的前提下提升新用户次周留存。
范围：桌面端与移动端同步推进，不含海外站点。

左栏：本季度重点是缩短首次使用路径。   右栏：同步失败与网络切换相关。
左栏：新增引导将在灰度环境验证。    右栏：计划引入断点续传。
左栏：客服反馈集中在同步失败。    右栏：下周三前给出方案。

目标        负责人     截止日期
提升留存      张三        2026-12-01
降低延迟      李四        2026-12-15
```

对比当前 worker 直接 `"\n".join(items)` 的输出，`to_markdown()`：

- ✅ 两栏不再逐行交错，而是同一行左右并列；
- ✅ 表格行/列关系保留（空格对齐）；
- ✅ 段落间保留空行；
- ❌ 代码缩进仍丢失（`load_config` 顶格）；`config.py` 仍被识别成 `config-py`（OCR 错误，不是版式问题）。

**兼容性含义**：

1. 不需要新增 OCR 模型、ONNX 配置或依赖；
2. 不需要在 GUI 线程做复杂版式算法；可以在 Worker 内调用 `to_markdown()`；
3. `to_markdown()` 是 RapidOCR 内部工具，不是明确的公共 API；必须**包装 + 回退 + golden test**，升级 RapidOCR 时验证；
4. 代码缩进/表格语义仍不完美，需要后续的局部启发式或 UIA，但不阻塞 V1。

---

## 3. 兼容性矩阵

| 组件/接口 | 现状 | 方案需要 | 影响级别 | 处理建议 |
|---|---|---|---|---|
| RapidOCR + ONNX Runtime | Worker 一次加载，`txts/scores` | 使用 `boxes` + `to_markdown()` | 🟢 | Worker 内生成 `structured_text`；无新依赖 |
| OCR IPC `result` | `{v,type,id,text,items}` | 可选 `structured_text`（顶层） | 🟢/🟡 | 顶层可选字段；`items` 形状不变；旧客户端忽略 |
| `OCRItem` | `text, score` | 不需要改 | 🟢 | 不把 box 塞进 items，避免破坏现有精确断言 |
| `OCRResult` | `text, items` | 可选 `structured_text=""` | 🟡 | 默认空串；`items_match_text` 不变；旧结果回退 |
| `QuestionContextBuilder` | 用 `result.text` | 优先 `structured_text`，否则 raw | 🟡 | 纯 domain；新增测试；不改变无结构化时的行为 |
| `OCRService`/QProcess | 单活动 + 单待处理；20s/30s 超时 | 不变 | 🟢 | 结构化字段不改变生命周期/内存 |
| `CaptureService`/`ImageFrame` | image + screen_geometry | V1 不需要选区/窗口信息 | 🟢 | 意图卡先锚定桌宠；选区/应用上下文后续 |
| 应用上下文（进程/标题） | 无 | 可选 | 🟡 | 若加：`ImageFrame` 可选字段；前台窗口必须在 overlay 显示前采集；标题隐私 |
| UIA 无障碍树 | 无 | 可选 PoC | 🔴 | 新依赖/线程/权限；整窗树≠选区树；不进 V1 |
| `QuestionController` | `review_ready(task_id, draft)`；状态机 8 态 | 本地建议可复用 `REVIEW_REQUIRED` | 🟢 | 建议在 `QuestionPanel`/domain 生成；不新增状态 |
| 二次模型建议 | 无 | 新请求/新状态 | 🔴 | V1 不做；后续独立 endpoint + 预算/超时/取消 |
| `QuestionContext` | `text + source_task_id` | V1 不改 | 🟢 | UI 把“任务头 + 材料 + 补充问题”写进 `text` |
| `KnowledgeClient` 请求体 | 严格 `{request_id, question}` | V1 不改 | 🟢 | `test_knowledge_client` 的 body 断言可保留 |
| `AnswerRequest` 4000 字 | `extra="forbid"`，1–4000 | V1 不改 | 🟡 | 任务头+材料+问题需控制长度；超长提示缩小框选/删减 |
| 服务端 prompt | 固定“用户问题：…”；仅 user 消息 | 人格 system + 任务模板 | 🟡/🔴 | 服务端行为变更；更新测试/架构；真实样本评审 |
| 回答展示 | 长回答进纯文本气泡 | 长回答进结果卡，短回答仍气泡 | 🟡/🔴 | 新控件所有权 ADR；长回答测试更新 |
| 截图历史 | 仅原图 + 90 天 | 不变 | 🟢 | 不存 OCR/意图/应用上下文；问答历史后续 |
| 线程模型 | Qt GUI + OCR 子进程 + 网络线程 | 结构化在 Worker；建议本地 | 🟢 | 不要在 GUI 线程跑 UIA/大文本算法 |
| 客户端/服务端边界、密钥 | 不变 | 不变 | 🟢 | 二次建议也必须经自有服务端 |
| 依赖/打包 | 无 UIA/无新包 | V1 无新依赖 | 🟢 | UIA 另行评估许可证/打包 |

---

## 4. 推荐的分阶段落地

### V1：不改变服务端契约、不新增依赖（最低冲突）

1. Worker：对 `RapidOCR` 结果调用 `to_markdown()`，在 IPC `result` 里加 `structured_text`；`items` 保持原样。方法缺失/异常时回退到 `"\n".join(txts)`。
2. Domain：`OCRResult` 加 `structured_text: str = ""`；`QuestionContextBuilder` 优先用它。原始 `text` 仍保留，供“查看识别文字”和回退。
3. UI：在现有 `QuestionPanel` 顶部加：
   - 内容类型标签（代码/报错/文章/表格/其他，来自本地 `IntentSuggester`）；
   - 3 个意图 chip + “我自己问”；
   - 一个“补充问题”输入框（与材料编辑框分开）。
4. 提交：当用户选了 chip 或输入了补充问题，`QuestionPanel` 组装：
   ```
   用户从屏幕框选了一段内容，选择的任务是【找错】。
   以下是识别到的文字（可能丢失部分版式）：
   <结构化文本>
   用户补充问题：<补充问题 或 "无">
   ```
   仍然通过现有 `QuestionContext(text=...)` → `confirm_question` → `KnowledgeClient` 发送，**请求体仍是 `{request_id, question}`**。
5. 服务端：加 system 人格 + 任务化提示词 + 长度约束；更新精确提示词测试；无契约变更。
6. 短回答继续 `DialogueBubble`；长回答先不做结果卡（或仅做最小滚动窗口），避免同时改 UI 契约。

**V1 的结果**：用户能在不手打问题的情况下选“找错/解释/总结/翻译”，材料已经是结构化文本，模型收到的是“任务 + 材料”而不是“材料=问题”。**不需要契约 v2、不需要 UIA、不需要二次模型调用。**

### V1.5：可选增强（需要小批准）

- 应用上下文：`ImageFrame` 加可选 `app_process`（默认只进程名，不含标题）；前台窗口在 overlay 显示前采集；UI 显示且可移除。
- “让看山猜猜我想问什么”按钮：调用自有服务端的新 `mode=suggest` 或独立 `/v1/suggestions`；只发送已确认文本；明确提示“会多一次请求”；失败回退本地建议；独立超时，不触发 30 秒长等待。
- 结果卡：长回答走 `AnswerCard`，短回答仍气泡；需要 ADR/所有权与测试更新。

### V2：需要契约/架构决策

- `intent/material/question/app_context` 分字段的契约 v2；
- UIA 无障碍树（独立端口、后台线程、超时、功能开关、依赖/打包评估）；
- 多轮追问、问答历史关联、来源/相关追问；
- 用户偏好学习（本地计数，不存内容）。

---

## 5. 需要重点讨论的冲突

### 5.1 隐私口径：“不默认传 OCR 全文”

`ARCHITECTURE.md:18` 的原文是：

> 知识服务只接收用户确认的最小问题文本；不传截图原图，不默认传 OCR 全文。

当前实现实际上把 OCR 全文放进 `question` 发送；V1 方案会继续发送“结构化材料 + 任务头 + 补充问题”。这不是新增泄露（现状已如此），但**文字契约与实现不一致**。需要明确选择：

- **A（推荐，V1）**：允许在用户明确点击 chip/确认后，把 OCR 材料（纯文本，不含原图）发给自有服务端；补充数据最小化：字符上限、无应用标题默认、服务端不落盘/不日志正文、回答后不保留材料。
- **B**：只发“用户选的任务 + 本地摘要/摘录”，不发全文；模型可能因材料不全答错，不建议。
- **C**：先不改，维持当前“OCR 全文当问题”的模糊状态；不建议，因为体验与合规都无法解释。

无论选哪个，都要更新 `ARCHITECTURE.md`/`PRD.md` 的措辞，并加一条测试/评审项。

### 5.2 4000 字上限

- 当前 `QuestionContext` 和 `AnswerRequest` 都是 4000 字；
- 结构化文本（空格对齐、表格）比原始文本更长：本次样本 391 → 437 字（+12%）；大截图可能超限；
- V1 建议：任务头 ≤200 字、材料 ≤3200 字、补充问题 ≤500 字；超限时 UI 提示“内容过长，请缩小框选或删减”，**不静默截断**；
- 需要放宽到 8000/12000 时，属于契约变更，需评估知乎模型 token 上限（C1 未验证）。

### 5.3 服务端人格与“固定提示词”

- `prompt.py` 目前是固定通用提示；`zhihu_agent.py` 只有一条 user 消息；
- 加 system 人格 + 任务模板是**服务端行为变更**，不改变客户端契约；
- 但 `tests/server/test_contracts.py:36-42` 和 `tests/server/test_provider_zhihu_agent.py:52` 锁定了当前提示词/消息结构，必须同步更新（不是放宽断言，而是新契约）；
- `ARCHITECTURE.md:107` 的“固定提示词”需更新；
- 真实知乎模型的长度/格式效果仍需 C1 样本验证，不能只靠假 Provider。

### 5.4 二次模型建议调用的状态/成本

- 当前 `QuestionController` 只有 `ASK_PENDING` 一个等待态，并启动 30 秒长等待计时；
- 如果在确认前插入“建议生成”，需要新状态（如 `SUGGESTING`）或独立服务/控制器，否则会误触发长等待、取消、超时逻辑；
- 会多消耗一次 Provider 额度；建议默认本地建议，二次调用仅作为显式按钮，独立超时/取消/预算，不阻塞主回答。

### 5.5 长回答结果卡

- 现有 `DialogueBubble` 是 `PetWindow` 持有的唯一气泡（ADR 0001）；
- 新增 `AnswerCard` 是第二个顶层窗口，需要明确所有权、关闭顺序、不抢焦点、选中/复制、Esc、屏幕边缘；
- 现有 `test_confirmed_question_reaches_plain_answer_bubble` 用 560 字回答并断言气泡，需要改为“长回答进结果卡”的新契约；
- 短回答气泡测试可保留；不要为了过测试而放宽断言。

### 5.6 UIA

- 新依赖（`uiautomation`/`comtypes`/`pywin32` 之一）或许可直接用 `ctypes` COM，但仍是新模块；
- UIA 读取整窗树，不是选区树；把用户框选区域映射到元素需要额外工作；
- UIA 调用可能阻塞，禁止在 GUI 线程直接跑；
- 建议先做独立 PoC（读取记事本/浏览器一段选中文本），验证覆盖率、耗时、隐私，再决定是否进产品。

---

## 6. 对现有测试的影响

### 6.1 可以保持不变

- `tests/test_ocr_protocol.py`：只要 `structured_text` 是可选顶层字段，现有 round-trip 测试仍通过；新增含字段的用例。
- `tests/test_ocr_worker.py`：`FakeEngine` 没有 `boxes`/`to_markdown` 时，Worker 必须回退；现有 `items` 精确断言保持不变。新增“有 boxes/to_markdown”的用例。
- `tests/test_knowledge_client.py`：V1 请求体仍是 `{request_id, question}`，现有 `set(body) == {...}` 断言保持不变。
- `tests/test_domain_question.py`：无结构化文本时行为不变；新增 `structured_text` 优先用例。
- `tests/test_question_panel.py`：未选 chip/未填补充问题时行为不变；新增任务化 text 用例。
- `tests/test_dialogue_bubble.py`：短回答仍走气泡；现有纯文本/分页测试保留。
- `tests/test_question_asking.py`：`confirm_and_ask` 签名不变；状态机不变。

### 6.2 必须更新（有明确理由）

- `tests/server/test_contracts.py:36-42`：提示词结构从“用户问题：”改为“system 人格 + 任务/材料”；这是新契约。
- `tests/server/test_provider_zhihu_agent.py:52`：`messages[0]` 从 user 变为 system；这是人格化行为。
- `tests/test_pet_window.py:650`：长回答从气泡改为结果卡（或加长度阈值分流）；这是回答面契约。
- 如果 `QuestionPanel` 视觉重做，`tests/test_question_panel*.py` 的控件查找需更新；建议 V1 只加控件，不换类。

### 6.3 新增测试

- Worker `structured_text` 生成/回退/异常；
- `OCRResult` 可选字段与 items 对齐；
- `IntentSuggester` 内容类型/建议排序；
- 面板 chip 选择、补充问题、任务化 text、零网络确认前；
- 服务端人格/任务 prompt golden；
- 结果卡 Markdown/滚动/复制/回踢/无裁剪；
- 隐私：确认前无请求；服务端不落盘/不日志正文（可用日志捕获断言）。

---

## 7. 与现有已实现功能的关系

| 已实现功能 | 是否受影响 | 说明 |
|---|---|---|
| 截图与取消 | 不受影响 | V1 不改 CaptureService；如需选区矩形/应用上下文，另加可选字段 |
| OCR Worker + QProcess | 不受影响 | 只加结果字段；进程/重启/关闭不变 |
| OCR 低分反馈 | 可复用 | 结构化文本不改变 `items/scores`；低分提示仍按行 |
| 截图历史 | 不受影响 | 仍只存原图；新数据不默认入库 |
| 单轮问答/状态机 | V1 不受影响 | 任务化 text 仍走 `QuestionContext`；无新状态 |
| 服务端多 Secret/超时 | V1 不受影响 | 仍一次请求；二次建议不进入 V1 |
| 边缘吸附/对话气泡 | 不受影响 | 短回答/本地台词仍用现有气泡 |
| 菜单/设置占位 | 不受影响 | 意图卡入口仍在截图流程内 |

---

## 8. 建议的决策点（按顺序）

1. **隐私口径**：批准“用户确认后可发送纯文本 OCR 材料（不含原图）”并写入架构/PRD；这是 V1 的前提。
2. **V1 是否只做“意图 chip + 结构化文本 + 服务端人格”**（不改契约、不加依赖、不加二次调用）。
3. **长回答结果卡**：是否与 V1 同批；若同批，先写 ADR/所有权与验收。
4. **4000 字预算**：V1 是否保持 4000；若放宽，先验证知乎模型 token 上限。
5. **UIA**：是否做独立 PoC；不进 V1。
6. **二次模型建议**：是否需要；若需要，独立 endpoint/状态/预算，不进 V1。

---

## 9. 结论

- **技术上没有硬冲突**：RapidOCR 3.10 已经提供 boxes 和 `to_markdown()`，Worker/IPC 加可选字段即可；不需要换模型、换 OCR、加依赖。
- **V1 可以在现有 `QuestionContext`/`KnowledgeClient`/服务端契约不变的情况下完成**：意图 chip + 结构化文本 + 任务化 `text` + 服务端人格。
- **真正的风险不在 OCR，而在产品/隐私/契约**：是否允许发送 OCR 材料、4000 字上限、长回答结果卡的所有权、二次模型调用的成本。
- **UIA 与二次模型建议建议后置**；它们会引入新依赖、新线程、新状态，当前阶段不值得。

下一步如果批准，建议先做 V1 的 **SPIKE（不接产品）**：用现有 Worker 输出 `structured_text`，在现有 `QuestionPanel` 加 3 个 chip，假 Provider 跑 5 类样本，验证“用户选意图后模型回答方向正确”，再决定是否进入正式实现。
