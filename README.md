# 知乎看山截图桌宠

以刘看山为形象的 Windows 桌面陪伴与知识辅助项目。Pet 基础互动、GIF 动画、用户主动截图、本地 OCR、可编辑文字确认、本地截图历史和经自有 FastAPI 的单轮问答已实现。回答目前由原漫画气泡以纯文字逐字分页显示；问答历史和知乎正式接口授权仍待后续核实。

## 环境

- Windows 目标平台
- Python 3.12（由 `.python-version` 指定）
- uv

安装 Python 3.12 后，在仓库根目录同步锁定依赖：

```powershell
uv sync --locked
```

需要同步服务端依赖进行开发时，选择 workspace 中的后端包：

```powershell
uv sync --locked --package kanshan-pet-server
```

启动桌宠窗口：

```powershell
uv run --locked python -m kanshan_pet
```

### 调整看山的回答语气

服务端固定人格与任务回答规则位于 [`server/kanshan_api/prompt.py`](server/kanshan_api/prompt.py) 的 `KANSHAN_SYSTEM_PROMPT`。以后若只想调整看山说话的语气，可以修改这段提示词；当前没有桌面端的人格设置入口。保留五种任务目标、已确认文本与 system 指令的分离，以及信息不足时说明限制、不编造事实或来源等约束。若需要改变问答 API、数据外发范围或消息结构，应先按 `AGENTS.md` 审查相应设计，不能仅靠改提示词处理。

修改后从仓库根目录运行聚焦检查，再**重启服务端进程**使新提示词生效；已运行的服务不会自动读取文件改动：

```powershell
uv run --locked --all-packages ruff check server/kanshan_api/prompt.py
uv run --locked --all-packages pytest -q tests/server/test_prompt.py tests/server/test_provider_zhihu_agent.py tests/server/test_answer_flow_integration.py
```

如修改了任务规则或事实边界，还应同步更新相关测试并运行完整回归。用少量合成问题对照修改前后的真实回答，检查角色语气、任务完成度和不编造情况；提示词测试通过只证明发送的消息符合契约，不能保证模型实际措辞。验收样本及当前未验证项见 [03.4 交付报告](docs/reports/change-personality.md)。

窗口播放 `idle.gif`；左键点击播放一轮 `clicked.gif` 后返回待机，按住并移动时播放 `dragging.gif`，松手返回待机。将鼠标移到角色上可看到“右键退出”提示。右键菜单可选择“截图识别”主动框选屏幕区域；完成后本地 OCR 将识别结果放入可编辑审核面板，Escape 可取消框选，面板可修改文本或重新截图。空结果会提示重拍；有文本但分数低于默认审核阈值 `0.98` 时会提示检查并保留原文。分数只作为人工检查提示，不代表识别正确概率。用户明确确认后客户端向自有 FastAPI 发问题文本，回答在看山气泡中逐字显示；客户端不直接调用知乎。右键菜单中选择“退出”关闭应用。GIF 缺失或损坏时回退为可互动的中性占位角色。截图和 OCR 在本地执行；刘看山形象素材的正式使用授权仍需核查。

### 本地截图历史与菜单扩展

截图成功后，客户端会将完整框选原图以 PNG 保存到本地应用数据目录，并保留 90 天；即使 OCR 失败也会保存，取消或失败的截图不会生成历史记录。右键菜单的“截图历史”可打开原图并删除单条记录。截图历史只保存图片及必要元数据，不保存 OCR 文本、问题或回答，也不会上传网络。Windows 人工验收已通过，自动化验证及存储位置见 [截图历史交付报告](docs/reports/screenshot-history.md)。

当前自定义桌宠菜单是后续界面的承载入口：“设置”和“桌宠装扮”仍是未开放的占位项。可扩展方向及依赖关系如下：

- **菜单视觉美化**：可独立改进分组、图标、动效、间距和主题；沿用现有菜单容器及动作接线，不需要改变截图历史存储、OCR 或桌宠状态架构。
- **历史缩略图**：以已保存的完整 PNG 原图为数据源，增加可重建的派生缩略图/缓存；不重复保存第二份“原图”，并与原图删除、90 天清理保持一致。
- **问答历史**：待知乎问答接入和历史字段/保留策略获批后，通过截图历史 ID 关联已确认的问题与回答；复用原图，按单独设计增加数据库字段或关联结构与迁移。
- **应用设置**：需另行确定设置项、默认值、持久化格式和校验策略，再把菜单占位项连接到设置界面。
- **桌宠设置与装扮**：需先确定可用素材目录/清单、授权边界及动画切换规则，再设计装扮界面；复用现有角色资源目录和动画播放能力，不把素材管理混入截图历史模块。

以上均为后续扩展方向，不代表已实现或已完成详细设计；任务与依赖见 [ROADMAP.md](ROADMAP.md)。

真实拖拽松手时，角色进入贴边阈值范围会吸附到当前屏幕可用区外边缘；当前默认阈值为 48 Qt 逻辑像素。有效点击和拖拽松手各有 30% 概率显示本地固定台词。原漫画气泡以纯文字逐字分页显示回答，使用“下一页”和“关闭”按钮；日常短台词继续使用气泡，单页台词显示完约 3 秒后自动收起。截图 OCR 文字确认在独立的基础审阅窗口中完成。用户报告的末行遮挡、Markdown 原样显示和无法回翻问题尚未解决，后续按 `ROADMAP.md` 设计并验收。

本轮边缘吸附与对话气泡的人工验收已由用户确认全部通过，无需重复。后续若修改行为，可在 Windows 单屏桌面把看山分别拖到四边和角落，确认贴边后可拖离、任务栏不被遮住。多次点击、拖拽直到气泡出现，检查它跟随角色且不遮住角色、长短句逐字显示、翻页和关闭有效；右键退出后确认无残留气泡或应用进程。详细结果与证据边界见 [边缘吸附与对话报告](docs/reports/pet-edge-dialogue.md)。

OCR 质量反馈的 Windows 人工验收已通过：空结果重拍提示、低分结果保留并可编辑、日常桌宠互动和退出清理均已检查。当前反馈功能使用固定默认阈值 `0.98`；通过本地配置调整阈值属于后续扩展。实现、自动化验证及验收状态见 [OCR 质量反馈报告](docs/reports/ocr-confidence-feedback.md)。

### OCR 模型内存占用优化（已批准设计，尚未实现）

目前运行中的客户端会在应用启动时启动独立 OCR Worker，并由 Worker 加载 RapidOCR + ONNX Runtime 模型、复用处理多次截图识别。后续计划改为首次成功框选并产生有效识别请求时才启动 Worker；识别任务全部处理完、队列清空后按可调整的空闲时间阈值退出进程，下次识别时再加载。取消框选不启动模型，识别过程中不因空闲计时终止 Worker。这样设计旨在降低不使用 OCR 时的内存占用；实际节省量和首次/再次加载等待尚待 Windows 实测。

5 分钟是待验证的默认阈值候选值，当前客户端没有该空闲退出行为，也没有可调整它的配置入口。时间阈值与上文 `0.98` 的 OCR 分数审核阈值互不相关。技术边界和待定配置细节见 [OCR 生命周期架构决策](docs/adr/0003-ocr-idle-lifecycle.md)及 [ROADMAP.md](ROADMAP.md)。

### 调整贴边范围与扩展本地台词

贴边范围由 `kanshan_pet/ui/edge_snap.py` 中 `snap_to_outer_edge(..., threshold: int = 48)` 的默认参数控制，单位是 Qt **逻辑像素**。当前版本的 48 像素范围已由用户人工验收确认，`tests/test_edge_snap.py` 和 `tests/test_pet_window.py` 以 48/49 像素测试边界。`PetWindow` 调用该函数时没有另传阈值，因此改这一个默认值就会改变实际行为。将来调整数值后须同步更新阈值边界测试与本任务规格，运行聚焦及全量测试；还应针对新范围检查四边、角落、从边缘拖离，以及稍远处是否误吸附。

现有点击和拖拽释放的固定台词集中在 `kanshan_pet/ui/dialogue_lines.py` 的 `LINES` 中。直接在 `"click"` 或 `"drag_release"` 对应的元组里追加字符串，就会在该类有效互动触发对话时参与随机选择；不需要改动气泡绘制、逐字显示或分页代码。每次有效互动仍先按统一的 30% 概率决定是否说话，再从对应台词池随机选一句。若要让新的互动事件说话，仍需增加事件接线、台词池及相应测试；仅增加 GIF 或台词字符串不会自动创建新事件。

### 更换对话气泡外观

当前气泡由 `kanshan_pet/ui/dialogue_bubble.py` 的 `DialogueBubble.paintEvent()` 用 Qt 绘制，**没有可直接替换的气泡 PNG/GIF 文件或样式配置**。若只调整背景色、描边、圆角和尾巴形状，需修改该方法；文字与按钮的内边距在同一文件的 `__init__()` 中，宽高计算在 `show_message()` 中。修改时须保持透明窗口、尾巴能随上下左右方位变化、正文和“下一页/关闭”按钮不被遮挡、不同长度文本能分页且气泡留在屏幕可用区。若想用自制图片气泡，当前不能仅把图片放进文件夹替换，还需要另行实现随尺寸伸缩及四方尾巴的绘制方案，并补气泡定位、长文和退出测试。

### 替换和增加动画

角色包位于 `kanshan_pet/assets/characters/kanshan/`，三个基础文件分别为 `animations/idle.gif`、`animations/clicked.gif`、`animations/dragging.gif`。替换同名文件后重启应用即可；新文件须保持透明背景，并在 `manifest.json` 中核对 `source_box`（覆盖整个动作可见范围）和一次性动作的 `max_duration_ms`。窗口根据这些范围等比缩放并对齐底部，不按 GIF 原画布比例直接拉伸。

要让生成的 GIF **不改代码即可替换或增加**，请满足这些条件：

- 文件是 Qt 可读取的 `.gif`，放在上述 `animations/` 目录；`manifest.json` 的 `file` 只写该目录内的文件名。保持角色外透明，否则背景会一起显示并被计入鼠标命中区域；命中区域逐帧按不透明部分计算，避免某帧角色完全消失或主体大幅偏移。现有基础动画测试要求 GIF 至少有两帧。
- 每个 GIF 的 `source_box: [x, y, width, height]` 使用原 GIF 画布像素坐标，宽高为正、不能超出画布，并须覆盖**所有帧**中角色和动作的可见部分。画布尺寸不必是 128×128；程序按 `source_box` 等比缩入默认 128×128 的桌宠窗口，最长边最多约 116 逻辑像素，底部留 6 像素。若动作超出 `source_box` 会被裁掉；透明留白过多则角色会显得偏小。
- `idle` 和 `dragging` 配置 `"repeat": true`；`clicked` 配置 `"repeat": false`，并设置正整数 `max_duration_ms`，应足够播放完整动作，以免提前回待机。同状态的 `variants` 须采用相同的 `repeat` 值；`idle_actions` 必须是一次性动作（`false`）并设置正整数 `idle_action_interval_ms`。新增全新互动事件仍需要代码接线和测试。

未来增加**现有事件**的动画变体：将 GIF 放进同一 `animations/` 目录，在 `manifest.json` 的 `variants` 中为 `idle`、`clicked` 或 `dragging` 添加条目，格式与 `animations` 中的条目一致。每次进入该状态会按登记顺序轮换。增加定时待机小动作：在 `idle_actions` 中登记一次性 GIF，并将 `idle_action_interval_ms` 设为正整数；保持空列表则不启用。全新鼠标事件仍需接入窗口事件处理并补测试。修改素材或配置后运行 `uv run --locked pytest -q tests/test_pet_animations.py tests/test_pet_window.py`，再做 Windows 实机点击、拖拽、透明区域和关闭验收。

窗口在自动测试中使用 Qt 的 offscreen 平台；Pet V0 的人工验收此前已由用户确认通过，本次不重复。平台和显示器配置等证据边界见 [Pet V0 报告](docs/reports/pet-v0.md)。

运行基础检查：

```powershell
uv lock --check
uv sync --locked
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pytest -q
```

客户端包位于 `kanshan_pet/`，FastAPI 服务端包和独立依赖声明位于 `server/`。两者使用 uv workspace 和同一锁文件管理，但后续客户端发布配置不得把仅服务端需要的依赖打入桌面应用。

## 项目文档

- `AGENTS.md`：项目工程约束与协作纪律
- `CONTEXT.md`：产品背景、术语和当前范围
- `ROADMAP.md`：阶段目标与依赖
- `docs/INDEX.md`：设计和技术文档入口
- `docs/ARCHITECTURE.md`：已批准详细架构及尚未解决的验证项

本仓库不包含知乎密钥、真实截图或用户 OCR 内容。客户端只在用户确认后把问题文本发给自有 FastAPI；知乎正式接口授权、额度和真实能力尚待核实，不能把本地替身验证当作官方能力验证。

## 目录速查

- `kanshan_pet/`：桌面客户端包；`__main__.py` 是启动入口，`app.py` 创建单个桌宠窗口，`application/app_controller.py` 持有应用级 OCRService，`ocr/service.py` 以 QProcess 管理独立 Worker，`ocr/worker_main.py` 加载并复用 RapidOCR 模型；当前 Worker 于应用启动时常驻，按需启动与空闲退出待开发。`ui/pet_window.py` 负责互动和关闭，`ui/animation_catalog.py` 与 `ui/animation_player.py` 负责素材校验和播放；`ui/edge_snap.py` 和 `ui/dialogue_*.py` 负责吸附与本地对话。
- `server/kanshan_api/`：FastAPI 问答服务端、契约和供应商适配器；知乎正式接口能力仍待核实。
- `tests/`：pytest 测试。
- `docs/`：架构设计、技术路线和文档索引。
- `pyproject.toml` / `server/pyproject.toml`：客户端/服务端依赖与工具配置；`uv.lock` 统一锁定解析结果。

完整目录职责见 `docs/ARCHITECTURE.md` 第 9 节。
