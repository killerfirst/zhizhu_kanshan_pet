# 逻辑动画状态（Phase 04.1）

| 状态 | 用途 | 是否必选 | `repeat` |
|---|---|---|---|
| `idle` | 当前装扮待机与可选状态回退 | 是 | `true` |
| `clicked` | 点击反馈 | 是 | `false` |
| `dragging` | 拖拽期间 | 是 | `true` |
| `reading` | 本地识别及审阅 | 否 | `true` |
| `thinking` | 用户确认后的问答等待 | 否 | `true` |
| `answering` | 当前回答到达的有限反馈 | 否 | `false` |
| `error` | 任务失败的有限反馈 | 否 | `false` |
| `feeding_wait` | 后续投喂张嘴等待素材 | 否，v2 | `true` |
| `chewing` | 后续投喂咀嚼素材 | 否，v2 | `false` |

现有问答任务到动画的映射仍由 `domain/animation_state.py` 管理；`feeding_wait/chewing` 仅作为素材名，04.1 没有触发事件或新增 `TaskState`。`clicked/answering/error/chewing` 等一次性状态必须提供正的 `max_duration_ms`。缺少可选状态时只回退**当前装扮**的 `idle`，不跨装扮取图。详见 [装扮包格式](OUTFIT-PACK.md)。
