# 装扮包格式（Phase 04.1）

> 状态：格式与单包加载已实现；应用内发现/切换属于 04.2，偏好属于 04.3，投喂交互属于 05.4。依据为 `.scratch/dress-up pack/SPEC.md` 与 `PLAN.md`。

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

`outfit_id` 取目录名，必须以小写 ASCII 字母或数字开头，其后可用小写字母、数字、`_`、`-`；`classic` 保留给根包。v2 不要求 `character.json` 或 `outfit.json`。当前加载器读取指定的单个 manifest，尚不自动扫描装扮目录。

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
