# 看山桌宠 · 知芽：官网预览与发布

本目录是独立的纯静态官网，不调用知识服务，不收集数据，不改变客户端或后端。页面文案依据项目 README、架构和实际代码；网页互动是本地演示，不是在线桌宠客户端。没有 React、NPM、外部字体、CDN 或新增生产依赖。

## 本地预览

在仓库根目录双击 `website/index.html`，或执行：

```powershell
Start-Process (Resolve-Path website/index.html).Path
```

页面资源使用相对路径，支持 `file://` 预览及 GitHub Pages 项目子路径。浏览器可点击首屏看山、暂停动画、体验六步知识回路、点击或拖动饼干、切换 4 套装扮。减少动态效果系统设置会默认使用首帧静态图。

## 视觉素材及权限

素材来源只限当前仓库：`assets/pets/` 为选取的真实 GIF 与从首帧提取的静态 PNG；`assets/screens/overview.webp` 来自原 README 主界面实录（较早界面）；`shelf.png` 来自书架原生 Qt 合成笔记验收截图；`question.png`、`answer.png`、`recall.png` 由当前 Qt 控件在隔离环境用合成问题和笔记重新截取。未收集用户截图、实际对话、本地数据库或凭据。示意书房和网页书架为自绘 CSS 装饰，并非客户端截图。

素材仅用于本地参赛页面审查。发布到公开 GitHub 仓库、Pages 或 Releases 之前必须核实对应角色、素材和模型的展示与分发权限；版权声明不等于授权。未确认时不要将这些展示素材或含有它们的发行包公开上传。本站不声明知乎官方身份，也不为角色资产授予开源许可。

## Pages 发布

1. 确认官网视觉、素材发布权限及公开仓库秘密信息检查；创建或选择实际 GitHub 仓库，并在得到明确授权后上传源码（不要把 `build/`、`dist/`、密钥、用户数据上传）。
2. 在 GitHub 仓库 `Settings` → `Pages` → `Build and deployment` → `Source` 选择 **GitHub Actions**。不选择 `Deploy from a branch`。
3. 切换 `Actions` → `Publish Kanshan website` → `Run workflow`，选择实际默认分支并执行。首次与后续发布均由手动触发，避免首次推送即公开页面。
4. 确认 build/deploy 两个 job 都成功；在 `Settings` → `Pages` 的 **Visit site** 或部署 job 中取得实际 HTTPS 地址。普通项目站点地址为 `https://<owner>.github.io/<repo>/`（以 GitHub 实际输出为准）。
5. 用无登录、无代理的 Windows 和移动设备验证访问、截图资源及真实下载链接，再将官网 HTTPS 地址填入知乎黑客松作品链接。国内访问不保证，提前确认评委网络体验。

工作流调用 `build_pages.py` 只复制固定白名单页面与媒体文件。自动注入实际仓库 URL，故未创建远程仓库时本地不会出现假链接。发布材料、测试脚本、源码、后端、发行二进制均不进入 Pages artifact。可本地演练（输出目录必须不存在）：

```powershell
python website/build_pages.py --output .scratch/pages-preview
```

## Releases 发布准备

见 [发行准备清单](release/PUBLISH.md)、[v1.0.0 实际发行准备稿](release/v1.0.0.md) 与 [Release Notes 模板](release/RELEASE_NOTES_TEMPLATE.md)。`site-config.js` 已登记 198.35 MiB 的便携 ZIP 和 174.70 MiB 的安装器 EXE（均为 `prepared`）。两种附件独立配置，只有实际发布并确认相应下载地址后才开放下载。

## 本地检查与人工验收

```powershell
python -m unittest discover -s website/tests -p test_static.py -v
node --check website/app.js
node website/tests/check_app.cjs
```

2026-12-06：静态资源/锚点、图片替代文字和尺寸、单 H1、Pages 白名单与仓库上下文、首屏对话不遮挡角色的 4 项测试通过；JavaScript DOM 替身验证点击、暂停、减少动态效果、六阶段循环、投喂点击与拖放事件、装扮切换、便携版与安装器独立发行配置及无效地址拦截，全部通过。29 个允许部署的文件已本地暂存；所有展示媒体可解码，总媒体量约 2.8 MB。新 Python 构建及测试文件 Ruff 检查和格式检查通过。

按 [Vercel Web Interface Guidelines](https://github.com/vercel-labs/web-interface-guidelines) 原始规则审查：使用语义按钮和链接、可见键盘焦点、跳过导航、标题层级、图片 alt/尺寸/懒加载、可暂停 GIF、系统减少动态效果设置、触屏/键盘投喂替代操作、响应式 CSS 与无外部 CDN。原有 GIF 保留，因为需要真实角色透明帧并可用静态图暂停。此处为规则审查和静态检查，不等同于真实浏览器无障碍认证。

当前环境的 Edge/Playwright 自动启动超时，Qt WebEngine 启动失败；无法取得真实网页渲染截图或宣称 320px/390px/桌面实际视觉验收通过。已向 Windows 默认浏览器发送打开本地 HTML 的请求；请在正常浏览器按以下最短路径验收：

1. 首屏检查排版、角色是否清晰，点击看山触发反馈，暂停/恢复动画。
2. 滚动至知识成长，点击六阶段，投喂步骤分别点击饼干和拖到看山，确认新书出现、可回忆和重新探索。
3. 选择圣诞或打工看山，回首屏确认装扮切换；检查真实截图清晰度。
4. 下载区显示 v1.0.0、便携版已打包待发布（198.35 MiB）、安装器版已打包待发布（174.70 MiB），两个下载按钮在实际发布前禁用，没有虚构下载地址。使用 Tab/Enter 走查全部交互。
5. 浏览器开发者工具切换到 390px 与 320px 宽度，检查无横向滚动、导航/文字/截图/按钮不裁切；启用系统减少动态效果检查静态图。

本轮未使用未实际安装的 Impeccable、Oil Motion 和 Web Design Guidelines Skill；以现有产品视觉和上游公开指南执行对应工作。shadcn/ui 不适用于本轮选择的无框架静态站。未修改业务代码、打包脚本或编译任务，未创建远程仓库、推送、部署、发布 Release。
