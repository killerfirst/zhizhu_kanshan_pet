# 知乎看山截图桌宠

看山是 Windows 桌面伴侣。你可以点击、拖动和更换装扮，也可以主动框选屏幕上的文字，在本机识别并编辑后再提问。在回答气泡或卡片中可以继续追问；主窗口可以搜索本地问答历史，也可以把历史截图拖给看山以整理知识笔记。

## Windows 快速开始

安装 uv 后，在仓库根目录同步依赖并启动客户端。项目的 Python 版本由 [版本文件](.python-version) 固定为 3.12。

```powershell
uv sync --locked
uv run --locked python -m kanshan_pet
```

## 体验路线

1. **打开主窗口。** 启动时会出现「看山 · 桌面助手」。关闭这个窗口后，可右键看山点「打开主窗口」，或点击系统托盘里的看山。右键菜单还有「截图识别」和「知识笔记」。左键单击和双击都用于互动，按住左键拖动可移动桌宠。
2. **装扮与互动。** 在「桌宠装扮」选择「经典看山」或「像素看山」。两套装扮均有 7 个随机点击动作与 4 个随机待机小动作；「待机设置」可以选择当前装扮提供的变体并开关随机小动作（基础待机满 10 秒触发一次），设置在重启后恢复。
3. **截图。** 切到有测试文字的窗口，按 **Alt + Shift + G**，拖动框选后松开。按 **Esc** 可取消。快捷键被占用时，首页会提示，你仍可从主窗口点「开始截图」或从右键菜单点「截图识别」。
4. **审阅并提问。** 本地 OCR 完成后，检查和编辑识别材料。选择「简单解释」使用知乎简单模型，优先以短纯文本气泡回答；选择「深入解释」使用深度模型，按需给出原理、推导和详细解释。另可选择其他推荐任务、补充问题或重新截图；未选择解释模式时沿用原有深度模型。点击「确认并提问」才将确认文本和可选模式发送给本项目 FastAPI。实际短纯文本进入气泡，结构化或较长的回答进入结果卡，两种回答都可从首页「查看当前回答」重开。 [问答服务配置](server/README.md)
5. **继续追问。** 收到回答后，直接点击气泡或长回答卡片中的「看不懂」「深入解释」「举个例子」，即可发送并进入思考；无需再次确认，也不显示常驻「点击即发送」提示。「深入解释」切换到深度模型；其余追问沿用上次成功回答的模式，取消或失败不会改变该模式。点「继续追问」打开本截图的完整对话记录，看山及其装扮头像居左、用户及通用头像居右，使用独立消息气泡；可输入问题后发送，也可在记录下方直接点「看不懂」「深入解释」「举个例子」，这会保留输入框里的草稿。回答会追加在同一窗口中，也可展开查看实际外发文本。追问次数不设应用上限，仍受服务额度和单次 4000 字符限制；长会话外发优先保留首轮确认文本与近期问答，本地历史始终完整。等待时可取消追问；关闭窗口后可从主窗口首页重新查看当前回答或等待状态，也可重新截图开始新会话。
6. **查看并搜索历史。** 在「截图历史」搜索提问、回答或已确认的识别文本，支持中文短词和连续句子。点「查看」打开原图，可切换到「原始像素」。点「问答」读取关联对话。可单条删除，或点搜索框右侧「全部删除」并确认，清除所有历史（包括当前搜索结果以外的记录），保留知识笔记。
7. **投喂并查看笔记。** 按住有问答的截图缩略图约 120 毫秒并拖动，拖放时图片改为带闪烁小星星的像素饼干，看山会兴奋地跳跃挥手；拖到看山身上松手即发送问答文字，不再弹出确认窗，原图留在本机。拖放中可按 Esc，或在看山外松手取消。成功生成至少展示 2 秒独立读书思考动画（`feeding_thinking.gif`，区别于普通问答的 `thinking.gif`，不再使用咀嚼动画），然后自动保存，无需确认。保存成功时看山说「我学会啦！」并播放约 1.8 秒学习成功庆祝动画。历史列表显示「已投喂 / 未投喂」，可以重复投喂相同对话，但复用已有笔记、不重复请求或创建笔记；有新问答或删除对应笔记时可重新生成。可从主窗口或右键菜单进入「知识笔记」，阅读或删除。左下角「退出看山」结束应用并释放全局快捷键。

截图、OCR 和历史可以在本地独立体验。首次启动时，主窗口内出现三步像素风新手教程，以金色高光标出实际入口：「截图问答」「历史与投喂」「装扮与互动」。高光不拦截真实控件，教程卡不遮挡实操页面；第一步可直接点「开始截图」或「试试截图」，选区结束或取消后自动回到原步骤；等待 OCR、审阅、回答或投喂期间仍可点击「下一步」「上一步」，无需完成任务。点「跳过」、在教程控件聚焦时按 Esc 或完成教程即收起。以后可从主窗口左下方「新手教程」随时重看；进行中的教程从原步骤继续。

## 本地数据

成功框选的原图以 PNG 保存在本地应用数据目录，保留 90 天。历史页从原图生成内存缩略图，OCR 失败时仍保留成功框选的原图。旧截图历史会自动升级。收到回答后，已确认的识别文本、意图、提问及回答按截图保存。删除截图或到期清理时，同步清除原图、关联问答及搜索索引。

用户主动生成的笔记保存生成结果、保存时间和查重元数据，单独保留，支持手动删除。原图、识别文本和原问答不会另存进笔记。有效投喂松手即主动发送必要的问答文本，不再弹出二次确认；过长对话按已确认的服务长度边界选取或截断。同一截图的同一段对话已有笔记时会提示，完成新追问后可再整理。删除原截图后仍可阅读已保存的笔记。

## 验证与进度

04.4–04.6 已验收；Phase 05 的 05.1–05.5 及经典装扮动画重制于 2026-12-02 获用户人工验收确认。像素装扮于 2026-12-03 补齐并校准、通过自动化与 Windows 原生 Qt 渲染验证，人工观感验收待确认；最新自动化回归的证据范围与限制见验收记录。 [04.4–04.6 联合验收记录](docs/reports/windows-desktop-experience.md) [Phase 05 验收记录](docs/reports/phase05-history-and-feeding.md) [Roadmap](ROADMAP.md)

## 开发与维护

### 服务端

按需同步服务端包。桌面客户端与 FastAPI 服务端通过 uv workspace 共用锁文件。知乎 Access Secret 只在服务端配置，正式接口权限和额度待核实。 [服务端启动与密钥配置](server/README.md)

```powershell
uv sync --locked --package kanshan-pet-server
```

体验 Phase 05 时可使用合成回答，无需知乎密钥。先在一个 PowerShell 启动本地替身。

```powershell
uv run --locked --all-packages uvicorn tests.server.phase05_demo:app --host 127.0.0.1 --port 8765
```

再另开一个 PowerShell，在仓库根目录启动客户端。

```powershell
$env:KNOWLEDGE_API_BASE_URL = 'http://127.0.0.1:8765'
uv run --locked python -m kanshan_pet
```

可截图「什么是条件概率？」并分别选择「简单解释」与「深入解释」，本地替身将返回短纯文本与结构化长回答，方便检查两种展示；也可直接提问「什么是条件概率？」，追问「什么是给定事件？」，搜索「条件概率」或「给定事件指已经知道发生的事件」。投喂后看到「已投喂」，重复投喂确认不会新增笔记；删除原截图，回到「知识笔记」应仍能阅读生成结果。

### 调整看山的回答语气

服务端固定人格与任务回答规则位于 [`server/kanshan_api/prompt.py`](server/kanshan_api/prompt.py) 的 `KANSHAN_SYSTEM_PROMPT`。简单问题优先请求模型用单段纯文本完整回答；需要代码、表格、步骤或较长解释时可使用 Markdown。简单解释还会追加 FAST_ANSWER_GUIDANCE（通常 60–100 个汉字、单段纯文本）；深入解释追加 DEEP_ANSWER_GUIDANCE。此规则不保证模型一定遵循，最终仍由客户端按实际回答分流。当前没有桌面端的人格设置入口；修改提示词后须重启服务端。启用简单/深入模式需更新并重启客户端与服务端，先更新后端；投喂仍走原有默认模型。保留各任务目标、已确认文本与 system 指令的分离，以及信息不足时说明限制、不编造事实或来源等约束。若需要改变问答 API、数据外发范围或消息结构，应先按 `AGENTS.md` 审查相应设计，不能仅靠改提示词处理。

修改后从仓库根目录运行聚焦检查，再**重启服务端进程**使新提示词生效；已运行的服务不会自动读取文件改动：

```powershell
uv run --locked --all-packages ruff check server/kanshan_api/prompt.py
uv run --locked --all-packages pytest -q tests/server/test_prompt.py tests/server/test_provider_zhihu_agent.py tests/server/test_answer_flow_integration.py
```

如修改了任务规则或事实边界，还应同步更新相关测试并运行完整回归。用少量合成问题对照修改前后的真实回答，检查角色语气、任务完成度和不编造情况；提示词测试通过只证明发送的消息符合契约，不能保证模型实际措辞。验收样本及当前未验证项见 [03.4 交付报告](docs/reports/change-personality.md)。

### 重置首次使用引导

平时重复体验只需打开主窗口 →「新手教程」，无需修改任何本地文件。开发时若需测试首次自动弹出，先退出客户端。在资源管理器地址栏粘贴 `%LOCALAPPDATA%\ZhihuKanshanPet\ZhihuKanshanPet`，找到 `first_time.ini`，将 `[first_time]` 节下的 `v1\completed=1` 改为 `v1\completed=0`，保存后重启。**只有主动完成或跳过教程（含教程控件聚焦时按 Esc）才写入完成标记**；文件缺失时直接启动即可体验首次引导。截图、模型回答、投喂、关闭主窗口或中途退出均不写入完成标记；已完成用户手动回看不重复写入。客户端只把值 `1` 视为已完成；不要改动截图历史文件。

要修改引导文案，编辑 `kanshan_pet/ui/first_time_guide.py` 中的 `_STEPS`，保存并重启客户端，从「新手教程」预览。高光目标由 `MainWindow.guide_targets()` 提供，跟随主窗口尺寸和控件位置；提示卡占用独立布局空间，遮罩只绘制、不接收鼠标和拖拽输入，不覆盖其他桌面应用，也不新增网络请求或素材依赖。

首次使用引导的实现和验收见 [首次使用引导交付报告](docs/reports/first-time-guide.md)。

### 对话气泡与互动反馈

真实拖拽松手时，角色在屏幕可用区外缘 48 Qt 逻辑像素内会贴边。有效点击和拖拽松手各有 30% 概率显示本地台词。互动、状态和反馈气泡每页最多四行，普通单页台词显示完约 3 秒后收起。短回答气泡最多十行，长回答卡支持滚动、选择和复制。 [边缘吸附与对话报告](docs/reports/pet-edge-dialogue.md) [回答展示报告](docs/reports/answer-display.md)

OCR 的默认审核阈值为 `0.98`，低分时保留文本并提示复查，空结果可以手动输入或重新截图。 [OCR 质量反馈报告](docs/reports/ocr-confidence-feedback.md)

### OCR 模型内存占用优化（已实现，待最终验收）

桌宠启动时不加载 OCR 模型。首次成功框选形成有效识别请求后启动独立 Worker，连续识别复用该进程；取消或失败的框选不启动 Worker。识别、取消响应排空且队列为空后开始空闲计时，到期有界退出，下次识别重新加载。退出桌宠时回收本应用创建的 Worker。

当前内部默认阈值为 5 分钟，尚未提供用户设置或公开配置；与 OCR 分数审核阈值 `0.98` 无关。Windows 原生 Qt 合成截图测试（临时 3 秒阈值）已验证进程复用与回收，活跃 Worker 私有内存约 614–617 MiB，回收后无 Worker。人工体验、正式 5 分钟等待及最终回归仍待确认。测试数据与限制见 [ADR 0003](docs/adr/0003-ocr-idle-lifecycle.md)。

### 调整贴边范围与扩展本地台词

贴边范围由 `kanshan_pet/ui/edge_snap.py` 中 `snap_to_outer_edge(..., threshold: int = 48)` 的默认参数控制，单位是 Qt **逻辑像素**。当前版本的 48 像素范围已由用户人工验收确认，`tests/test_edge_snap.py` 和 `tests/test_pet_window.py` 以 48/49 像素测试边界。`PetWindow` 调用该函数时没有另传阈值，因此改这一个默认值就会改变实际行为。将来调整数值后须同步更新阈值边界测试与本任务规格，运行聚焦及全量测试；还应针对新范围检查四边、角落、从边缘拖离，以及稍远处是否误吸附。

**修改或增加台词：**打开 [`kanshan_pet/ui/dialogue_lines.py`](kanshan_pet/ui/dialogue_lines.py)，在 `LINES` 中修改现有字符串，或按下列格式追加到对应元组：

```python
LINES = {
    "click": (
        "你好呀！",
        "今天有什么新发现？",
        "把历史截图拖给我，我就能学习新知识啦！",
    ),
    "drag_release": (
        "这个位置看起来不错。",
        "换个角度看世界！",
    ),
}
```

- `click` 为点击台词，`drag_release` 为拖拽松手台词。每条字符串后保留英文逗号，保存并重启桌宠即可生效，无需修改其他代码。
- 两类互动独立以 30% 概率触发洗牌池，轮内不重复、轮间不紧邻重复（至少两条不同台词）；空白与重复文本自动过滤。未触发或被任务气泡阻止时不消耗台词，切换装扮不重置进度。
- 当前点击池有 108 条台词（原 2 条及 6 类新增 106 条），拖拽池有 2 条；建议每条 10–35 字，尽量不超过 50 字。新增互动事件仍需另行接线和测试。

### 更换对话气泡外观

主窗口、审阅窗和气泡采用共享配色与控件样式。当前气泡由 `kanshan_pet/ui/dialogue_bubble.py` 的 `DialogueBubble.paintEvent()` 用 Qt 绘制，**没有可直接替换的气泡 PNG/GIF 文件或样式配置**。若只调整背景色、描边、圆角和尾巴形状，需修改该方法；文字与按钮的内边距在同一文件的 `__init__()` 中，宽高计算在 `show_message()` 中。修改时须保持透明窗口、尾巴能随上下左右方位变化、正文和“下一页/关闭”按钮不被遮挡、不同长度文本能分页且气泡留在屏幕可用区。若想用自制图片气泡，当前不能仅把图片放进文件夹替换，还需要另行实现随尺寸伸缩及四方尾巴的绘制方案，并补气泡定位、长文和退出测试。

### 替换和增加动画

当前角色包在 `kanshan_pet/assets/characters/kanshan/`，动画文件放在 `animations/`，配置见 `manifest.json`。03.5 已提供 `idle`、`clicked`、`dragging`、`reading`、`thinking`、`answering`、`error` 七种动作；人工验收已通过。04.1 定义的 v2 独立装扮包放在 `outfits/<outfit_id>/`，每包有自己的 `manifest.json` 和 `animations/`；用户已确认 04.1 人工验收通过，逐项实机记录未提供。04.2 应用内发现和会话内切换已获用户人工验收通过。Phase 05 投喂使用 `feeding_wait.gif`、`feeding_thinking.gif` 和 `feeding_celebrate.gif`；普通问答保留 `thinking.gif`，内置包已解除旧 `chewing.gif` 的引用。经典包的投喂补充素材配置在 `feeding.json`。格式、字段和同包回退见 [装扮包格式](docs/design/OUTFIT-PACK.md) 与 [动画状态](docs/design/ANIMATION-STATES.md)，验收证据边界见 [04.1 交付报告](docs/reports/outfit-pack-format.md) 和 [04.2 交付报告](docs/reports/outfit-switching.md)。

- **替换现有动画**：用新的透明 GIF 替换同名文件，或修改对应 `file` 文件名。按 GIF 原画布像素更新 `source_box: [x, y, width, height]`，确保覆盖所有帧；`clicked`、`answering`、`error` 等一次性动作还要设置足够播放完整动作的 `max_duration_ms`。重启桌宠查看效果。
- **增加同一动作的动画**：把新 GIF 放进当前装扮的 `animations/`，在 `manifest.json` 的 `variants` 中按现有动画条目格式登记到对应动作名下；待机变体通过“待机设置”固定选择，点击变体由洗牌随机池抽取，轮内不重复、轮间避免连续重复。变体的 `repeat` 须与原动作一致。定时待机小动作可登记在 `idle_actions`，并设置正整数固定等待 `idle_action_interval_ms`（经典、像素两套均为 10000 毫秒）。正常点击、拖拽可立即打断待机小动作；功能动画优先，不被普通互动覆盖。
- **增加全新动作或更换互动逻辑**：仅添加 GIF 不会产生新触发事件。状态名契约在 `kanshan_pet/domain/outfit.py`；任务动作映射在 `kanshan_pet/domain/animation_state.py`，点击、拖拽由 `kanshan_pet/ui/pet_window.py` 的事件方法触发，并须补测试。新增业务阶段先按架构流程审查。

**切换装扮：**在 `kanshan_pet/assets/characters/kanshan/outfits/<outfit_id>/` 放入符合 [装扮包格式](docs/design/OUTFIT-PACK.md) 的 `manifest.json` 和 GIF 后，打开主窗口「桌宠装扮」选择。列表标出当前项，无效包可悬停查看原因。成功切换时保存活动装扮，并将待机选择重置为基础待机。当前提供「经典看山」（20 个 GIF：1 个基础待机、4 个随机待机、7 个点击互动、1 个拖拽和 7 个功能状态，含 6 段用户提供的官方动态素材）及「像素看山」（20 个已校准的同名 GIF，画布为 320×320；沿用经典包调度逻辑）。旧雾紫、黄衣、测试装扮已退役。素材与完整触发逻辑见 [动画状态](docs/design/ANIMATION-STATES.md)。正式分发前需核查角色授权。既有切换验证见 [装扮切换报告](docs/reports/outfit-switching.md)。

**更新像素看山素材：**在 `kanshan_pet/assets/characters/kanshan/outfits/pixel/animations/` 中替换对应 GIF，保留文件名；完整清单见 [动画状态](docs/design/ANIMATION-STATES.md)。更换后执行 `uv run --locked python -m kanshan_pet.refresh_animation_assets --outfit pixel` 校准，再重启应用检查效果。任何占位素材仍为空时不能启用该装扮；不需要重新编写交互逻辑。

圣诞围巾看山（`pixel-christmas`）和打工看山（`pixel-office`）也各有 20 个已校准的同名 GIF，对应动作的显示尺寸与像素看山对齐。更新这两套素材后，用上述命令将 `--outfit pixel` 换成对应目录名；不要直接把有透明留白的整张 GIF 画布当作裁剪框。

**新增装扮简明步骤（以 `winter` 为例）：**

1. 新建 `kanshan_pet/assets/characters/kanshan/outfits/winter/`，放入 `manifest.json` 和 `animations/` 文件夹。可复制一套有效的 v2 装扮；若从根目录经典包复制，需将清单的 `schema_version` 改为 `2`，并增加 `display_name`（例如“冬日看山”）。`display_size` 保持与经典包一致。
2. 将这套装扮的 GIF 放进自己的 `animations/`。至少提供 `idle`（待机）、`clicked`（点击）、`dragging`（拖拽）三种动画，并在清单的 `animations` 中登记；复制清单后，保留的每条素材引用都必须有对应文件。
3. 修改各动画的 `file` 和 `source_box: [x, y, width, height]`，后者按 GIF 实际画布像素填写。额外待机动画登记到 `variants.idle`，自动播放的一次性小动作登记到 `idle_actions`；完整字段示例见 [装扮包格式](docs/design/OUTFIT-PACK.md)。
4. 打开主窗口 →「桌宠装扮」→「冬日看山」；再进入“待机设置”选择该包的待机变体。若装扮不可选，悬停查看无效原因。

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

**待机与偏好（04.3，已通过人工验收）：**在主窗口打开「待机设置」，可选择当前装扮的基础待机及清单中登记的待机变体，并开关自动待机小动作；当前选项会标明。正式经典和像素装扮各有 4 个一次性待机小动作，开启后基础待机满 10 秒随机播放一个，播完回到待机重新计时；每轮不重复，功能状态和用户互动可打断待机小动作。偏好写在 Qt `AppLocalDataLocation/preferences.json`（Windows 为当前用户的本地应用数据目录），包含格式版本、活动装扮、待机序号和小动作开关。配置损坏或引用失效时启动回退并提示；损坏文件只在用户主动修改后备份为同目录的 `.corrupt-*` 文件，才尝试保存新配置。保存失败时本次会话仍生效，但重启可能不保留。验证记录见 [04.3 交付报告](docs/reports/pet-preferences.md)。

点击“待机小动作”后，设置页会立即显示“已开启”或“已关闭”。如果显示“当前装扮没有待机小动作”，仍可保存开关偏好。要观察自动播放，请切换到配置了 `idle_actions` 的装扮，开启后等待清单设置的最短间隔至其两倍之间的随机时长。

改动后运行 `uv run --locked pytest -q tests/test_pet_animations.py tests/test_pet_window.py tests/test_task_feedback.py`，再在 Windows 桌面检查动作、透明区域、点击拖拽和退出。更多实现与验收边界见 [03.5 交付记录](docs/reports/task-feedback.md)。

### 测试

```powershell
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pytest -q
uv run --locked --all-packages pytest -q
```

最后一条命令包含服务端测试。修改依赖后另跑 `uv lock --check` 和 `uv sync --locked`。界面自动化使用 Qt offscreen 平台，Windows 原生窗口的结果记录在 [联合验收记录](docs/reports/windows-desktop-experience.md)。

## 项目文档

- [协作与工程约束](AGENTS.md)
- [项目背景](CONTEXT.md)
- [阶段路线图](ROADMAP.md)
- [文档索引](docs/INDEX.md)
- [架构与已有契约](docs/ARCHITECTURE.md)
- [服务端运行与问答排查](server/README.md)

## 目录速查

- `kanshan_pet/` 包含桌宠窗口、主窗口、截图、OCR 和本地历史。客户端入口为 `kanshan_pet/__main__.py`，`kanshan_pet/ui/windows_hotkey.py` 管理 Windows 全局键。
- `server/kanshan_api/` 包含 FastAPI 服务、问答契约和供应商适配器。
- `tests/` 包含客户端和服务端 pytest 测试。
- `docs/` 包含架构、设计和验收记录。
- `pyproject.toml` 与 `server/pyproject.toml` 声明各自依赖，`uv.lock` 锁定解析结果。

完整目录职责见 [架构文档](docs/ARCHITECTURE.md)。

替换各装扮 GIF 后，运行 `uv run --locked python -m kanshan_pet.refresh_animation_assets` 自动校准全部素材的裁剪框、一次性动作播放上限并输出帧数和时长（不修改 GIF 原文件），然后重启桌宠。可添加 `--outfit pixel` 或 `--outfit classic` 只校准指定装扮；尚有空 GIF 的模板会被跳过。旧的 `refresh_feeding_assets` 命令仍可仅校准投喂素材。
