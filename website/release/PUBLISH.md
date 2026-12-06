# Windows x64 发布流程（未发布）

已收到第一版便携 ZIP 和安装器 EXE，并通过 ZIP 完整性检查、文件清单检查、安装器 PE 文件头及双份 SHA256 校验：见 [v1.0.0 实际发行准备稿](v1.0.0.md)。当前 Git 仓库尚无远程地址，未创建远程 Release；正式发行仍需客户端人工/干净机器验收、安装及卸载验收、权限确认及实际上传。

## 1. 发行门槛

- 候选必须是 `packaging/build_windows.ps1` 实际输出的 `dist/portable/KanshanPet-*` 目录，且编译 Worker IPC 冒烟成功；复查 [正式打包记录](../../docs/reports/phase06-windows-packaging.md)。
- 检查 `KanshanPet.exe`、其完整 DLL/Qt 资源、`kanshan_pet/assets`、`worker/KanshanOCR.exe`、Worker 随包的三个 ONNX 模型、`knowledge_service.json`、第三方许可声明。包括构建生成的其他必需文件，不能手工挑选主 EXE 代替整个目录。
- 核对服务地址无密钥，正式远程服务优先 HTTPS；不含 FastAPI/Uvicorn、服务端源码、知乎凭据、数据库、截图或开发者配置。检查压缩内容及许可证，确认角色、素材和模型的分发权。
- 在无 Python 的干净 Windows x64 机器启动，验证互动、装扮、截图/真实 OCR、问答/追问、投喂、书架、退出及 Worker 回收；记录实际 Windows 版本、后端状态和限制。待用户人工同意后才可称为发行版。

## 2. 压缩与校验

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

## 3. 创建正式 Release（需要用户授权）

1. GitHub 项目仓库 → `Releases` → `Draft a new release`。
2. 创建实际版本标签 `v1.0.0` 并选择对应已验收的提交；使用 [实际发行准备稿](v1.0.0.md)，补齐待验收信息。
3. 上传 `dist/portable/KanShanPet-v1.0.0-windows-x64-Portable.zip`、`dist/installer/KanshanPet-v1.0.0-Windows-x64-Setup.exe` 及两者的 `.sha256`，以同一 Release 的四个 Assets 发布；保留两个下载版本，不相互覆盖。GitHub 自动生成的 Source code ZIP 不是 Windows 客户端。
4. 审核发布对象、资产授权、实际文件大小和散列，然后发布 Release；复制 **附件的下载链接**，不是源代码 ZIP 或 Release 页面地址。
5. 无登录浏览器下载附件、核对 SHA256，完整解压运行一次；国内备用网盘只允许经实际上传和验证的同一发行文件。没有备用渠道时保持为空。

## 4. 配置官网

编辑 `website/site-config.js` 的 `release.artifacts.portable` 和 `release.artifacts.installer` 对象。两者共享 `release.version`（即 Release 标签）；两个产物的 `fileName`、`sizeBytes`、`sizeLabel`、`sha256` 均已填写，状态均为 `prepared`。每个附件仅在实际发布并确认可下载后，将其 `status` 改为 `published`、填写实际 `downloadUrl`（同一 GitHub 仓库、标签、文件名），可选 `mirrorUrl`。本地预览需要时也可填写实际 `repositoryUrl`；部署时默认由工作流生成。官网会验证 HTTPS、同仓库精确附件路径、对应扩展名、版本、大小字段和 SHA256 格式；条件不齐不会开放对应按钮，另一附件不受影响。格式检查不是远程存在性验证，上传后仍须实际下载确认。

更新官网文件后，在明确授权后推送更改并手动运行 `Publish Kanshan website`。再通过官网实际下载验证。绝不放置 ZIP/EXE 到 `website/` 或 Pages artifact。源码或 Release 更新不意味着网页自动发布。
