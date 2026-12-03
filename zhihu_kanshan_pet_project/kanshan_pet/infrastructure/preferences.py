"""Validated local JSON preferences for the desktop pet."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import QStandardPaths


@dataclass(frozen=True)
class PetPreferences:
    active_outfit: str = "classic"
    idle_variant: int = 0
    idle_actions_enabled: bool = True


@dataclass(frozen=True)
class PreferenceLoadResult:
    preferences: PetPreferences
    status: str


class PreferenceSaveError(OSError):
    """The current session may continue, but its preferences were not saved."""


_FIELDS = frozenset({"schema_version", "active_outfit", "idle_variant", "idle_actions_enabled"})


class PreferenceStore:
    def __init__(self, path: Path | None = None) -> None:
        if path is None:
            data_dir = QStandardPaths.writableLocation(
                QStandardPaths.StandardLocation.AppLocalDataLocation
            )
            path = Path(data_dir) / "preferences.json"
        self.path = Path(path)

    def load(self) -> PreferenceLoadResult:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return PreferenceLoadResult(PetPreferences(), "missing")
        except OSError:
            return PreferenceLoadResult(PetPreferences(), "unreadable")
        except (ValueError, UnicodeError):
            return PreferenceLoadResult(PetPreferences(), "corrupt")
        if not isinstance(raw, dict):
            return PreferenceLoadResult(PetPreferences(), "corrupt")
        if raw.get("schema_version") != 1 or type(raw.get("schema_version")) is not int:
            if type(raw.get("schema_version")) is int and raw["schema_version"] > 1:
                return PreferenceLoadResult(PetPreferences(), "unsupported")
            return PreferenceLoadResult(PetPreferences(), "corrupt")
        if (
            set(raw) != _FIELDS
            or not isinstance(raw["active_outfit"], str)
            or not raw["active_outfit"]
            or type(raw["idle_variant"]) is not int
            or raw["idle_variant"] < 0
            or type(raw["idle_actions_enabled"]) is not bool
        ):
            return PreferenceLoadResult(PetPreferences(), "corrupt")
        return PreferenceLoadResult(
            PetPreferences(raw["active_outfit"], raw["idle_variant"], raw["idle_actions_enabled"]),
            "ok",
        )

    def save(self, preferences: PetPreferences) -> None:
        if (
            type(preferences.active_outfit) is not str
            or not preferences.active_outfit
            or type(preferences.idle_variant) is not int
            or preferences.idle_variant < 0
            or type(preferences.idle_actions_enabled) is not bool
        ):
            raise PreferenceSaveError("invalid preferences")
        status = self.load().status
        if status in {"unsupported", "unreadable"}:
            raise PreferenceSaveError(f"refusing to overwrite {status} preferences")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if status == "corrupt":
                self._backup_corrupt()
            payload = {
                "schema_version": 1,
                "active_outfit": preferences.active_outfit,
                "idle_variant": preferences.idle_variant,
                "idle_actions_enabled": preferences.idle_actions_enabled,
            }
            temp_path: Path | None = None
            try:
                with tempfile.NamedTemporaryFile(
                    mode="w",
                    encoding="utf-8",
                    dir=self.path.parent,
                    prefix=f"{self.path.name}.",
                    suffix=".tmp",
                    delete=False,
                ) as temp:
                    temp_path = Path(temp.name)
                    json.dump(payload, temp, ensure_ascii=False, indent=2)
                    temp.flush()
                    os.fsync(temp.fileno())
                os.replace(temp_path, self.path)
            finally:
                if temp_path is not None:
                    temp_path.unlink(missing_ok=True)
        except OSError as exc:
            raise PreferenceSaveError(f"preferences could not be saved: {exc}") from exc

    def _backup_corrupt(self) -> None:
        backup = self.path.with_name(
            f"{self.path.name}.corrupt-{datetime.now(UTC):%Y%m%d%H%M%S%f}-{uuid4().hex[:8]}"
        )
        try:
            with self.path.open("rb") as source, backup.open("xb") as target:
                shutil.copyfileobj(source, target)
                target.flush()
                os.fsync(target.fileno())
        except OSError:
            backup.unlink(missing_ok=True)
            raise
