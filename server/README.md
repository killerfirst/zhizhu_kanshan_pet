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

不要把占位文字原样当作凭据使用。`server/.secrets/` 已加入 `.gitignore`，可以用 `git check-ignore server/.secrets/zhihu-agent-secrets.json` 确认忽略规则生效。配置文件以明文保存在磁盘，`.gitignore` 不提供加密；请限制 Windows ACL/Linux 文件权限，只允许运行服务的账户读取。配置在服务启动时加载，增加、删除或轮换 Secret 后都要停止并重启服务。旧的 `ZHIHU_ACCESS_SECRET` 环境变量不再读取。

配置完成后，从仓库根目录按“本地运行”命令启动后端；另开 PowerShell 执行 `Invoke-RestMethod http://127.0.0.1:8000/health`，应返回 `status: ok`。健康检查只验证服务启动，不验证 Secret 是否有效；真实凭据需通过一次桌宠提问确认。不要为了测试而反复调用真实知乎服务。

缺少文件或列表为空时，服务仍可启动且健康检查可用，问答返回配置错误；格式错误会阻止服务启动且不会输出密钥值。真实知乎调用需要有效的服务端凭据和账号授权。

每个新问题从列表第一项开始。只有上游返回 HTTP 401/403 认证失败时才尝试下一个 Secret；429 限流、其他服务错误、网络错误、超时和无效回答会立即让桌宠反馈失败。所有 Secret 都被拒绝后，桌宠显示通用失败反馈。不要在本地假服务测试以外重复发送真实请求。

请求超过 30 秒时，桌宠会说明回答仍在等待，并允许用户选择继续或停止。继续会等待同一个请求，不会重新提交问题；停止会取消当前任务。请求最长约 305 秒，超过后显示超时失败；该等待在后台异步执行，不会阻塞桌面界面。

桌面客户端默认连接 `http://127.0.0.1:8000`。远程部署时，在桌面客户端进程环境中设置 `KNOWLEDGE_API_BASE_URL` 为已部署的 HTTPS 服务地址；该变量不是密钥。服务端 Access Secret 仍只配置在服务器本地文件中。

Uvicorn 是 ASGI 运行器，作为服务端运行依赖纳入共享 `uv.lock`，不启用 `standard` extra。本地/自动化测试优先通过 ASGI transport，不要求真实知乎网络请求。

在 workspace 根目录运行跨包测试前，执行 `uv sync --locked --all-packages`，确保服务端测试依赖也已安装；普通桌面客户端开发可继续使用默认 workspace 同步方式。

本地多 Secret 配置与失败回退的 SPEC、PLAN、复用评估和 HANDOFF 见 [任务目录](../.scratch/server-secret-rotation/)。
