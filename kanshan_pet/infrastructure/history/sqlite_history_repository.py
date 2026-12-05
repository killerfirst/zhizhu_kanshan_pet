"""SQLite metadata and lossless PNG persistence for screenshot history."""

from __future__ import annotations

import logging
import os
import re
import sqlite3
import threading
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unicodedata import normalize

from PySide6.QtGui import QImage

from kanshan_pet.domain.conversation import note_source_digest, note_text
from kanshan_pet.domain.history import (
    KnowledgeNote,
    NoteMatch,
    QuestionTurn,
    ScreenshotHistoryItem,
    ScreenshotId,
)
from kanshan_pet.domain.memory import matching_excerpt, recall_terms

logger = logging.getLogger(__name__)
RETENTION = timedelta(days=90)
MANAGED_IMAGE = re.compile(r"[0-9a-f]{32}\.(png|tmp|delete)")


def _search_tokens(text: str) -> str:
    # SQLite's unicode61 treats consecutive Han characters as one word. Give
    # each searchable character its own token so MATCH phrases also find 短词.
    return " ".join(f"u{ord(c):x}" for c in normalize("NFKC", text).casefold() if c.isalnum())


class SqliteHistoryRepository:
    """Thread-confined repository; construct and use it in one worker thread."""

    def __init__(self, data_dir: Path, *, clock: Callable[[], datetime] | None = None) -> None:
        self._owner_thread = threading.get_ident()
        self._clock = clock or (lambda: datetime.now(UTC))
        self._data_dir = Path(data_dir)
        self._screenshots_dir = self._data_dir / "screenshots"
        self._screenshots_dir.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(self._data_dir / "history.sqlite3")
        self._note_index_dirty = True
        try:
            self._connection.execute("PRAGMA foreign_keys = ON")
            self._migrate()
            self._recover_files()
            self._prune_expired()
        except Exception:
            self._connection.close()
            raise

    def _migrate(self) -> None:
        connection = self._connection
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0, 1):
                raise sqlite3.DatabaseError("不支持的历史数据库版本")
            if connection.execute("PRAGMA quick_check").fetchone() != ("ok",):
                raise sqlite3.DatabaseError("历史数据库完整性检查失败")
            if version == 0:
                has_screenshots = connection.execute(
                    "SELECT 1 FROM sqlite_schema WHERE type = 'table' AND name = 'screenshots'"
                ).fetchone()
                if not has_screenshots and any(
                    MANAGED_IMAGE.fullmatch(path.name) for path in self._screenshots_dir.iterdir()
                ):
                    raise sqlite3.DatabaseError("历史数据库缺少截图记录，已保留原图")
                connection.execute(
                    """CREATE TABLE IF NOT EXISTS screenshots (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    relative_path TEXT NOT NULL UNIQUE,
                    width INTEGER NOT NULL CHECK(width > 0),
                    height INTEGER NOT NULL CHECK(height > 0)
                )"""
                )
                connection.execute("""
                    CREATE TABLE question_turns (
                        id INTEGER PRIMARY KEY,
                        screenshot_id TEXT NOT NULL REFERENCES screenshots(id) ON DELETE CASCADE,
                        question TEXT NOT NULL, answer TEXT NOT NULL,
                        material TEXT NOT NULL, intent TEXT NOT NULL
                    )
                """)
                connection.execute(
                    "CREATE INDEX turns_by_screenshot ON question_turns(screenshot_id, id)"
                )
                connection.execute("""
                    CREATE VIRTUAL TABLE question_search
                    USING fts5(question, answer, material, intent)
                """)
                connection.execute("""
                    CREATE TRIGGER delete_question_search AFTER DELETE ON question_turns BEGIN
                        DELETE FROM question_search WHERE rowid = OLD.id;
                    END
                """)
                connection.execute("""
                    CREATE TABLE notes (
                        id TEXT PRIMARY KEY, created_at TEXT NOT NULL,
                        text TEXT NOT NULL CHECK(length(text) > 0),
                        source_digest TEXT NOT NULL UNIQUE
                    )
                """)
                connection.execute("PRAGMA user_version = 1")
            # Validate the current schema before recovery may touch the original files.
            for query in (
                "SELECT id, created_at, relative_path, width, height FROM screenshots LIMIT 0",
                "SELECT screenshot_id, question, answer, material, intent "
                "FROM question_turns LIMIT 0",
                "SELECT question, answer, material, intent FROM question_search LIMIT 0",
                "SELECT id, created_at, text, source_digest FROM notes LIMIT 0",
            ):
                connection.execute(query)
            if not connection.execute(
                "SELECT 1 FROM sqlite_schema WHERE type = 'trigger' "
                "AND name = 'delete_question_search'"
            ).fetchone():
                raise sqlite3.DatabaseError("历史数据库缺少索引清理规则")

    def _check_thread(self) -> None:
        if threading.get_ident() != self._owner_thread:
            raise RuntimeError("history repository must be used from its owning thread")

    def _now(self) -> datetime:
        now = self._clock()
        if now.tzinfo is None:
            raise ValueError("clock must return timezone-aware datetime")
        return now.astimezone(UTC)

    def _image_path(self, relative_path: str) -> Path:
        parts = relative_path.split("/")
        if (
            len(parts) != 2
            or parts[0] != "screenshots"
            or not re.fullmatch(r"[0-9a-f]{32}\.png", parts[1])
        ):
            raise ValueError("screenshot path is not a managed PNG path")
        candidate = (self._data_dir / Path(*relative_path.split("/"))).resolve()
        root = self._screenshots_dir.resolve()
        if candidate.parent != root or candidate.suffix.lower() != ".png":
            raise ValueError("screenshot path is outside the screenshot directory")
        return candidate

    def _recover_files(self) -> None:
        referenced = {
            row[0] for row in self._connection.execute("SELECT relative_path FROM screenshots")
        }
        for path in self._screenshots_dir.iterdir():
            if not MANAGED_IMAGE.fullmatch(path.name):
                continue
            if path.name.endswith(".tmp"):
                path.unlink(missing_ok=True)
            elif path.name.endswith(".delete"):
                original = path.with_suffix(".png")
                relative_path = f"screenshots/{original.name}"
                if relative_path in referenced and not original.exists():
                    os.replace(path, original)
                else:
                    path.unlink(missing_ok=True)
            elif path.suffix.lower() == ".png" and f"screenshots/{path.name}" not in referenced:
                path.unlink(missing_ok=True)

    def save_screenshot(
        self,
        image: QImage,
        captured_at: datetime | None = None,
        screenshot_id: ScreenshotId | None = None,
    ) -> ScreenshotId:
        self._check_thread()
        if image.isNull():
            raise ValueError("cannot save a null screenshot")
        self._prune_expired()
        screenshot_id = screenshot_id or ScreenshotId(uuid.uuid4().hex)
        relative_path = f"screenshots/{screenshot_id.value}.png"
        destination = self._image_path(relative_path)
        temporary = destination.with_suffix(".tmp")
        timestamp = captured_at or self._now()
        if timestamp.tzinfo is None:
            raise ValueError("captured_at must be timezone-aware")
        timestamp = timestamp.astimezone(UTC)
        try:
            encoded = image.save(str(temporary), "PNG")
        except Exception:
            temporary.unlink(missing_ok=True)
            raise
        if not encoded:
            temporary.unlink(missing_ok=True)
            raise OSError("failed to encode screenshot as PNG")
        installed = False
        try:
            if destination.exists():
                raise FileExistsError("generated screenshot ID already exists")
            os.replace(temporary, destination)
            installed = True
            with self._connection:
                self._connection.execute(
                    "INSERT INTO screenshots VALUES (?, ?, ?, ?, ?)",
                    (
                        screenshot_id.value,
                        timestamp.isoformat(),
                        relative_path,
                        image.width(),
                        image.height(),
                    ),
                )
        except Exception:
            if installed:
                destination.unlink(missing_ok=True)
            temporary.unlink(missing_ok=True)
            raise
        return screenshot_id

    def list_screenshots(
        self, limit: int = 100, query: str = ""
    ) -> tuple[ScreenshotHistoryItem, ...]:
        self._check_thread()
        if limit <= 0:
            return ()
        self._prune_expired()
        where = ""
        params: tuple = (limit,)
        if query.strip():
            tokens = _search_tokens(query)
            if not tokens:
                return ()
            where = """
                WHERE id IN (
                    SELECT screenshot_id FROM question_search
                    JOIN question_turns ON question_turns.id = question_search.rowid
                    WHERE question_search MATCH ?
                )
            """
            params = (f'"{tokens}"', limit)
        rows = self._connection.execute(
            f"""
            SELECT id, created_at, relative_path, width, height,
                coalesce((
                    SELECT substr(
                        coalesce(nullif(question, ''), nullif(intent, ''), material), 1, 65
                    )
                    FROM question_turns WHERE screenshot_id = screenshots.id ORDER BY id LIMIT 1
                ), ''),
                (SELECT count(*) FROM question_turns WHERE screenshot_id = screenshots.id)
            FROM screenshots {where}
            ORDER BY created_at DESC, id DESC LIMIT ?
            """,
            params,
        ).fetchall()
        has_notes = self._connection.execute("SELECT 1 FROM notes LIMIT 1").fetchone() is not None
        items = []
        for row in rows:
            screenshot_id = ScreenshotId(row[0])
            fed = False
            if has_notes and row[-1]:
                turns = self._read_turns(screenshot_id)
                fed = bool(turns) and self.has_note(
                    note_source_digest(screenshot_id, note_text(turns))
                )
            items.append(
                ScreenshotHistoryItem(
                    screenshot_id, datetime.fromisoformat(row[1]), *row[2:], fed=fed
                )
            )
        return tuple(items)

    def save_turn(self, screenshot_id: ScreenshotId, turn: QuestionTurn) -> None:
        self._check_thread()
        self._prune_expired()
        fields = (turn.question, turn.answer, turn.material, turn.intent)
        with self._connection:
            cursor = self._connection.execute(
                "INSERT INTO question_turns(screenshot_id, question, answer, material, intent) "
                "VALUES (?, ?, ?, ?, ?)",
                (screenshot_id.value, *fields),
            )
            self._connection.execute(
                "INSERT INTO question_search(rowid, question, answer, material, intent) "
                "VALUES (?, ?, ?, ?, ?)",
                (cursor.lastrowid, *map(_search_tokens, fields)),
            )

    def load_turns(self, screenshot_id: ScreenshotId) -> tuple[QuestionTurn, ...]:
        self._check_thread()
        self._prune_expired()
        return self._read_turns(screenshot_id)

    def _read_turns(self, screenshot_id: ScreenshotId) -> tuple[QuestionTurn, ...]:
        return tuple(
            QuestionTurn(*row)
            for row in self._connection.execute(
                "SELECT question, answer, material, intent FROM question_turns "
                "WHERE screenshot_id = ? ORDER BY id",
                (screenshot_id.value,),
            )
        )

    def has_note(self, source_digest: str) -> bool:
        self._check_thread()
        return (
            self._connection.execute(
                "SELECT 1 FROM notes WHERE source_digest = ?", (source_digest,)
            ).fetchone()
            is not None
        )

    def save_note(self, note_id: str, text: str, source_digest: str) -> None:
        self._check_thread()
        with self._connection:
            self._connection.execute(
                "INSERT INTO notes VALUES (?, ?, ?, ?)",
                (note_id, self._now().isoformat(), text, source_digest),
            )
        self._note_index_dirty = True

    def search_notes(self, query: str) -> tuple[NoteMatch, ...]:
        self._check_thread()
        terms = recall_terms(query)
        if not terms:
            return ()
        # The connection-local index is rebuilt lazily from real notes. Old
        # databases need no migration and a recall failure cannot prevent Q&A.
        if self._note_index_dirty:
            with self._connection:
                self._connection.execute(
                    "CREATE VIRTUAL TABLE IF NOT EXISTS temp.note_search "
                    "USING fts5(note_id UNINDEXED, body)"
                )
                self._connection.execute("DELETE FROM temp.note_search")
                self._connection.executemany(
                    "INSERT INTO temp.note_search VALUES (?, ?)",
                    (
                        (note_id, _search_tokens(text))
                        for note_id, text in self._connection.execute("SELECT id, text FROM notes")
                    ),
                )
            self._note_index_dirty = False
        expression = " OR ".join(f'"{_search_tokens(term)}"' for term in terms)
        rows = self._connection.execute(
            "SELECT notes.id, created_at, text FROM temp.note_search "
            "JOIN notes ON notes.id = note_search.note_id "
            "WHERE note_search MATCH ? ORDER BY bm25(note_search), created_at DESC LIMIT 3",
            (expression,),
        )
        return tuple(
            NoteMatch(
                KnowledgeNote(note_id, datetime.fromisoformat(created_at), text),
                matching_excerpt(text, terms),
            )
            for note_id, created_at, text in rows
        )

    def list_notes(self) -> tuple[KnowledgeNote, ...]:
        self._check_thread()
        return tuple(
            KnowledgeNote(row[0], datetime.fromisoformat(row[1]), row[2])
            for row in self._connection.execute(
                "SELECT id, created_at, text FROM notes ORDER BY created_at DESC, id DESC"
            )
        )

    def delete_note(self, note_id: str) -> bool:
        self._check_thread()
        with self._connection:
            cursor = self._connection.execute("DELETE FROM notes WHERE id = ?", (note_id,))
        self._note_index_dirty = True
        return cursor.rowcount == 1

    def load_original(self, screenshot_id: ScreenshotId) -> QImage | None:
        self._check_thread()
        row = self._connection.execute(
            "SELECT relative_path FROM screenshots WHERE id = ?", (screenshot_id.value,)
        ).fetchone()
        if row is None:
            return None
        path = self._image_path(row[0])
        image = QImage(str(path))
        return None if image.isNull() else image

    def delete_screenshot(self, screenshot_id: ScreenshotId) -> bool:
        self._check_thread()
        row = self._connection.execute(
            "SELECT relative_path FROM screenshots WHERE id = ?", (screenshot_id.value,)
        ).fetchone()
        if row is None:
            return False
        path = self._image_path(row[0])
        tombstone = path.with_suffix(".delete")
        if path.exists():
            os.replace(path, tombstone)
        try:
            with self._connection:
                self._connection.execute(
                    "DELETE FROM screenshots WHERE id = ?", (screenshot_id.value,)
                )
        except Exception:
            if tombstone.exists():
                os.replace(tombstone, path)
            raise
        try:
            tombstone.unlink(missing_ok=True)
        except OSError as exc:
            logger.exception("could not remove deleted screenshot file %s", tombstone)
            raise OSError("screenshot metadata was deleted but image cleanup failed") from exc
        return True

    def delete_all_screenshots(self) -> int:
        """Clear every screenshot, not just the currently displayed page or query."""
        self._check_thread()
        moved: list[tuple[Path, Path]] = []
        tombstones: list[Path] = []
        try:
            with self._connection:
                self._connection.execute("BEGIN IMMEDIATE")
                paths = [
                    self._image_path(row[0])
                    for row in self._connection.execute("SELECT relative_path FROM screenshots")
                ]
                for path in paths:
                    tombstone = path.with_suffix(".delete")
                    if path.exists():
                        if tombstone.exists():
                            raise OSError("screenshot already has a deletion recovery file")
                        os.replace(path, tombstone)
                        moved.append((path, tombstone))
                    tombstones.append(tombstone)
                # Foreign keys and the existing delete trigger remove turns and FTS rows.
                count = self._connection.execute("DELETE FROM screenshots").rowcount
        except Exception:
            for path, tombstone in reversed(moved):
                try:
                    os.replace(tombstone, path)
                except OSError:
                    # Keep a recovery file rather than destroying the original on failure.
                    logger.exception("could not restore screenshot %s", path)
            raise

        cleanup_error = None
        for tombstone in tombstones:
            try:
                tombstone.unlink(missing_ok=True)
            except OSError as exc:
                cleanup_error = exc
                logger.exception("could not remove deleted screenshot file %s", tombstone)
        if cleanup_error is not None:
            raise OSError(
                "screenshot metadata was deleted but image cleanup failed"
            ) from cleanup_error
        return count

    def _prune_expired(self) -> None:
        expiry = (self._now() - RETENTION).isoformat()
        rows = self._connection.execute(
            "SELECT id FROM screenshots WHERE created_at < ?", (expiry,)
        ).fetchall()
        for (record_id,) in rows:
            self.delete_screenshot(ScreenshotId(record_id))

    def close(self) -> None:
        self._check_thread()
        self._connection.close()
