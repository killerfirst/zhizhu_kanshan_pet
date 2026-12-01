# 知乎看山截图桌宠

以刘看山为形象的 Windows 桌面陪伴与知识辅助项目。Pet 基础互动、GIF 动画、用户主动截图、本地 OCR、可编辑文字确认、本地截图历史和经自有 FastAPI 的单轮问答已实现。回答按结构及气泡单页能力进入纯文本漫画气泡或 Markdown 结果卡；问答历史和知乎正式接口授权仍待后续核实。03.6 回答展示已获用户人工验收确认，具体证据边界见交付报告。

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

服务端固定人格与任务回答规则位于 [`server/kanshan_api/prompt.py`](server/kanshan_api/prompt.py) 的 `KANSHAN_SYSTEM_PROMPT`。简单问题优先请求模型用单段纯文本完整回答；需要代码、表格、步骤或较长解释时可使用 Markdown。此规则不保证模型一定遵循，最终仍由客户端按实际回答分流。当前没有桌面端的人格设置入口；修改提示词后须重启服务端。保留五种任务目标、已确认文本与 system 指令的分离，以及信息不足时说明限制、不编造事实或来源等约束。若需要改变问答 API、数据外发范围或消息结构，应先按 `AGENTS.md` 审查相应设计，不能仅靠改提示词处理。

修改后从仓库根目录运行聚焦检查，再**重启服务端进程**使新提示词生效；已运行的服务不会自动读取文件改动：

```powershell
uv run --locked --all-packages ruff check server/kanshan_api/prompt.py
uv run --locked --all-packages pytest -q tests/server/test_prompt.py tests/server/test_provider_zhihu_agent.py tests/server/test_answer_flow_integration.py
```

如修改了任务规则或事实边界，还应同步更新相关测试并运行完整回归。用少量合成问题对照修改前后的真实回答，检查角色语气、任务完成度和不编造情况；提示词测试通过只证明发送的消息符合契约，不能保证模型实际措辞。验收样本及当前未验证项见 [03.4 交付报告](docs/reports/change-personality.md)。

窗口播放 `idle.gif`；左键点击播放一轮 `clicked.gif` 后返回待机，按住并移动时播放 `dragging.gif`，松手返回待机。将鼠标移到角色上可看到右键菜单和“截图识别”提示。右键菜单可选择“截图识别”主动框选屏幕区域；完成后本地 OCR 将识别结果放入可编辑审核面板，Escape 可取消框选，面板可修改文本或重新截图。空结果会提示重拍；有文本但分数低于默认审核阈值 `0.98` 时会提示检查并保留原文。分数只作为人工检查提示，不代表识别正确概率。用户明确确认后客户端向自有 FastAPI 发问题文本；短纯文本回答在看山气泡逐字显示，结构化或超出单页容量的回答在结果卡显示。客户端不直接调用知乎。右键菜单中选择“退出”关闭应用。GIF 缺失或损坏时回退为可互动的中性占位角色。截图和 OCR 在本地执行；刘看山形象素材的正式使用授权仍需核查。

### 首次使用引导（已通过人工验收）

没有引导完成标记时，桌宠首次显示后会在旁边提示“右键看山 → 截图识别 → 选区、检查文字、确认提问”。可点“开始截图”进入现有主动截图流程，或点“知道了”收起。点任一按钮或从右键菜单选择“截图识别”后，客户端会在本地应用数据目录的 `first_time.ini` 写入独立完成标记；之后启动不再重复提示。仅关闭应用而未操作引导不会写入标记，下次仍会显示。标记写入失败时本次会话收起引导，下次仍可能显示。已有截图历史不会影响此判定。引导不自动截图、识别或向服务端发送数据。自动化结果和人工验收边界见 [首次使用引导交付报告](docs/reports/first-time-guide.md)。

开发时若需重复体验引导，先退出客户端。在资源管理器地址栏粘贴 `%LOCALAPPDATA%\ZhihuKanshanPet\ZhihuKanshanPet`，找到 `first_time.ini`，将 `[first_time]` 节下的 `v1\completed=1` 改为 `v1\completed=0`，保存后重启。**文件只在点“知道了”“开始截图”或右键菜单“截图识别”并成功写入时才创建**；若没有该文件，无需修改，直接启动就是首次使用状态。客户端只把值 `1` 视为已完成；不要改动截图历史文件。

要修改引导文案，编辑 `kanshan_pet/ui/first_time_guide.py` 中 `self.message = QLabel(...)` 的文字，保存并重启客户端即可。若引导已完成，先按上段把完成值改为 `0`，再重启预览新文案；改动文案后也应同步更新对应测试。

### 本地截图历史与菜单扩展

截图成功后，客户端会将完整框选原图以 PNG 保存到本地应用数据目录，并保留 90 天；即使 OCR 失败也会保存，取消或失败的截图不会生成历史记录。右键菜单的“截图历史”可打开原图并删除单条记录。截图历史只保存图片及必要元数据，不保存 OCR 文本、问题或回答，也不会上传网络。Windows 人工验收已通过，自动化验证及存储位置见 [截图历史交付报告](docs/reports/screenshot-history.md)。

当前自定义桌宠菜单已提供“桌宠装扮”入口，可在本次运行期间选择本地有效装扮；“设置”仍是未开放的占位项。可扩展方向及依赖关系如下：

- **菜单视觉美化**：可独立改进分组、图标、动效、间距和主题；沿用现有菜单容器及动作接线，不需要改变截图历史存储、OCR 或桌宠状态架构。
- **历史缩略图**：以已保存的完整 PNG 原图为数据源，增加可重建的派生缩略图/缓存；不重复保存第二份“原图”，并与原图删除、90 天清理保持一致。
- **问答历史**：待知乎问答接入和历史字段/保留策略获批后，通过截图历史 ID 关联已确认的问题与回答；复用原图，按单独设计增加数据库字段或关联结构与迁移。
- **应用设置**：需另行确定设置项、默认值、持久化格式和校验策略，再把菜单占位项连接到设置界面。
- **桌宠设置与装扮偏好**：04.3 已实现装扮、待机变体与小动作开关的本地保存和重启恢复；完整菜单与设置界面留在 04.4，不把素材管理混入截图历史模块。

上述未完成项的任务与依赖见 [ROADMAP.md](ROADMAP.md)。

真实拖拽松手时，角色进入贴边阈值范围会吸附到当前屏幕可用区外边缘；当前默认阈值为 48 Qt 逻辑像素。有效点击和拖拽松手各有 30% 概率显示本地固定台词。短回答使用纯文本漫画气泡逐字显示，最多十行且一页读完；普通互动、状态与反馈仍按最多四行分页，日常单页台词显示完约 3 秒后自动收起。结构化或超出气泡容量的回答使用可滚动、可复制的 Markdown 结果卡；关闭后可从桌宠右键菜单“查看当前回答”重开，直到新任务替换。截图 OCR 文字确认在独立的基础审阅窗口中完成。回答展示已获用户人工验收确认，详见 [03.6 交付报告](docs/reports/answer-display.md)。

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

当前角色包在 `kanshan_pet/assets/characters/kanshan/`，动画文件放在 `animations/`，配置见 `manifest.json`。03.5 已提供 `idle`、`clicked`、`dragging`、`reading`、`thinking`、`answering`、`error` 七种动作；人工验收已通过。04.1 定义的 v2 独立装扮包放在 `outfits/<outfit_id>/`，每包有自己的 `manifest.json` 和 `animations/`；用户已确认 04.1 人工验收通过，逐项实机记录未提供。04.2 应用内发现和会话内切换已获用户人工验收通过。v2 可选 `feeding_wait` 与 `chewing` 目前只是素材状态，不会触发投喂。格式、字段和同包回退见 [装扮包格式](docs/design/OUTFIT-PACK.md) 与 [动画状态](docs/design/ANIMATION-STATES.md)，验收证据边界见 [04.1 交付报告](docs/reports/outfit-pack-format.md) 和 [04.2 交付报告](docs/reports/outfit-switching.md)。

- **替换现有动画**：用新的透明 GIF 替换同名文件，或修改对应 `file` 文件名。按 GIF 原画布像素更新 `source_box: [x, y, width, height]`，确保覆盖所有帧；`clicked`、`answering`、`error` 等一次性动作还要设置足够播放完整动作的 `max_duration_ms`。重启桌宠查看效果。
- **增加同一动作的动画**：把新 GIF 放进当前装扮的 `animations/`，在 `manifest.json` 的 `variants` 中按现有动画条目格式登记到对应动作名下；待机变体通过“待机设置”固定选择，其他动作变体在进入该状态时轮换播放。变体的 `repeat` 须与原动作一致。定时待机小动作可登记在 `idle_actions`，并设置正整数 `idle_action_interval_ms`。
- **增加全新动作或更换互动逻辑**：仅添加 GIF 不会产生新触发事件。状态名契约在 `kanshan_pet/domain/outfit.py`；任务动作映射在 `kanshan_pet/domain/animation_state.py`，点击、拖拽由 `kanshan_pet/ui/pet_window.py` 的事件方法触发，并须补测试。新增业务阶段先按架构流程审查。

**切换装扮（04.2，已通过人工验收）：**在 `kanshan_pet/assets/characters/kanshan/outfits/<outfit_id>/` 放入符合 [装扮包格式](docs/design/OUTFIT-PACK.md) 的 `manifest.json` 和 `animations/*.gif`，重启客户端后右键看山，选择“桌宠装扮”，再选择新装扮；`classic` 可切回。列表会标出当前项和无效包，无效原因可悬停查看。04.3 起，成功切换会立即保存活动装扮，并将其待机选择重置为基础待机；不会触发投喂。仓库目前只附带 `classic` 正式素材；新增素材须先核查授权。04.2 的验收与证据边界见 [装扮切换报告](docs/reports/outfit-switching.md)。

**新增装扮简明步骤（以 `winter` 为例）：**

1. 新建 `kanshan_pet/assets/characters/kanshan/outfits/winter/`，放入 `manifest.json` 和 `animations/` 文件夹。可复制一套有效的 v2 装扮；若从根目录经典包复制，需将清单的 `schema_version` 改为 `2`，并增加 `display_name`（例如“冬日看山”）。`display_size` 保持与经典包一致。
2. 将这套装扮的 GIF 放进自己的 `animations/`。至少提供 `idle`（待机）、`clicked`（点击）、`dragging`（拖拽）三种动画，并在清单的 `animations` 中登记；复制清单后，保留的每条素材引用都必须有对应文件。
3. 修改各动画的 `file` 和 `source_box: [x, y, width, height]`，后者按 GIF 实际画布像素填写。额外待机动画登记到 `variants.idle`，自动播放的一次性小动作登记到 `idle_actions`；完整字段示例见 [装扮包格式](docs/design/OUTFIT-PACK.md)。
4. 重启应用，右键看山 →“桌宠装扮”→“冬日看山”；再进入“待机设置”选择该包的待机变体。若装扮不可选，悬停查看无效原因。

目录示例：

```text
kanshan_pet/assets/characters/kanshan/outfits/winter/
├── manifest.json
└── animations/
    ├── idle.gif
    ├── clicked.gif
    ├── dragging.gif
    └── idle-reading.gif
```

**请保留根目录 `kanshan/animations/` 及同级 `manifest.json`。**它们仍用于“经典看山”、默认启动和新增装扮失效时的回退；新增装扮的素材放到各自的 `outfits/<outfit_id>/animations/`。

**待机与偏好（04.3，已通过人工验收）：**右键看山选择“待机设置”，可选择当前装扮的基础待机及清单中登记的待机变体，并开关自动待机小动作；当前选项会标明。正式 `classic` 装扮目前只有基础待机且没有小动作素材。偏好写在 Qt `AppLocalDataLocation/preferences.json`（Windows 为当前用户的本地应用数据目录），包含格式版本、活动装扮、待机序号和小动作开关。配置损坏或引用失效时启动回退并提示；损坏文件只在用户主动修改后备份为同目录的 `.corrupt-*` 文件，才尝试保存新配置。保存失败时本次会话仍生效，但重启可能不保留。验证记录见 [04.3 交付报告](docs/reports/pet-preferences.md)。

点击“待机小动作”后，弹窗会保留并立即显示“已开启”或“已关闭”。如果显示“当前装扮没有待机小动作”，仍可保存开关偏好。要观察自动播放，请切换到配置了 `idle_actions` 的装扮，开启后等待清单设置的间隔。

改动后运行 `uv run --locked pytest -q tests/test_pet_animations.py tests/test_pet_window.py tests/test_task_feedback.py`，再在 Windows 桌面检查动作、透明区域、点击拖拽和退出。更多实现与验收边界见 [03.5 交付记录](docs/reports/task-feedback.md)。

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
