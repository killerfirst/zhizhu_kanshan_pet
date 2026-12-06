# 开发与维护指南

本文面向开发者与素材维护者。源码启动与产品概览见 [README](../README.md)，工程边界见 [AGENTS.md](../AGENTS.md)，进度与验收状态以 [Roadmap](../ROADMAP.md) 为准。除特别说明外，命令均在仓库根目录执行。

## 服务端

按需同步服务端包。桌面客户端与 FastAPI 服务端通过 uv workspace 共用锁文件。知乎 Access Secret 只在服务端配置；真实模型能力及额度以授权和实际验收为准。 [服务端启动与密钥配置](../server/README.md)

```powershell
uv sync --locked --package kanshan-pet-server
```

### 无密钥演示

体验问答与投喂时可使用合成回答，无需知乎密钥。先在一个 PowerShell 启动本地替身。

```powershell
uv run --locked --all-packages uvicorn tests.server.phase05_demo:app --host 127.0.0.1 --port 8765
```

再另开一个 PowerShell，在仓库根目录启动客户端。

```powershell
$env:KNOWLEDGE_API_BASE_URL = 'http://127.0.0.1:8765'
uv run --locked python -m kanshan_pet
```

可截图「什么是条件概率？」并分别选择「简单解释」与「深入解释」，本地替身将返回短纯文本与结构化长回答，方便检查两种展示；也可直接提问「什么是条件概率？」，追问「什么是给定事件？」，搜索「条件概率」或「给定事件指已经知道发生的事件」。投喂后看到「已投喂」，重复投喂确认不会新增笔记；删除原截图，回到「知识书架」点击对应书籍应仍能阅读生成结果。

验证 06.2a 时，在条件概率回答气泡或长回答卡内按住饼干拖给桌宠，等待笔记保存；首页与笔记页的成长总数应增加。再截图「什么是贝叶斯公式？」，在审阅页查看条件概率推荐、勾选引用并查看外发文本，确认后替身将返回联系条件概率的合成解释。取消勾选、删除笔记、重复投喂和无相关记忆均应正常处理。该替身仅用于合成演示，不访问真实知乎服务；推荐结果基于本机笔记，演示会写入实际运行的本地数据目录。

验证 06.2b 时，可运行独立 Windows 原生书架演示（隔离合成 SQLite，不使用个人数据或真实知乎服务）：

```powershell
$env:QT_QPA_PLATFORM = 'windows'
uv run --locked python -m tests.windows_knowledge_bookshelf_smoke .scratch/bookshelf-demo
```

脚本自动启动实际桌宠主窗口，依次生成空书架、新书、收藏、悬停、阅读、大小窗口及大量书籍的截图，然后退出。交互式验收仍通过正常客户端与上面的无密钥演示或已配置后端进行。详见 [书架交付记录](reports/phase06-knowledge-bookshelf.md)。

## 调整看山的回答语气

服务端固定人格与任务回答规则位于 [`server/kanshan_api/prompt.py`](../server/kanshan_api/prompt.py) 的 `KANSHAN_SYSTEM_PROMPT`。简单问题优先请求模型用单段纯文本完整回答；需要代码、表格、步骤或较长解释时可使用 Markdown。简单解释还会追加 FAST_ANSWER_GUIDANCE（通常 60–100 个汉字、单段纯文本）；深入解释追加 DEEP_ANSWER_GUIDANCE。此规则不保证模型一定遵循，最终仍由客户端按实际回答分流。当前没有桌面端的人格设置入口；修改提示词后须重启服务端。启用简单/深入模式需更新并重启客户端与服务端，先更新后端；投喂仍走原有默认模型。保留各任务目标、已确认文本与 system 指令的分离，以及信息不足时说明限制、不编造事实或来源等约束。若需要改变问答 API、数据外发范围或消息结构，应先按 `AGENTS.md` 审查相应设计，不能仅靠改提示词处理。

修改后从仓库根目录运行聚焦检查，再**重启服务端进程**使新提示词生效；已运行的服务不会自动读取文件改动：

```powershell
uv run --locked --all-packages ruff check server/kanshan_api/prompt.py
uv run --locked --all-packages pytest -q tests/server/test_prompt.py tests/server/test_provider_zhihu_agent.py tests/server/test_answer_flow_integration.py
```

如修改了任务规则或事实边界，还应同步更新相关测试并运行完整回归。用少量合成问题对照修改前后的真实回答，检查角色语气、任务完成度和不编造情况；提示词测试通过只证明发送的消息符合契约，不能保证模型实际措辞。验收样本及当前未验证项见 [03.4 交付报告](reports/change-personality.md)。

## 重置首次使用引导

平时重复体验只需打开主窗口 →「新手教程」，无需修改任何本地文件。开发时若需测试首次自动弹出，先退出客户端。在资源管理器地址栏粘贴 `%LOCALAPPDATA%\ZhihuKanshanPet\ZhihuKanshanPet`，找到 `first_time.ini`，将 `[first_time]` 节下的 `v1\completed=1` 改为 `v1\completed=0`，保存后重启。**只有主动完成或跳过教程（含教程控件聚焦时按 Esc）才写入完成标记**；文件缺失时直接启动即可体验首次引导。截图、模型回答、投喂、关闭主窗口或中途退出均不写入完成标记；已完成用户手动回看不重复写入。客户端只把值 `1` 视为已完成；不要改动截图历史文件。

要修改引导文案，编辑 `kanshan_pet/ui/first_time_guide.py` 中的 `_STEPS`，保存并重启客户端，从「新手教程」预览。高光目标由 `MainWindow.guide_targets()` 提供，跟随主窗口尺寸和控件位置；提示卡占用独立布局空间，遮罩只绘制、不接收鼠标和拖拽输入，不覆盖其他桌面应用，也不新增网络请求或素材依赖。

首次使用引导的实现和验收见 [首次使用引导交付报告](reports/first-time-guide.md)。

## 对话气泡与互动反馈

真实拖拽松手时，角色在屏幕可用区外缘 48 Qt 逻辑像素内会贴边。有效点击和拖拽松手各有 30% 概率显示本地台词。互动、状态和反馈气泡每页最多四行，普通单页台词显示完约 3 秒后收起。短回答气泡最多十行，长回答卡支持滚动、选择和复制。 [边缘吸附与对话报告](reports/pet-edge-dialogue.md) [回答展示报告](reports/answer-display.md)

OCR 的默认审核阈值为 `0.98`，低分时保留文本并提示复查，空结果可以手动输入或重新截图。 [OCR 质量反馈报告](reports/ocr-confidence-feedback.md)

## OCR 模型内存占用优化（已实现，待最终验收）

桌宠首次有效识别时才加载独立 OCR Worker，连续识别复用，空闲到期后退出；内部默认空闲阈值为 5 分钟，与 OCR 分数审核阈值无关。实现、性能实测、回收与待最终验收的限制见 [ADR 0003](adr/0003-ocr-idle-lifecycle.md)。

## 调整贴边范围与扩展本地台词

贴边范围由 `kanshan_pet/ui/edge_snap.py` 中 `snap_to_outer_edge(..., threshold: int = 48)` 的默认参数控制，单位是 Qt **逻辑像素**。当前版本的 48 像素范围已由用户人工验收确认，`tests/test_edge_snap.py` 和 `tests/test_pet_window.py` 以 48/49 像素测试边界。`PetWindow` 调用该函数时没有另传阈值，因此改这一个默认值就会改变实际行为。将来调整数值后须同步更新阈值边界测试与本任务规格，运行聚焦及全量测试；还应针对新范围检查四边、角落、从边缘拖离，以及稍远处是否误吸附。

**修改或增加台词：**打开 [`kanshan_pet/ui/dialogue_lines.py`](../kanshan_pet/ui/dialogue_lines.py)，在 `LINES` 中修改现有字符串，或按下列格式追加到对应元组：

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

## 更换对话气泡外观

主窗口、审阅窗和气泡采用共享配色与控件样式。当前气泡由 `kanshan_pet/ui/dialogue_bubble.py` 的 `DialogueBubble.paintEvent()` 用 Qt 绘制，**没有可直接替换的气泡 PNG/GIF 文件或样式配置**。若只调整背景色、描边、圆角和尾巴形状，需修改该方法；文字与按钮的内边距在同一文件的 `__init__()` 中，宽高计算在 `show_message()` 中。修改时须保持透明窗口、尾巴能随上下左右方位变化、正文和“下一页/关闭”按钮不被遮挡、不同长度文本能分页且气泡留在屏幕可用区。若想用自制图片气泡，当前不能仅把图片放进文件夹替换，还需要另行实现随尺寸伸缩及四方尾巴的绘制方案，并补气泡定位、长文和退出测试。

## 装扮维护与本地偏好

素材新增、替换、校准及切换请参考 [装扮包格式](design/OUTFIT-PACK.md) 和 [动画状态](design/ANIMATION-STATES.md)。

**待机与偏好（04.3 基础功能已通过人工验收）：**在主窗口打开「待机设置」，可选择当前装扮的基础待机及清单中登记的待机变体，并开关自动待机小动作；当前选项会标明。当前四套内置装扮各有 4 个一次性待机小动作，开启后基础待机满 10 秒随机播放一个，播完回到待机重新计时；每轮不重复，功能状态和用户互动可打断待机小动作。偏好写在 Qt `AppLocalDataLocation/preferences.json`（Windows 为当前用户的本地应用数据目录），包含格式版本、活动装扮、待机序号和小动作开关。配置损坏或引用失效时启动回退并提示；损坏文件只在用户主动修改后备份为同目录的 `.corrupt-*` 文件，才尝试保存新配置。保存失败时本次会话仍生效，但重启可能不保留。验证记录见 [04.3 交付报告](reports/pet-preferences.md)。

点击“待机小动作”后，设置页会立即显示“已开启”或“已关闭”。如果显示“当前装扮没有待机小动作”，仍可保存开关偏好。要观察自动播放，请切换到配置了 `idle_actions` 的装扮，开启后等待清单设置的固定等待时间（当前为 10 秒）。

素材与动画的验证命令见 [装扮包维护](design/OUTFIT-PACK.md#手动维护扩展与验收)。

## 测试

```powershell
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pytest -q
uv run --locked --all-packages pytest -q
```

最后一条命令包含服务端测试。修改依赖后另跑 `uv lock --check` 和 `uv sync --locked`。界面自动化使用 Qt offscreen 平台，Windows 原生窗口的结果记录在 [联合验收记录](reports/windows-desktop-experience.md)。
