"""Resolve source and Windows standalone runtime paths without using the CWD."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

DEFAULT_KNOWLEDGE_URL = "http://127.0.0.1:8000"
OCR_MODELS = {
    "Det.model_path": "PP-OCRv6_det_small.onnx",
    "Cls.model_path": "ch_ppocr_mobile_v2.0_cls_mobile.onnx",
    "Rec.model_path": "PP-OCRv6_rec_small.onnx",
}


def distribution_root() -> Path | None:
    """Nuitka standalone executables live beside their own runtime files."""
    try:
        __compiled__  # noqa: F821
    except NameError:
        return None
    return Path(sys.executable).resolve().parent


def worker_command() -> tuple[str, list[str]]:
    root = distribution_root()
    if root is not None:
        return str(root / "worker" / "KanshanOCR.exe"), []
    return sys.executable, ["-m", "kanshan_pet.ocr.worker_main"]


def knowledge_base_url(explicit: str | None = None) -> str:
    """Resolve the service address without putting credentials in client config."""
    override = explicit or os.getenv("KNOWLEDGE_API_BASE_URL")
    if override is not None:
        return override.rstrip("/")
    root = distribution_root()
    config_path = (
        root / "knowledge_service.json"
        if root is not None
        else Path(__file__).resolve().parents[2] / "packaging" / "knowledge_service.json"
    )
    try:
        config = json.loads(config_path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return DEFAULT_KNOWLEDGE_URL
    except (OSError, ValueError) as exc:
        raise ValueError("invalid knowledge service configuration") from exc
    if not isinstance(config, dict) or not isinstance(config.get("base_url"), str):
        raise ValueError("invalid knowledge service configuration")
    allow_insecure_http = config.get("allow_insecure_http", False)
    if not isinstance(allow_insecure_http, bool):
        raise ValueError("invalid knowledge service configuration")
    url = config["base_url"].strip().rstrip("/")
    try:
        parsed = urlsplit(url)
        _ = parsed.port
        valid = (
            bool(parsed.hostname)
            and not any(ch.isspace() for ch in url)
            and parsed.username is None
            and parsed.password is None
            and not (parsed.query or parsed.fragment)
            and (
                parsed.scheme == "https"
                or (
                    parsed.scheme == "http"
                    and (
                        allow_insecure_http or parsed.hostname in {"localhost", "127.0.0.1", "::1"}
                    )
                )
            )
        )
    except ValueError:
        valid = False
    if not valid:
        raise ValueError("invalid knowledge service configuration")
    return url


def packaged_model_parameters() -> dict[str, str]:
    root = distribution_root()
    if root is None:
        return {}
    models = root / "rapidocr" / "models"
    paths = {key: models / filename for key, filename in OCR_MODELS.items()}
    if any(not path.is_file() or path.stat().st_size == 0 for path in paths.values()):
        raise FileNotFoundError("required bundled OCR model missing")
    return {key: str(path) for key, path in paths.items()}
