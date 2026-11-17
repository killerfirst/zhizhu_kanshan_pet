# 知乎看山截图桌宠

以刘看山为形象的 Windows 桌面陪伴与知识辅助项目。Phase 00 架构设计已审查通过；当前仓库处于工程初始化阶段，业务功能尚未实现。

## 环境

- Windows 目标平台
- Python 3.12（由 `.python-version` 指定）
- uv

安装 Python 3.12 后，在仓库根目录同步锁定依赖：

```powershell
uv sync --locked
```

需要同步服务端依赖进行开发时，选择 workspace 中的后端包：

```powershell
uv sync --locked --package kanshan-pet-server
```

启动最小 PySide6 客户端入口：

```powershell
uv run --locked python -m kanshan_pet
```

运行基础检查：

```powershell
uv lock --check
uv sync --locked
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pytest -q
```

客户端包位于 `kanshan_pet/`，FastAPI 服务端包和独立依赖声明位于 `server/`。两者使用 uv workspace 和同一锁文件管理，但后续客户端发布配置不得把仅服务端需要的依赖打入桌面应用。

## 项目文档

- `AGENTS.md`：项目工程约束与协作纪律
- `CONTEXT.md`：产品背景、术语和当前范围
- `ROADMAP.md`：阶段目标与依赖
- `docs/INDEX.md`：设计和技术文档入口
- `docs/ARCHITECTURE.md`：已批准详细架构及尚未解决的验证项

本仓库不包含知乎密钥、真实截图或用户 OCR 内容。知乎服务接口尚待核实；在确认接口和隐私策略前，不会实现真实外部问答调用。

## 目录速查

- `kanshan_pet/`：桌面客户端包；`__main__.py` 是启动入口，`app.py` 是最小 PySide6 应用入口。
- `server/kanshan_api/`：FastAPI 服务端包骨架；问答 API 尚未实现。
- `tests/`：pytest 测试。
- `docs/`：架构设计、技术路线和文档索引。
- `pyproject.toml` / `server/pyproject.toml`：客户端/服务端依赖与工具配置；`uv.lock` 统一锁定解析结果。

完整目录职责见 `docs/ARCHITECTURE.md` 第 9 节。
