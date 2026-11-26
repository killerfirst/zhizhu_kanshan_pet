# 文档索引

| 文档 | 用途 | 何时阅读 |
|---|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | Phase 00 详细架构 + 2026-11-26 Phase 03/04 体验、意图、回答卡、动画/装扮 planned 约束；未实现项标注待实施 | 实施核心模块前及处理未决选择时 |
| [PRD.md](PRD.md) | 产品目标及获批需求；含边缘吸附、角色对话、OCR 质量反馈和待实施的 OCR 空闲释放要求 | 评估产品范围或新增需求时 |
| [TECH-STACK.md](TECH-STACK.md) | 已选技术路线与模块责任边界；部分服务能力仍待核实 | 讨论依赖、平台能力、部署与打包选择时 |
| [../README.md](../README.md) | 仓库概览、环境准备和常用运行/检查命令 | 新成员首次进入仓库 |
| [../CONTEXT.md](../CONTEXT.md) | 产品背景、流程术语和当前状态 | 需要理解领域语义时 |
| [../ROADMAP.md](../ROADMAP.md) | 2026-11-26 重规划：已完成项原文保留；Phase 03 核心体验、Phase 04 装扮/菜单、Phase 05 连续性、Phase 06 交付 | 规划后续实现或检查进度时 |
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
| [reports/conversation-growth-rollback.md](reports/conversation-growth-rollback.md) | 用户否决本轮问答体验与成长知识工作后的代码、文档回退范围及验证结果 | 核对当前功能基线或重新设计问答体验时 |
| [reports/PRODUCT_UX_AUDIT.md](reports/PRODUCT_UX_AUDIT.md) | 当前产品体验审计：截图理解、回答呈现、人格状态、发现引导、资源与参考项目对比（2026-11-25） | 规划体验改进、评审截图理解/回答面/人格任务时 |
| [proposals/ROADMAP-REVISION-2026-11-25.md](proposals/ROADMAP-REVISION-2026-11-25.md) | 历史讨论；已被 `ROADMAP-UPDATE-PLAN-2026-11-25.md` 取代，不再作为路线图来源 | 追溯早期提案时 |
| [proposals/INTENT-CARD-COMPATIBILITY.md](proposals/INTENT-CARD-COMPATIBILITY.md) | 意图建议卡 + 结构化 OCR 与现有 RapidOCR/架构/契约/测试的兼容性检查（2026-11-25） | 决定是否实施意图建议、结构化 OCR、UIA 或二次模型调用前 |
| [proposals/ROADMAP-UPDATE-PLAN-2026-11-25.md](proposals/ROADMAP-UPDATE-PLAN-2026-11-25.md) | ROADMAP 与架构文档更新方案：文本-only、去图片、去重复、体验前置、已完成项原文保留（2026-11-26 已执行 ROADMAP/ARCHITECTURE；PRD/AGENTS 等仅方案） | 追溯本次文档更新依据时 |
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
