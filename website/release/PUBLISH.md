# Windows x64 发布流程（未发布）

已收到第一版便携 ZIP 和安装器 EXE，并通过 ZIP 完整性检查、文件清单检查、安装器 PE 文件头及双份 SHA256 校验：见 [v1.0.0 实际发行准备稿](v1.0.0.md)。目标 [GitHub 仓库](https://github.com/killerfirst/zhizhu_kanshan_pet) 已核实为公开空仓库，用户已明确授权公开源码、角色素材、模型及发行包。当前受 Git 本地元数据写入权限、网络和 GitHub CLI 缺失限制，尚未关联 origin、推送或创建远程 Release。完整实机验收尚未完成，首次公开发布标为 Pre-release。

## 0. 安全前置门槛（仅清理副本通过）

进一步检查 Git 历史中的 ZIP 归档内容时，发现旧 `zhihu_kanshan_pet_project.zip` 内含 `.secrets/zhihu-agent-secrets.json`，且与已知凭据匹配。`.gitignore` 无法排除历史中的已有 Git blob。已经按用户授权在独立本地发布副本中排除该旧归档：原始 27 个提交变为 26 个，逐一核对保留提交的文件树与提交信息，最新已提交源码树完全一致；复查 717 个历史 blob 和剩余 ZIP 内部，未命中已知凭据。原开发仓库未被重写，**禁止直接推送原仓库**。只从已复查的干净发布副本执行下面的流程。建议轮换曾进入旧归档的凭据。

## 1. 普通 PowerShell 一次完成发布（清洁历史后）

先安装 GitHub CLI（如已安装可跳过），重新打开普通 PowerShell，用自己的 GitHub 账号授权：

```powershell
winget install --id GitHub.cli --source winget
```

```powershell
gh auth login --hostname github.com --git-protocol https --web --scopes workflow
# 进入已验证的历史清理发布副本（替换为其实际路径）
cd <实际清理副本目录>
.\website\release\publish_github.ps1 -Publish -ArtifactsRoot 'E:\projects\zhihu_kanshan_pet'
```

省略 `-Publish` 时仅执行本地预检。`-ArtifactsRoot` 指向原始发行包所在的项目根目录，不需要复制大型二进制文件。脚本包含旧敏感归档历史硬阻断，不会安装客户端，不会 force push 或覆盖已上传的附件；它核对源文件路径、真实发行包大小与 SHA256，关联目标仓库、推送当前分支、逐项检查远程 Release 附件、绑定真实下载链接，然后配置 Pages 的 Actions 部署方式并等待部署工作流。脚本只有在用户已经授权公开及干净历史审核完成后才能执行。若 GitHub 拒绝权限或远程内容已有冲突，脚本停止，保留已有数据。

预期比赛官网地址为 `https://killerfirst.github.io/zhizhu_kanshan_pet/`，最终以 GitHub Pages 成功部署后返回的 `html_url` 为准。若 Pages API 遇到权限问题，可按下方手动流程在 Settings → Pages → GitHub Actions 完成配置。

## 2. 发行门槛

- 候选必须是 `packaging/build_windows.ps1` 实际输出的 `dist/portable/KanshanPet-*` 目录，且编译 Worker IPC 冒烟成功；复查 [正式打包记录](../../docs/reports/phase06-windows-packaging.md)。
- 检查 `KanshanPet.exe`、其完整 DLL/Qt 资源、`kanshan_pet/assets`、`worker/KanshanOCR.exe`、Worker 随包的三个 ONNX 模型、`knowledge_service.json`、第三方许可声明。包括构建生成的其他必需文件，不能手工挑选主 EXE 代替整个目录。
- 核对服务地址无密钥，正式远程服务优先 HTTPS；不含 FastAPI/Uvicorn、服务端源码、知乎凭据、数据库、截图或开发者配置。检查压缩内容及许可证，确认角色、素材和模型的分发权。
- 在无 Python 的干净 Windows x64 机器启动，验证互动、装扮、截图/真实 OCR、问答/追问、投喂、书架、退出及 Worker 回收；记录实际 Windows 版本、后端状态和限制。待用户人工同意后才可称为发行版。

## 3. 压缩与校验

以下命令需要替换为**已经验收**的实际候选路径、实际版本标签。只在验收通过后运行；不覆盖旧文件，不把 ZIP 纳入 Git 源码。使用 `Compress-Archive` 后检查 ZIP 清单、完整解压及启动（隐藏文件若为必要内容应使用能够完整保留它们的归档工具）。

```powershell
$candidate = Get-Item -LiteralPath 'dist/portable/KanshanPet-实际候选目录'
$tag = 'v实际版本号'
$zip = Join-Path (Resolve-Path 'dist').Path "KanshanPet-$tag-win-x64.zip"
$shaFile = "$zip.sha256"
if (-not $candidate.PSIsContainer -or -not (Test-Path (Join-Path $candidate 'KanshanPet.exe'))) { throw '候选目录不完整' }
if ((Test-Path -LiteralPath $zip) -or (Test-Path -LiteralPath $shaFile)) { throw '发行文件已存在' }
Compress-Archive -Path $candidate.FullName -DestinationPath $zip -CompressionLevel Optimal
$digest = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash.ToLowerInvariant()
"$digest  $([IO.Path]::GetFileName($zip))" | Set-Content -LiteralPath $shaFile -Encoding ascii
Get-Item -LiteralPath $zip, $shaFile | Select-Object Name,Length
Get-Content -LiteralPath $shaFile
```

当前 `v1.0.0` 便携 ZIP 已存在，无须再次压缩。不要在版本、大小或校验未确定时填写虚构数字。安装程序 EXE 只有在另行制作并验收安装及卸载后才可作为独立下载选项；Standalone 的主 EXE 不符合条件。

## 4. 创建正式 Release（需要用户授权）

1. GitHub 项目仓库 → `Releases` → `Draft a new release`。
2. 创建实际版本标签 `v1.0.0` 并选择对应候选提交；使用 [对外 Release Notes](RELEASE_NOTES_v1.0.0.md)，如完整实机验收未完成则标记 Pre-release。
3. 上传 `dist/portable/KanShanPet-v1.0.0-windows-x64-Portable.zip`、`dist/installer/KanshanPet-v1.0.0-Windows-x64-Setup.exe` 及两者的 `.sha256`，以同一 Release 的四个 Assets 发布；保留两个下载版本，不相互覆盖。GitHub 自动生成的 Source code ZIP 不是 Windows 客户端。
4. 审核发布对象、资产授权、实际文件大小和散列，然后发布 Release；复制 **附件的下载链接**，不是源代码 ZIP 或 Release 页面地址。
5. 无登录浏览器下载附件、核对 SHA256，完整解压运行一次；国内备用网盘只允许经实际上传和验证的同一发行文件。没有备用渠道时保持为空。

## 5. 配置官网

编辑 `website/site-config.js` 的 `release.artifacts.portable` 和 `release.artifacts.installer` 对象。两者共享 `release.version`（即 Release 标签）；两个产物的 `fileName`、`sizeBytes`、`sizeLabel`、`sha256` 均已填写，状态均为 `prepared`。每个附件仅在实际发布并确认可下载后，将其 `status` 改为 `published`、填写实际 `downloadUrl`（同一 GitHub 仓库、标签、文件名），可选 `mirrorUrl`。本地预览需要时也可填写实际 `repositoryUrl`；部署时默认由工作流生成。官网会验证 HTTPS、同仓库精确附件路径、对应扩展名、版本、大小字段和 SHA256 格式；条件不齐不会开放对应按钮，另一附件不受影响。格式检查不是远程存在性验证，上传后仍须实际下载确认。

更新官网文件后，在明确授权后推送更改并手动运行 `Publish Kanshan website`。再通过官网实际下载验证。绝不放置 ZIP/EXE 到 `website/` 或 Pages artifact。源码或 Release 更新不意味着网页自动发布。
