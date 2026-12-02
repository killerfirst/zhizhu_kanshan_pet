# 文档索引

| 文档 | 用途 | 何时阅读 |
|---|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | Phase 00 详细架构与 Phase 03/04 约束；03.3、03.4 已获用户人工验收，其余项目按文内状态标注 | 实施核心模块前及处理未决选择时 |
| [PRD.md](PRD.md) | 产品目标及获批需求；含边缘吸附、角色对话、OCR 质量反馈和待实施的 OCR 空闲释放要求 | 评估产品范围或新增需求时 |
| [TECH-STACK.md](TECH-STACK.md) | 已选技术路线与模块责任边界；部分服务能力仍待核实 | 讨论依赖、平台能力、部署与打包选择时 |
| [../README.md](../README.md) | 仓库概览、环境准备和常用运行/检查命令 | 新成员首次进入仓库 |
| [../server/README.md](../server/README.md) | 服务端启动、Secret 配置与问答失败诊断代码的排查步骤 | 运行知识服务或处理 502/504 时 |
| [../CONTEXT.md](../CONTEXT.md) | 产品背景、流程术语和当前状态 | 需要理解领域语义时 |
| [../ROADMAP.md](../ROADMAP.md) | 当前功能开发路线与阶段进度：问答体验、装扮与菜单、连续问答和交付 | 规划后续实现或检查进度时 |
| [design/OUTFIT-PACK.md](design/OUTFIT-PACK.md) | 04.1 v1/v2 装扮包目录、manifest、校验与同装扮回退契约 | 制作装扮素材或实施 04.2 切换时 |
| [design/ANIMATION-STATES.md](design/ANIMATION-STATES.md) | 经典包 20 个 GIF、三类动画调度、随机与优先级规则 | 修改状态映射或准备 GIF 时 |
| [../.scratch/dress-up pack/SPEC.md](../.scratch/dress-up%20pack/SPEC.md) | 已批准的 04.1 需求范围与验收标准 | 审查装扮包格式时 |
| [../.scratch/dress-up pack/PLAN.md](../.scratch/dress-up%20pack/PLAN.md) | 已批准的 04.1 TDD 实施顺序、文件及验证计划 | 恢复或审查 04.1 实施时 |
| [../.scratch/dress-up pack/REUSE.md](../.scratch/dress-up%20pack/REUSE.md) | 04.1 外部参考与本项目动画代码复用分类 | 核查来源、许可与复用边界时 |
| [../.scratch/dress-up pack/HANDOFF.md](../.scratch/dress-up%20pack/HANDOFF.md) | 04.1 实际改动、测试结果、未提交状态与用户验收结论 | 恢复任务或检查交付状态时 |
| [reports/outfit-pack-format.md](reports/outfit-pack-format.md) | 04.1 代码、测试、性能、用户验收结论及证据边界 | 审查装扮包格式交付时 |
| [../.scratch/dressup-change/SPEC.md](../.scratch/dressup-change/SPEC.md) | 已批准的 04.2 装扮切换范围、非目标与验收标准 | 审查或实施装扮切换时 |
| [../.scratch/dressup-change/PLAN.md](../.scratch/dressup-change/PLAN.md) | 已批准的 04.2 测试先行实施顺序、文件及验收计划 | 审查装扮切换实施时 |
| [../.scratch/dressup-change/REUSE.md](../.scratch/dressup-change/REUSE.md) | 04.2 本项目复用与外部参考分类、许可边界 | 核查装扮切换来源时 |
| [../.scratch/dressup-change/HANDOFF.md](../.scratch/dressup-change/HANDOFF.md) | 04.2 实际修改、测试、限制与用户验收结论 | 恢复或核对装扮切换时 |
| [reports/outfit-switching.md](reports/outfit-switching.md) | 04.2 代码、自动化、资源测量、用户验收确认与证据边界 | 审查装扮切换交付时 |
| [reports/windows-desktop-experience.md](reports/windows-desktop-experience.md) | 04.4–04.6 Windows 联合走查、装扮来源及验收边界 | 体验主窗口、截图快捷键、历史缩略图与新装扮时 |
| [reports/phase05-history-and-feeding.md](reports/phase05-history-and-feeding.md) | 05.1–05.5 追问、历史、投喂及动画重制验证与用户验收结论 | 验收 Phase 05 或核对旧库升级和数据规则时 |
| [../.scratch/preference/SPEC.md](../.scratch/preference/SPEC.md) | 已批准的 04.3 待机与偏好需求、非目标及验收标准 | 审查 04.3 范围时 |
| [../.scratch/preference/REUSE.md](../.scratch/preference/REUSE.md) | 已批准的 04.3 开源源码研究、差异与复用分类 | 核查复用边界时 |
| [../.scratch/preference/PLAN.md](../.scratch/preference/PLAN.md) | 已批准的 04.3 测试先行实施顺序和接口 | 核对实施与验证时 |
| [../.scratch/preference/HANDOFF.md](../.scratch/preference/HANDOFF.md) | 04.3 实际改动、测试结果、剩余人工验收与工作区状态 | 恢复或验收 04.3 时 |
| [reports/pet-preferences.md](reports/pet-preferences.md) | 04.3 改动、自动化与性能证据及人工验收边界 | 审查待机偏好交付时 |
| [reuse/pet-preferences.md](reuse/pet-preferences.md) | 04.3 项目内复用与外部参考不导入的长期决策 | 审查来源或后续设置架构时 |
| [../.scratch/first_time/SPEC.md](../.scratch/first_time/SPEC.md) | 已批准且实现通过人工验收的 03.7 首次使用引导目标、范围与验收标准 | 审查首次使用引导时 |
| [../.scratch/first_time/REUSE.md](../.scratch/first_time/REUSE.md) | 已批准的 03.7 开源复用评估：首启状态、桌宠引导、人格/任务问答边界和进程生命周期 | 审查复用方案或制定实施计划时 |
| [../.scratch/first_time/PLAN.md](../.scratch/first_time/PLAN.md) | 已批准的 03.7 实施计划：本地状态、可操作引导、应用接线和逐步验收 | 审查实施方案与测试顺序时 |
| [../.scratch/first_time/HANDOFF.md](../.scratch/first_time/HANDOFF.md) | 03.7 实际改动、测试、用户验收结论与未提交状态 | 核对或恢复 03.7 时 |
| [reports/first-time-guide.md](reports/first-time-guide.md) | 03.7 首启引导的交付证据、自动化结果、用户验收结论及实机验证边界 | 审查首次使用引导实现时 |
| [reports/pet-v0.md](reports/pet-v0.md) | Pet V0 的代码、测试、Windows 实机与性能验收证据 | 审查桌宠基础互动交付时 |
| [reports/pet-gif.md](reports/pet-gif.md) | 三张 GIF 的接入、回归和资源验收证据 | 审查动画替换与扩展时 |
| [reports/pet-edge-dialogue.md](reports/pet-edge-dialogue.md) | 吸附与对话实现、测试及人工验收状态 | 审查本轮桌宠交付时 |
| [reports/phase01-risk-validation.md](reports/phase01-risk-validation.md) | Phase 01 高风险技术验证的已执行证据、限制及待审策略；当前为阶段记录 | 开发截图、OCR、知乎服务或 Qt 异步接线前 |
| [reports/phase02-ocr.md](reports/phase02-ocr.md) | Phase 02 主动截图、本地 OCR、审核草稿的实现范围、自动化/Windows 实机验收和性能证据 | 审查截图/OCR 功能实现与交付证据时 |
| [reports/ocr-confidence-feedback.md](reports/ocr-confidence-feedback.md) | OCR 逐行分数、空文本/低分反馈实现、校准边界和自动化/Windows 实机验收证据 | 审查 OCR 质量反馈实现时 |
| [../.scratch/screenshot-history/SPEC.md](../.scratch/screenshot-history/SPEC.md) | 已批准的本地完整截图历史、90 天保留及可扩展菜单需求 | 审查截图历史实现时 |
| [../.scratch/screenshot-history/PLAN.md](../.scratch/screenshot-history/PLAN.md) | 截图历史 TDD 实施顺序和验收记录；已完工 | 审查截图历史实施范围与验收时 |
| [../.scratch/screenshot-history/REUSE.md](../.scratch/screenshot-history/REUSE.md) | 截图历史使用现有 SQLite/PySide6 和 Repository 边界的复用评估 | 审查截图历史依赖与复用边界时 |
| [reports/screenshot-history.md](reports/screenshot-history.md) | 本地截图历史、自动化验证、性能测量和 Windows 人工验收证据 | 审查本地截图历史交付时 |
| [reports/server-answer-integration.md](reports/server-answer-integration.md) | 用户确认问答链路、FastAPI/知乎适配器、Uvicorn 本地 HTTP 冒烟及自动化验证证据 | 审查 Server 问答接入时 |
| [reports/change-personality.md](reports/change-personality.md) | 已获用户人工验收的 03.4 实现、消息契约、测试及待补的模型效果证据 | 审查 03.4 交付或后续人格效果验证时 |
| [reports/task-feedback.md](reports/task-feedback.md) | 已获用户人工验收的 03.5 任务状态反馈、自动化验证和证据边界 | 审查状态反馈交付或动画扩展时 |
| [reports/answer-display.md](reports/answer-display.md) | 03.6 回答分流、结果卡、自动化证据、用户人工验收确认及未归档的分档证据 | 审查 03.6 交付或追补验收证据时 |
| [../.scratch/move/SPEC.md](../.scratch/move/SPEC.md) | 已批准的 03.5 状态反馈需求、范围、GIF 要求和验收标准 | 审查 03.5 范围时 |
| [../.scratch/move/REUSE.md](../.scratch/move/REUSE.md) | 已批准的 03.5 开源研究与复用分类 | 核对参考实现、许可和复用边界时 |
| [../.scratch/move/PLAN.md](../.scratch/move/PLAN.md) | 已批准的 03.5 TDD 实施顺序与验收计划 | 核对实现顺序与测试覆盖时 |
| [../.scratch/move/HANDOFF.md](../.scratch/move/HANDOFF.md) | 03.5 实际改动、测试、用户人工验收结论和证据边界 | 恢复任务或核对验收状态时 |
| [reports/conversation-growth-rollback.md](reports/conversation-growth-rollback.md) | 用户否决本轮问答体验与成长知识工作后的代码、文档回退范围及验证结果 | 核对当前功能基线或重新设计问答体验时 |
| [reports/PRODUCT_UX_AUDIT.md](reports/PRODUCT_UX_AUDIT.md) | 当前产品体验审计：截图理解、回答呈现、人格状态、发现引导、资源与参考项目对比（2026-11-25） | 规划体验改进、评审截图理解/回答面/人格任务时 |
| [design/PERSONA.md](design/PERSONA.md) | 已批准的 03.1 看山问答人格、表达边界和回答内容责任；真实模型效果待验证 | 设计服务端人格提示词或评审回答样例时 |
| [../.scratch/change_personality/SPEC.md](../.scratch/change_personality/SPEC.md) | 已批准的 03.4 需求、范围与验收标准 | 审查人格与任务化回答范围时 |
| [../.scratch/change_personality/REUSE.md](../.scratch/change_personality/REUSE.md) | 已批准的 03.4 开源参考评估与复用分类 | 审查开源复用边界时 |
| [../.scratch/change_personality/PLAN.md](../.scratch/change_personality/PLAN.md) | 已批准的 03.4 实施顺序与测试计划 | 审查实施步骤和测试覆盖时 |
| [../.scratch/change_personality/HANDOFF.md](../.scratch/change_personality/HANDOFF.md) | 03.4 已验收状态、测试结果与剩余证据边界 | 恢复任务或核对验收状态时 |
| [design/UX-FLOW.md](design/UX-FLOW.md) | 截图问答当前流程、用户控制点、反馈和恢复设计（区分已实现与建议） | 设计意图建议、任务反馈及回答展示时 |
| [design/ANSWER-DISPLAY.md](design/ANSWER-DISPLAY.md) | 短回答气泡/长回答卡的已批准设计基线及 03.6 十行气泡补充 | 复核回答展示或执行 03.8 体验验收时 |
| [../.scratch/answer_show/SPEC.md](../.scratch/answer_show/SPEC.md) | 已批准的 03.6 回答展示目标、范围、接口边界与验收标准 | 审查或实施 03.6 时 |
| [../.scratch/answer_show/REUSE.md](../.scratch/answer_show/REUSE.md) | 已批准的 03.6 开源源码、依赖闭包、进程生命周期与复用分类 | 审查 03.6 复用方案和制定实施计划时 |
| [../.scratch/answer_show/PLAN.md](../.scratch/answer_show/PLAN.md) | 已批准的 03.6 回答展示 TDD 实施顺序、接口与验收计划 | 实施 03.6 或核对测试覆盖时 |
| [../.scratch/answer_show/HANDOFF.md](../.scratch/answer_show/HANDOFF.md) | 03.6 实际改动、未提交状态、验证结果与用户验收确认 | 恢复任务或审查 03.6 时 |
| [../.scratch/answer_and_personality/SPEC.md](../.scratch/answer_and_personality/SPEC.md) | 03.1 回答与交互设计任务范围及验收标准 | 审查 03.1 范围或核对设计产出时 |
| [../.scratch/answer_and_personality/REUSE.md](../.scratch/answer_and_personality/REUSE.md) | 参考 dsh-pet-indesktop 的人格、截图问答和展示设计及复用边界 | 核对 03.1 开源参考范围时 |
| [../.scratch/answer_and_personality/REVIEW-EVIDENCE.md](../.scratch/answer_and_personality/REVIEW-EVIDENCE.md) | 03.1 设计事实基线、样本矩阵、评审限制与走查证据 | 审查人格样本、分流依据和设计验证状态时 |
| [../.scratch/change_ocr/SPEC.md](../.scratch/change_ocr/SPEC.md) | 已批准的 03.2 结构化 OCR 范围与验收标准 | 审查 OCR 结构化文本行为与边界时 |
| [../.scratch/change_ocr/REUSE.md](../.scratch/change_ocr/REUSE.md) | dsh-pet-indesktop OCR 阅读顺序方案的复用评估（已批准） | 审查 OCR 版式算法与第三方复用边界时 |
| [../.scratch/change_ocr/PLAN.md](../.scratch/change_ocr/PLAN.md) | 03.2 TDD 实施顺序、模块文件和验收计划 | 审查 03.2 实施覆盖与验证步骤时 |
| [../.scratch/change_ocr/HANDOFF.md](../.scratch/change_ocr/HANDOFF.md) | 03.2 实际改动、测试证据与人工验收结论 | 交付审查或恢复该任务时 |
| [proposals/INTENT-CARD-COMPATIBILITY.md](proposals/INTENT-CARD-COMPATIBILITY.md) | 意图建议卡 + 结构化 OCR 与现有 RapidOCR/架构/契约/测试的兼容性检查（2026-11-25） | 决定是否实施意图建议、结构化 OCR、UIA 或二次模型调用前 |
| [../.scratch/server/SPEC.md](../.scratch/server/SPEC.md) | 已批准的 Server 问答范围和验收标准 | 审查或继续 Server 问答任务时 |
| [../.scratch/server/PLAN.md](../.scratch/server/PLAN.md) | 已批准的 Server 问答实施顺序、复用分类和测试计划 | 审查实现覆盖情况时 |
| [../.scratch/server/REUSE.md](../.scratch/server/REUSE.md) | Server 问答组件复用、Uvicorn 许可与依赖边界 | 审查复用或分发边界时 |
| [../.scratch/server/HANDOFF.md](../.scratch/server/HANDOFF.md) | Server 问答当前状态、验证证据与未完成验收项 | 恢复或验收 Server 问答任务时 |
| [../.scratch/server-secret-rotation/SPEC.md](../.scratch/server-secret-rotation/SPEC.md) | 已批准的服务端多个 Access Secret、本地忽略配置、认证失败回退及长等待用户选择需求 | 审查密钥轮换功能范围和风险时 |
| [../.scratch/server-secret-rotation/PLAN.md](../.scratch/server-secret-rotation/PLAN.md) | 已批准并执行的中文 TDD 实施计划与逐步验收标准 | 审查测试、文件和实现顺序时 |
| [../.scratch/server-secret-rotation/REUSE.md](../.scratch/server-secret-rotation/REUSE.md) | 多 Secret 功能的既有组件复用、改编与自主实现分类 | 审查依赖、开源复用或安全边界时 |
| [../.scratch/server-secret-rotation/HANDOFF.md](../.scratch/server-secret-rotation/HANDOFF.md) | 多 Secret 实际修改、测试结果、交付证据与剩余验收项 | 恢复任务或进行人工验收时 |
| [reuse/pet-edge-dialogue.md](reuse/pet-edge-dialogue.md) | 上游气泡定位函数的实际适配、版权及边界 | 修改气泡定位或检查第三方复用时 |
| [../THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md) | 已导入第三方源码的版权与许可索引 | 分发或审查代码复用时 |
| [adr/0001-pet-dialogue-window.md](adr/0001-pet-dialogue-window.md) | 已批准的对话框窗口所有权和问答展示边界 | 修改桌宠对话架构时 |
| [adr/0003-ocr-idle-lifecycle.md](adr/0003-ocr-idle-lifecycle.md) | 已批准、待实施的 OCR 按需启动与空闲退出决策及验证门槛 | 修改 OCR 进程生命周期或配置时 |

项目稳定规则见仓库根目录 `AGENTS.md`。`ARCHITECTURE.md` 已通过 Phase 00 审查；其中标明的未决事项仍需验证或另行批准。

本轮任务文档分别位于 `.scratch/pet/edge_dialogue/`、`.scratch/ocr/` 和 `.scratch/ocr-confidence-feedback/`；这些目录当前由 `.gitignore` 忽略，若需纳入 Git，须另行确定归档路径或显式跟踪。OCR 质量反馈的自动化实现和 Windows 实机验收已完成；阈值本地配置化作为后续独立扩展登记在 ROADMAP。
