# Server 问答接入交付记录

日期：2026-11-21  
状态：自动化与本地服务验证完成；等待 Windows 人工验收。知乎真实授权/接口调用未验证。

## 交付范围

- 用户明确确认后，桌面端只提交确认的问题文本和任务 UUID 至自有 `POST /v1/answers`；不发送截图或 OCR 全文。
- 当时 FastAPI 校验请求，服务端 `ZhihuAgentAdapter` 从环境变量 `ZHIHU_ACCESS_SECRET`、使用 `zhida-thinking-1p5` 和非流式单条 user message 调用 Zhihu Agent 文档所述端点。2026-11-22 的多 Secret 交付补充见下文。回答只从 `choices[0].message.content` 取值。
- 桌面 KnowledgeClient 在独立异步线程调用自有 API；QuestionController 校验任务有效性；PetWindow 使用现有 `answer` 气泡展示当前回答。取消、失败、超时和退出均有受控反馈/关闭路径。
- Uvicorn 0.54.0 已获批准，仅为服务端运行依赖；未启用 `standard` extra，客户端依赖树不包含 FastAPI/Uvicorn。仓库没有复制 Uvicorn 源码；许可与复用说明见 [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md) 和任务 [REUSE.md](../../.scratch/server/REUSE.md)。

## 验证证据

- 服务端路由、契约、Provider 和端到端 ASGI 集成：`uv run --locked --all-packages pytest --basetemp=.scratch/server/final-server-temp tests/server -q` → **24 passed**。
- 客户端问答/领域/生命周期：`uv run --locked pytest --basetemp=.scratch/server/final-client-temp tests/test_domain_answer.py tests/test_knowledge_client.py tests/test_question_asking.py tests/test_question_panel_asking.py tests/test_app_controller_lifecycle.py -q` → **22 passed**。
- 桌宠答案气泡接线：`uv run --locked pytest --basetemp=.scratch/server/final-window-temp tests/test_pet_window.py -k confirmed_question_reaches_controller_and_answer_uses_existing_bubble -q` → **1 passed, 27 deselected**。
- `uv run --locked ruff check .` → **All checks passed**；`uv run --locked ruff format --check kanshan_pet server tests .scratch/server/local_http_smoke.py` → **76 files already formatted**；`uv lock --check` → **Resolved 49 packages**；`uv sync --locked --all-packages` 完成。
- 本地 Uvicorn HTTP 冒烟：按 README 命令启动于回环地址；`GET /health` 返回 `ok`；清除 `ZHIHU_ACCESS_SECRET` 后，合成问题 `POST /v1/answers` 返回 HTTP 503 / `provider_not_configured`。另以 `uv run --locked --all-packages python .scratch/server/local_http_smoke.py` 通过真实 loopback socket 连通桌面 KnowledgeClient、Uvicorn/FastAPI 和假 Provider：输出 `local_http=passed status=200 provider=fake secret=unset`。测试后服务线程已停止；未发出知乎外网调用。
- 全量回归：`uv run --locked pytest -q --basetemp=.scratch/server/full-regression-elevated` → **208 passed, 2 failed in 107.79s**。仅失败项为 Windows 上 `tests/test_capture_ocr_integration.py` 两个真实 OCR Worker 用例等待 `review_ready` 45 秒超时；这两项在本任务改动前基线中也失败，不是问答测试失败。未放宽或跳过断言。
- `uv tree --package kanshan-pet-client` 显示客户端依赖只包含自身 GUI/OCR/HTTP 依赖，不含 FastAPI/Uvicorn。

## 限制与待验收

- 测试替身验证了供应商字段、鉴权头生成、错误映射、响应上限、无重试和 secret 不泄露；当前无安全配置的真实 Access Secret，因此知乎账号授权、模型权限、额度和真实回答仍未验证，ROADMAP C1 保持未完成。
- 尚未进行 Windows 桌面人工验收（确认前零请求、等待期间仍可互动、窗口关闭无遗留网络任务）；待用户本机验收。
- 本次只覆盖问答服务，不接入回答持久化/历史、流式回答、服务端用户认证或公网部署配置。远程部署需由运维配置 HTTPS、监听和访问控制；客户端以 `KNOWLEDGE_API_BASE_URL` 指向部署地址，Access Secret 留在服务器。

## 2026-11-22 多 Secret 配置与等待交互补充

### 实际改动

- 服务端从 `server/.secrets/zhihu-agent-secrets.json` 在 FastAPI lifespan 启动时读取最多 5 个 Secret；缺少/空列表时健康检查仍可用，问答返回 `provider_not_configured`。文件格式非法时启动失败，异常不保留 JSON 内容链。
- `ZhihuAgentAdapter` 每请求从第一项开始，仅 401/403 认证拒绝时按序尝试；429、其他上游错误、网络错误、超时和无效回答均不再尝试后续项。认证拒绝耗尽时返回通用 `provider_secrets_exhausted`，不返回 Secret 或供应商正文。
- KnowledgeClient 使用 305 秒总请求截止时间（连接超时 5 秒）。QuestionController 在 30 秒软阈值发出提示；桌宠说明仍在等待并提供继续/停止按钮。继续沿用同一 HTTP 请求，停止取消当前 task；用户不操作时硬上限仍结束请求。
- `.gitignore` 只新增 `server/.secrets/` 忽略规则；受跟踪样例 `server/secrets.example.json` 为空列表，不含可用凭据。

### 交付证据

- 基线：`uv run --locked --all-packages pytest -q` → **210 passed in 27.45s**。
- 聚焦回归：服务端、客户端、问答控制器/UI、生命周期 → **109 passed in 10.17s**。
- 全量回归：`uv run --locked --all-packages pytest -q` → **251 passed in 26.89s**。
- `uv lock --check` → **Resolved 49 packages**；`uv sync --locked --all-packages` → **Checked 47 packages**；`uv run --locked ruff check .` → **All checks passed**；`uv run --locked ruff format --check .` → **78 files already formatted**。
- `uv run --locked --all-packages python .scratch/server/local_http_smoke.py` → `local_http=passed status=200 auth_fallback=401_then_200 provider=fake secret=synthetic`。该脚本使用真实本地 Uvicorn socket 和 MockTransport，没有连接知乎外网。
- `git check-ignore -v server/.secrets/zhihu-agent-secrets.json` 命中 `.gitignore:23:server/.secrets/`；`server/secrets.example.json` 未被忽略。
- 测试使用合成 Secret；未创建或记录真实凭据。未改依赖声明/锁文件，未执行 Git 提交。

### 剩余验收

- 等待用户在 Windows 桌面人工体验 30 秒提示、继续原请求、停止请求、超时失败及关闭时的行为。自动化测试以短测试阈值覆盖事件，不代替实际等待体验。
- 未使用真实 Access Secret，知乎账号授权、限额、模型可用性和真实回答仍未验证，Phase 01 C1 保持未完成。
- 尚未在真实本地密钥文件上检查 Windows ACL；操作员创建配置后应限制读取权限。`.gitignore` 只避免 Git 跟踪，不加密明文文件。

## 2026-11-22 用户人工验收反馈

用户确认前述基础人工测试通过，问答提交、回答展示及多 Secret 功能据此更新路线图状态。本报告没有收到每个 30 秒等待、停止、超时、401/403 轮换及其他异常分支的逐项实机记录；这些分支的自动化证据仍以上文为准。此前“等待人工验收”段落是当时状态，现以本节为准。用户同时报告回答末行遮挡、Markdown 原样显示及无法回翻等体验问题；本轮改善方案被用户否决并回退，问题仍待重新设计，见 [回退报告](conversation-growth-rollback.md)。真实知乎账号权限、额度与完整错误契约仍缺少可核验记录，Phase 01 C1 保持未完成。
