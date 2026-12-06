"""Load server-local Zhihu access secrets without exposing their values."""

from __future__ import annotations

import json
from pathlib import Path

MAX_SECRETS = 5


class SecretConfigurationError(ValueError):
    """A sanitized error describing an invalid local secret configuration."""


def _default_secret_file(package_dir: Path | None = None) -> Path:
    """Prefer .secrets/ inside the deployed package directory.

    A flat deployment keeps the package itself as the project directory, while
    the source layout places .secrets/ one level above the package. Both are
    supported; the legacy location remains the fallback when neither exists.
    """
    package_dir = package_dir or Path(__file__).resolve().parents[1]
    for directory in (package_dir, package_dir.parent):
        candidate = directory / ".secrets" / "zhihu-agent-secrets.json"
        if candidate.is_file():
            return candidate
    return package_dir.parent / ".secrets" / "zhihu-agent-secrets.json"


class SecretStore:
    def __init__(self, path: Path | None = None) -> None:
        self._path = path or _default_secret_file()

    def load(self) -> tuple[str, ...]:
        try:
            contents = self._path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return ()
        except OSError as exc:
            raise SecretConfigurationError("无法读取服务端 Secret 配置文件。") from exc
        except UnicodeDecodeError:
            raise SecretConfigurationError("服务端 Secret 配置文件编码无效。") from None

        try:
            payload = json.loads(contents)
        except json.JSONDecodeError:
            raise SecretConfigurationError("服务端 Secret 配置文件格式无效。") from None

        if not isinstance(payload, dict) or set(payload) != {"secrets"}:
            raise SecretConfigurationError("服务端 Secret 配置结构无效。")
        secrets = payload["secrets"]
        if not isinstance(secrets, list):
            raise SecretConfigurationError("服务端 Secret 列表格式无效。")
        if len(secrets) > MAX_SECRETS:
            raise SecretConfigurationError("服务端 Secret 数量不能超过 5 个。")
        if any(not isinstance(secret, str) or not secret.strip() for secret in secrets):
            raise SecretConfigurationError("服务端 Secret 列表含有无效项目。")
        if len(set(secrets)) != len(secrets):
            raise SecretConfigurationError("服务端 Secret 列表不能包含重复项目。")
        return tuple(secrets)
