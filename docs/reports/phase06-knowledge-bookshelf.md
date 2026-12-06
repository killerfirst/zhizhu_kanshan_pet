# Phase 06.2b — 看山的知识书架

日期：2026-12-06。**实现完成，Windows 原生 Qt 与聚焦回归已验证，待用户人工验收。**

## 界面实录

以下均由实际 Windows PySide6 客户端窗口抓取，使用隔离的 SQLite 合成笔记，不含个人截图、真实问答或服务密钥；不是设计稿。原生窗口正常关闭并收到应用关闭完成信号。

### 像素书架（15 本）

![宽窗口的知识书架](assets/knowledge-bookshelf/07-wide.png)

### 从空书架到第一次学习

![空书架](assets/knowledge-bookshelf/01-empty.png)

![第一本实际保存的笔记及新书高亮](assets/knowledge-bookshelf/02-new-book.png)

### 悬停、阅读和不同窗口尺寸

![多本书籍和悬停高亮](assets/knowledge-bookshelf/04-hover.png)

![笔记正文阅读界面](assets/knowledge-bookshelf/05-reading.png)

![紧凑窗口，Qt DPR 2.0](assets/knowledge-bookshelf/09-compact-dpi200.png)

### 大量书籍滚动（80 本）

![滚动到书架末尾](assets/knowledge-bookshelf/08-many-books.png)

其他截图：[默认窗口 15 本](assets/knowledge-bookshelf/03-collection.png)、[紧凑窗口 DPR 1.25](assets/knowledge-bookshelf/06-compact.png)。

## 设计与实现

- 以温暖米色、木色层板、金色反馈延续现有桌面主题；每条真实记录是一册独立像素书，书板与封面为 Qt 原生自绘的原创直角、阶梯描边几何。稳定 ID 派生六种色系、四种厚度、四种高度及三类封面装饰。同一 ID 的外观不随重新打开而变化，不表示稀有度或等级。
- `KnowledgeBookshelf` 是虚拟化 Qt 模型视图，按视口自动换行、连续滚动；书下显示省略标题，悬停抬升、提示完整标题，点击/Enter 打开只读正文。阅读页保留日期、删除确认、返回及完整笔记文本（不解释为 HTML）。
- 延续 `KnowledgeGrowth`、`KnowledgeNotesPage`、原异步历史和投喂成功信号。只在实际笔记保存后按成功读取的 ID 差集展示 1.8 秒轻量星光和抬升；非可见状态暂停展示，返回书架时播放待展示的新书高亮。重复投喂走原有查重，删除成功同步首页与书架计数；读取失败保留上次成功数据并提示重试，删除失败不移除书。
- 使用 Product Design 构思与视觉审查流程；当前没有 PixelFF 可用入口，未引入外部图像或动画许可证、生成素材，也未为此增加生产依赖、持久字段、模型调用或网络接口。

## 实际验证

| 项目 | 实测结果 |
| --- | --- |
| 原生 Windows Qt 聚焦自动化 | 20 passed：书架、知识成长、Phase 05 投喂，包含合成学习闭环、复用笔记、异步迟到结果、读取/删除失败、完整标题提示、鼠标/Enter、回忆、1,200 本滚动与最末书籍阅读 |
| 历史持久化与历史控制器 | 分批 6 + 3 passed |
| 主窗口、宠物菜单、宠物窗口、首次教程、任务反馈 | 95 passed |
| 框选、截图服务、提问流程、控制器 | 28 passed |
| 审阅及提问界面、历史 UI、装扮、回答卡、对话气泡 | 45 passed |
| 静态检查 | Ruff check 全仓通过；Ruff format --check 142 个文件已格式化 |
| Windows 原生窗口截图 | 实际 Qt DPR 1.25 与 2.0 两次运行均通过（每次 80 本）；默认、紧凑及宽窗口自动换列。125% 默认抓图 975×571 px，宽窗口 1288×800 px，200% 紧凑窗口 1180×1090 px |

总计 197 个相关用例分批通过（20 项 Windows 原生、177 项相邻回归）。此前将所有选中模块一次运行时，在 28 项后发生 Qt/Python native abort；相同相邻模块分批复跑均通过，未定位该组合进程异常的根因，不视为全量或单进程回归通过。当前环境此前已发现 HTTP 环回测试阻塞，本次不消耗真实知乎额度，也不重复完整网络回归。物理多显示器切换、系统实际不同缩放设置和正常后端真实问答仍留待 06.3 / 人工验收；DPR 2.0 通过 Qt 缩放因子模拟，非两台物理显示器。

验证命令（仓库根目录，本次 uv 使用锁定的已同步环境，并加 `--offline --no-sync` 避免网络同步）：

```powershell
$env:QT_QPA_PLATFORM = 'windows'
uv run --locked --offline --no-sync pytest -q tests/test_knowledge_bookshelf.py tests/test_knowledge_growth.py tests/test_phase05_feeding.py
$env:QT_SCALE_FACTOR = '1'
uv run --locked --offline --no-sync python -m tests.windows_knowledge_bookshelf_smoke .scratch/shelf-final-125
$env:QT_SCALE_FACTOR = '1.6'
uv run --locked --offline --no-sync python -m tests.windows_knowledge_bookshelf_smoke .scratch/shelf-final-200
Remove-Item Env:QT_SCALE_FACTOR -ErrorAction SilentlyContinue
Remove-Item Env:QT_QPA_PLATFORM -ErrorAction SilentlyContinue
uv run --locked --offline --no-sync ruff check .
uv run --locked --offline --no-sync ruff format --check .
```

本机基础 DPI 为 125%；其他系统的 200% 预览需要相应调整 QT_SCALE_FACTOR。截图库烟测通过真实 HistoryController 保存合成记录，再通知 UI 刷新；真实投喂状态机、笔记保存和回流已由上述自动化学习故事覆盖。烟测脚本仅用于在隔离数据中截图，不是正式 UI 的数据来源。

## 用户人工验收

正常启动：

```powershell
cd E:\projects\zhihu_kanshan_pet
uv run --locked python -m kanshan_pet
```

需要问答和新笔记时，使用已配置的本地知识服务或 [无密钥演示](../DEVELOPMENT.md#无密钥演示)。不要为验收而删除已有正式数据；如需空书架或大量藏书，使用上述隔离烟测截图库。

1. 打开主窗口「知识书架」，也可从首页「查看书架」及桌宠快捷菜单进入；核对真实笔记数量、今日新增和最近主题。
2. 悬停长标题书籍，点击阅读正文和学习时间；返回，点击「回忆一条」，再次返回书架，确认不影响主菜单。
3. 截图一个新问题并确认，得到回答后拖动饼干给看山。记录书架数量，待保存成功后打开书架，新书应高亮且统计增加一；再次投喂同一内容，不应增加书籍。
4. 截图相关问题，在审阅页勾选此前笔记，核对外发预览并确认提问；回流无需操作书架，也不增加额外模型请求。
5. 选中测试笔记，点击删除、取消一次，再确认删除；核对书架和首页计数同步，仅删除所选笔记。
6. 拖动主窗口调整大小，缩窄后书籍换行、纵向滚动；宽窗口显示更多列；放大系统 DPI 检查中文和像素边缘。
7. 核对截图取消、确认提问、切换装扮、正常退出等既验收交互。读取、删除失败由故障注入自动化覆盖，不要求人为损坏数据库。

未经用户确认，不勾选 Roadmap 06.2b，也不将本次验证视为 06.3 完整 Windows 端到端验收。
