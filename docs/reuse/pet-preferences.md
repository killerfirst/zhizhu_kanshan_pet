# 04.3 待机与偏好的复用决策

本次沿用项目内 `CharacterCatalog`、`OutfitCatalogLoader`、`resolve_animation`、`AnimationPlayer`、`PetActionMenu` 和 Qt 测试夹具，并在现有 `PetWindow` 职责内适配待机选择、计时器与装扮切换。`PreferenceStore` 和最小待机选择弹窗由本项目独立实现。

研究了 `.references/dsh-pet-indesktop` 的随机待机状态机、多实例配置和设置子进程，以及 `ScreenQA` 的本地 JSON 配置；两者的进程、生命周期和偏好契约均不适合直接导入。详细源码路径、提交、许可证核查、依赖闭包、差异和 REUSE/ADAPT/REFERENCE/BUILD 分类见 [任务复用评估](../../.scratch/preference/REUSE.md)。

本次没有复制、改编或导入外部源码、测试、素材或新依赖，因此没有新增第三方版权/许可证文本；现有 `THIRD_PARTY_NOTICES.md` 保持原样。04.4 若改变设置进程或引入上游实现，须重新评估并审查。
