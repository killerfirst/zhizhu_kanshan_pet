# 逻辑动画状态与互动调度

## 经典装扮：20 个 GIF

三类素材在同一个装扮目录内独立组织。像素看山使用完全相同的文件名和状态契约。2026-12-02 用户确认本轮经典动画及装扮列表人工验收通过；像素包仍为空素材模板。验证范围见 [Phase 05 交付与验收记录](../reports/phase05-history-and-feeding.md)。

| 分类 | GIF | 经典素材时长 | 播放方式 |
|---|---|---:|---|
| 基础待机 | `idle.gif` | 5 s | 循环 |
| 随机待机 | `idle_computer.gif`（电脑） | 6 s | 一次 |
| 随机待机 | `idle_dribble.gif`（运球） | 4 s | 一次 |
| 随机待机 | `idle_sleep.gif`（瞌睡） | 5 s | 一次 |
| 随机待机 | `idle_sway.gif`（晃悠） | 3 s | 一次 |
| 点击互动 | `clicked.gif`（点击反馈） | 0.64 s | 一次 |
| 点击互动 | `clicked_greet.gif`（打招呼） | 4 s | 一次 |
| 点击互动 | `clicked_heart.gif`（爱心） | 1.5 s | 一次 |
| 点击互动 | `clicked_nod.gif`（点头） | 0.96 s | 一次 |
| 点击互动 | `clicked_shy.gif`（害羞） | 1.5 s | 一次 |
| 点击互动 | `clicked_spin.gif`（转身） | 1.5 s | 一次 |
| 点击互动 | `clicked_stretch.gif`（伸展） | 1.5 s | 一次 |
| 拖拽互动 | `dragging.gif` | 0.96 s | 循环 |
| 功能 | `reading.gif`（OCR/审阅） | 2.4 s | 循环 |
| 功能 | `thinking.gif`（问答） | 1.56 s | 循环 |
| 功能 | `answering.gif`（回答完成） | 1.92 s | 一次 |
| 功能 | `error.gif`（失败） | 2.04 s | 一次 |
| 功能 | `feeding_wait.gif`（期待投喂） | 1.2 s | 循环 |
| 功能 | `feeding_thinking.gif`（阅读知识） | 2.04 s | 循环 |
| 功能 | `feeding_celebrate.gif`（学会知识） | 1.8 s | 一次 |

## 调度规则

- 优先级：功能状态 > 用户拖拽/点击 > 随机待机 > 基础待机。截图开始时立即取消装饰动作；真正的 OCR、问答、投喂过程及其一次性结果反馈不被点击或拖拽动画覆盖，桌宠仍可移动。终态反馈结束后恢复普通互动。
- 点击池与待机小动作池各自采用洗牌随机：一轮内每个动作只抽到一次，跨轮避免紧邻重复。连续点击可替换当前点击动画，不排队；点击、拖拽或业务状态可立即打断待机小动作。
- 每次进入基础待机后，随机等待 25–50 秒再播放一个待机小动作，结束后回到基础待机重新计时。正在问答、投喂或拖拽时不调度，问答完成/失败/取消后可重新调度；待机设置可关闭随机小动作。
- 独立 GIF 保留原帧率和时长，一次性动作即使文件自身声明无限循环也仅播一轮，播放上限按素材时长设置并留出调度余量，投喂庆祝仍以 1.8 秒为准。

## 状态契约

| 状态 | 用途 | 是否必选 | `repeat` |
|---|---|---|---|
| `idle` | 当前装扮待机与可选状态回退 | 是 | `true` |
| `clicked` | 点击反馈 | 是 | `false` |
| `dragging` | 拖拽期间 | 是 | `true` |
| `reading` | 本地识别及审阅 | 否 | `true` |
| `thinking` | 用户确认后的问答等待 | 否 | `true` |
| `answering` | 当前回答到达的有限反馈 | 否 | `false` |
| `error` | 任务失败的有限反馈 | 否 | `false` |
| `feeding_wait` | 拖动历史缩略图时无嘴巴跳跃挥手等待 | 否，v2 或经典内置素材 | `true` |
| `feeding_thinking` | 投喂后整理、吸收知识；与普通问答 `thinking` 独立 | 否，v2 或经典内置素材 | `true` |
| `feeding_celebrate` | 笔记保存成功或复用已有笔记后的开心庆祝（约 1.8 秒） | 否，v2 或经典内置素材 | `false` |
| `chewing` | 已停用，仅兼容旧装扮清单；内置包不再引用，可删除旧 GIF | 否 | `false` |

问答任务由 `domain/animation_state.py` 映射。Phase 05 的投喂动作由桌宠窗口根据拖放及保存状态播放：`feeding_wait.gif` → 有效松手后循环 `feeding_thinking.gif` → 成功保存或复用触发 `feeding_celebrate.gif`，再回到待机。成功生成路径从发送开始至少思考 2000 ms；错误、取消即时退出。经典包使用随应用附带的 `feeding.json` 补充素材。一次性状态必须提供正的 `max_duration_ms`。缺少可选状态配置时使用同装扮的 `idle`；投喂思考优先回退到同装扮的 `thinking`，庆祝优先回退到同装扮的 `answering`。详见 [装扮包格式](OUTFIT-PACK.md)。
