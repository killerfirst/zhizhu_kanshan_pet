# 装扮包格式（Phase 04.1）

> 状态：装扮包格式、应用内发现与切换、本地偏好和投喂动画均已实现；各阶段验收边界见 [Roadmap](../../ROADMAP.md)。

## 目录与版本

现有 `kanshan_pet/assets/characters/kanshan/manifest.json` 是 v1 `classic` 包；原有 GIF 不迁移。v2 装扮放在同角色的 `outfits/<outfit_id>/`：

```text
assets/characters/kanshan/
  manifest.json                 # v1 classic
  animations/*.gif
  outfits/winter/
    manifest.json               # v2
    animations/*.gif
```

`outfit_id` 取目录名，必须以小写 ASCII 字母或数字开头，其后可用小写字母、数字、`_`、`-`；`classic` 保留给根包。v2 不要求 `character.json` 或 `outfit.json`。单包加载器读取指定 manifest；应用层 `OutfitCatalogLoader` 会发现包含 manifest 的装扮目录并逐个校验。

## v2 manifest

以下示例展示最小三核心状态；GIF 必须真实放入示例目录。四个任务状态与可选投喂素材状态按需加入 `animations`（`feeding_wait`、`feeding_thinking`、`feeding_celebrate`；旧 `chewing` 仍兼容但内置包已移除引用）。

```json
{
  "schema_version": 2,
  "display_name": "冬装",
  "display_size": 128,
  "animations": {
    "idle": {"file": "idle.gif", "repeat": true, "source_box": [0, 0, 128, 128]},
    "clicked": {"file": "clicked.gif", "repeat": false, "source_box": [0, 0, 128, 128], "max_duration_ms": 1600},
    "dragging": {"file": "dragging.gif", "repeat": true, "source_box": [0, 0, 128, 128]}
  },
  "variants": {},
  "idle_actions": [],
  "idle_action_interval_ms": 0
}
```

| 字段 | 规则 |
|---|---|
| `schema_version` | 整数 `2`；旧根包整数 `1`。其他版本拒绝。 |
| `display_name` | v2 必填非空字符串，首尾空白去除；v1 缺省为“经典看山”。 |
| `display_size` | 整数 32–512，表示 Qt 窗口逻辑像素边长；同一角色各装扮必须一致。加载时用 `expected_display_size` 与根包值比较。 |
| `animations` | 名称到动画项的映射。`idle/clicked/dragging` 必填；其余见 [状态表](ANIMATION-STATES.md)。未知名称拒绝。 |
| 动画项 `file` | 仅 GIF 文件名，位于本包 `animations/`；不得是绝对路径、父目录路径或通过链接逃出该目录。文件须存在且 Qt 能解码。 |
| 动画项 `source_box` | `[x, y, width, height]` 四个整数；非负坐标、正宽高，且完全位于 GIF 画布内。不同 GIF 画布可不同。 |
| 动画项 `repeat` | 布尔值。等待/持续状态为 `true`，一次性状态为 `false`；具体见状态表。 |
| 动画项 `max_duration_ms` | 非负整数；`repeat=false` 时必须为正，作为一次性动作的有界播放时长。 |
| `variants` | 可选映射：已有状态名到动画项列表。变体与主状态 `repeat` 相同，路径/裁剪/时长规则相同。 |
| `idle_actions`、`idle_action_interval_ms` | 可选一次性待机小动作列表及非负整数固定等待时间（毫秒）；列表非空时间隔必须为正。基础待机达到该时间后随机抽取一个动作，所有动作 `repeat=false`。经典、像素均配置为 10000。 |

v2 当前没有 `preview` 字段，也没有活动包索引或安装元数据。后续若要加入，应先审查格式兼容影响。

## 加载、回退与错误

`load_catalog(manifest, expected_display_size=128)` 返回 `CharacterCatalog`，包含 `outfit_id`、`display_name`、尺寸与已校验动画。`resolve_animation(catalog, state)` 只访问传入的 catalog：核心状态直接取得；缺少可选状态时返回该包 `idle`；未知状态抛 `ValueError`。任何清单字段、必选动画、路径、GIF 或裁剪框无效时，整包加载失败并给出原因，不返回半套。播放开始后素材被删除/破坏时，现有 `PetWindow` 失败路径尝试同包 `idle`，该待机也不可用时显示原有占位角色。

当前 v1 的三个核心、四个任务状态和已有 `variants/idle_actions` 保持原有含义。04.1 不改变当前活动装扮、不触发投喂，也不更改问答或历史数据。

## 素材替换与像素装扮

经典装扮现有 20 个 GIF（完整文件名与调度见 [动画状态](ANIMATION-STATES.md)）。`outfits/pixel/` 的 20 个同名 GIF 与 v2 清单已于 2026-12-03 完成校准，可正常切换「像素看山」；若将来替换素材导致文件缺失、为空或无法有效解码，装扮将不可用；不含清单的目录不视为装扮。

后续替换对应 GIF 后，在项目根目录运行：

```powershell
uv run --locked python -m kanshan_pet.refresh_animation_assets --outfit pixel
```

校准工具测量所有帧的可见范围与播放时间，更新裁剪框和一次性动作时限，不改 GIF 内容；仍有空文件的装扮会整体跳过。经典装扮素材更换后可使用 `--outfit classic`，也可省略参数校准所有完整装扮。更换后重启桌宠，检查装扮可用性及动画衔接。

圣诞围巾（`pixel-christmas`）、打工（`pixel-office`）与原像素装扮的 320×320 素材具有相同的对应动作可见范围。三者均已校准 20 个动画的 `source_box`，不直接使用全画布 `[0, 0, 320, 320]`，避免透明留白导致人物缩小。后续替换这两套素材时，可将校准命令的 `--outfit` 参数改为对应目录名。

## 手动维护、扩展与验收

- **替换动作**：同名透明 GIF 可直接替换，或改清单中的 `file`。运行前述校准工具更新 `source_box` 与一次性动作的 `max_duration_ms`，避免裁剪不全或提前结束。经典根包的投喂补充配置位于 `feeding.json`；旧 `refresh_feeding_assets` 仍可单独校准投喂资源。
- **增加某个动作的变体**：将 GIF 放入当前装扮的 `animations/`，按现有格式登记到 `variants`，保持与主动作相同的 `repeat`。定时待机小动作登记到 `idle_actions`，当前四套内置装扮均固定等待 10 秒；触发、优先级和洗牌规则以 [动画状态](ANIMATION-STATES.md) 为准。
- **新增逻辑动作**：仅增加 GIF 不会产生触发事件。状态契约在 `kanshan_pet/domain/outfit.py`，任务映射在 `kanshan_pet/domain/animation_state.py`，点击和拖拽入口在 `kanshan_pet/ui/pet_window.py`；应按工程约束审查新增事件及测试。

新增装扮（以 `winter` 为例）：

1. 在 `kanshan_pet/assets/characters/kanshan/outfits/winter/` 创建 `manifest.json` 和 `animations/`。参考已有有效 v2 装扮，保留与经典包一致的 `display_size`，设置 `schema_version: 2` 和 `display_name`。
2. 放入 `idle`、`clicked`、`dragging` 等 GIF 并登记到清单；保留的每条素材引用都必须有有效文件。
3. 根据实际画布设置裁剪框、播放方式与时限；可以运行 `uv run --locked python -m kanshan_pet.refresh_animation_assets --outfit winter` 自动校准。
4. 重启桌宠，打开主窗口「桌宠装扮」选择新装扮；无效项会给出原因。切换成功会保存该装扮并重置待机选择为基础待机，可在「待机设置」继续修改。

请保留经典包根目录 `animations/`、`manifest.json` 及补充配置，用于默认启动和回退。当前内置装扮为经典看山、像素看山、圣诞围巾看山和打工看山；旧雾紫、黄衣和测试装扮已退役。正式分发前须核查素材授权，见 [第三方声明](../../THIRD_PARTY_NOTICES.md)。

修改素材或调度后，运行 `uv run --locked pytest -q tests/test_pet_animations.py tests/test_pet_window.py tests/test_task_feedback.py`，并在真实 Windows 桌面检查动作、透明区域、比例、点击拖拽与退出。当前验证和限制见 [装扮包格式报告](../reports/outfit-pack-format.md)、[装扮切换报告](../reports/outfit-switching.md) 以及 [Roadmap](../../ROADMAP.md)。
