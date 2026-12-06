# FastAPI 服务端

服务端包承载本项目 FastAPI 知识服务。服务端专属依赖由 `server/pyproject.toml` 声明；桌面客户端不打包这些依赖。

## 本地运行

在仓库根目录执行：

```powershell
uv run --locked --package kanshan-pet-server uvicorn kanshan_api.app:app --app-dir server --host 127.0.0.1 --port 8000
```

本地默认只监听回环地址。部署到远程服务器时，应由部署环境配置监听地址/反向代理、HTTPS、访问控制和限流；当前 FastAPI API 没有客户端身份认证，不要把开发服务直接暴露到公网。

## 配置知乎 Access Secret

Secret 只由后端从本地文件读取，绝不可放进桌面客户端、已跟踪文件、日志或客户端打包配置。首次配置时，在仓库根目录打开 PowerShell，创建配置目录并复制空样例：

```powershell
New-Item -ItemType Directory -Force server/.secrets
$secretFile = 'server/.secrets/zhihu-agent-secrets.json'
if (-not (Test-Path $secretFile)) {
    Copy-Item server/secrets.example.json $secretFile
}
```

用文本编辑器打开 `server/.secrets/zhihu-agent-secrets.json`，将示例占位值替换为你自己的 Secret。最多配置 5 个非空且不重复的 Secret；列表顺序就是认证失败时的尝试顺序：

```json
{
  "secrets": [
    "替换为第一个 Access Secret",
    "替换为第二个 Access Secret"
  ]
}
```

不要把占位文字原样当作凭据使用。源码布局使用 `server/.secrets/zhihu-agent-secrets.json`；为兼容队友服务器的独立部署布局，也支持 `kanshan_api/.secrets/zhihu-agent-secrets.json`，两者均存在时优先读取包内文件。所有层级的 `.secrets/` 和同名真实凭据文件均已加入 `.gitignore`，可用 `git check-ignore server/.secrets/zhihu-agent-secrets.json` 确认。配置文件以明文保存在磁盘，`.gitignore` 不提供加密；请限制 Windows ACL/Linux 文件权限，只允许运行服务的账户读取。配置在服务启动时加载，增加、删除或轮换 Secret 后都要停止并重启服务。旧的 `ZHIHU_ACCESS_SECRET` 环境变量不再读取。

配置完成后，从仓库根目录按“本地运行”命令启动后端；另开 PowerShell 执行 `Invoke-RestMethod http://127.0.0.1:8000/health`，应返回 `status: ok`。健康检查只验证服务启动，不验证 Secret 是否有效；真实凭据需通过一次桌宠提问确认。不要为了测试而反复调用真实知乎服务。

缺少文件或列表为空时，服务仍可启动且健康检查可用，问答返回配置错误；格式错误会阻止服务启动且不会输出密钥值。真实知乎调用需要有效的服务端凭据和账号授权。

每个新问题从列表第一项开始。只有上游返回 HTTP 401/403 认证失败时才尝试下一个 Secret；429 限流、其他服务错误、网络错误、超时和无效回答会立即让桌宠反馈失败。所有 Secret 都被拒绝后，桌宠显示通用失败反馈。不要在本地假服务测试以外重复发送真实请求。

## 简单与深入解释

`POST /v1/answers` 可选字段 `answer_mode`：`fast` 使用 `zhida-fast-1p5`，提示词优先要求约 60–100 个汉字的单段纯文本回答；`deep` 使用 `zhida-thinking-1p5`，按需详细解释。省略时沿用原深度模型（兼容旧客户端、其他任务与知识笔记）。非法值返回 422；客户端不能直接传入模型名，不自动切换失败的模型。现有密钥轮换、超时、返回格式与数据范围不变。

升级时先更新并重启后端，再重启客户端；实际模型效果、账号对应模型授权及耗时以真实验收为准。

## 问答失败排查

若桌宠显示“知识服务暂不可用。”，先检查客户端到本项目后端的连接，而不是据此判断知乎上游故障。在 Windows 上，系统代理可能把 `http://127.0.0.1:8000` 的请求送往代理：PowerShell 的 `/health` 正常，但 Python `httpx` 默认请求得到 502。当前客户端对 `127.0.0.1`、`localhost`、`::1` 的本地 HTTP 地址绕过环境代理；配置远程 HTTPS 服务时仍沿用系统代理。修改客户端代码后要退出并重新启动桌宠。如使用旧版客户端，可在启动它的 PowerShell 中先执行 `$env:NO_PROXY = '127.0.0.1,localhost,::1'`。这条临时设置仅影响当前 PowerShell 及从中启动的进程。

Uvicorn 的 `POST /v1/answers` 访问日志只显示本服务返回的 HTTP 状态；它不能单独说明知乎上游返回了什么。服务端现在额外记录 `knowledge_service_error code=... status=... retryable=...`；当上游返回未单独处理的错误状态时，还记录 `zhihu_provider_error upstream_status=...`。这些诊断行不含提问正文、Secret 或上游响应正文。修改服务端代码后须重启服务，旧日志无法补出错误代码。

1. 停止旧服务，按“本地运行”命令重新启动；在另一个 PowerShell 中执行 `Invoke-RestMethod http://127.0.0.1:8000/health`。`status: ok` 只证明本地服务可用，不证明知乎凭据或上游调用可用。
2. 如果仍需复现，只用一条无敏感信息的短问题从桌宠确认发送一次。保留同一时间附近的 `knowledge_service_error` 行；若有 `zhihu_provider_error` 行，一并记录其 `upstream_status`。不要贴配置文件、Secret、请求正文或上游响应正文，也不要为了排查连续重试真实接口。
3. 按 `code` 处理：`provider_secrets_exhausted` 表示全部配置 Secret 收到 401/403，核对账号授权、Secret 和配置顺序，修改配置后重启服务；`provider_error` 需同时看 `upstream_status`，再按知乎官方状态/账号信息排查；`provider_unavailable` 表示网络层失败，检查本机到 `developer.zhihu.com` 的连接、代理和证书；`provider_invalid_response`/`provider_response_too_large` 表示响应不符合当前解析或 1 MiB 上限，保留状态和非敏感复现条件后评估接口兼容性；`provider_timeout`/504 表示单次上游尝试达到当前 60 秒时限，先确认服务与网络状态，再评估是否需要单独审批调整超时或调用方式。429 对应 `provider_rate_limited`，应等待额度/限流恢复，不应立即重试。

一次 200 后出现 502/504 只能证明首次调用成功、后续调用失败；不能单凭访问日志认定 Secret 失效、额度耗尽或某个模型不可用。现有服务端不会对失败自动重试，也不会在非 401/403 故障时轮换 Secret。

请求超过 30 秒时，桌宠会说明回答仍在等待，并允许用户选择继续或停止。继续会等待同一个请求，不会重新提交问题；停止会取消当前任务。请求最长约 305 秒，超过后显示超时失败；该等待在后台异步执行，不会阻塞桌面界面。

桌面客户端源码默认读取 `packaging/knowledge_service.json`，便携版读取 EXE 同级的 `knowledge_service.json`；也可在启动前设置 `KNOWLEDGE_API_BASE_URL` 覆盖地址。本地开发使用 `http://127.0.0.1:8000`。远程服务优先使用 HTTPS；配置文件只有显式设置布尔值 `allow_insecure_http: true` 才接受远程 HTTP，当前比赛联调已开启，不应传输敏感文本。地址不是密钥，服务端 Access Secret 仍只配置在服务器本地文件中。

Uvicorn 是 ASGI 运行器，作为服务端运行依赖纳入共享 `uv.lock`，不启用 `standard` extra。本地/自动化测试优先通过 ASGI transport，不要求真实知乎网络请求。

在 workspace 根目录运行跨包测试前，执行 `uv sync --locked --all-packages`，确保服务端测试依赖也已安装；普通桌面客户端开发可继续使用默认 workspace 同步方式。

本地多 Secret 配置与失败回退的 SPEC、PLAN、复用评估和 HANDOFF 见 [任务目录](../.scratch/server-secret-rotation/)。
