# 客户端字体

把需要随客户端分发的字体文件（`.ttf` / `.otf`）放到本目录，启动时由
`desktop_theme.install_application_font` 自动注册并设为默认字体。

当前目标字体为 **HarmonyOS Sans SC**（中文字族名 `HarmonyOS Sans SC`）。

- 字体文件缺失时，客户端自动回退到系统已安装的同名字体，再回退到系统默认字体，不影响启动。
- HarmonyOS Sans 为华为发布的字体，纳入仓库和发行包前请先核对许可，确认允许随本项目分发
  （尤其比赛公开仓库与 Release 附件）。许可确认后请更新仓库根目录的 `THIRD_PARTY_NOTICES.md`。
