"""List, read and search memos backed by a single-file stdlib SQLite FTS5 cache.

Each call takes at most one read-only snapshot of Apple's ``CloudRecordings.db`` and updates
only new or changed recordings in ``<cache>/index.sqlite`` (mode 0600 inside a 0700 directory).
"""
from __future__ import annotations

import os
import re
import sqlite3
from datetime import datetime
from pathlib import Path

from . import export
from .library import DEFAULT_LIBRARY, Recording, read_recordings
from .tsrp import Word, extract, words_from_payload

DEFAULT_CACHE = Path(os.environ.get("MURMURS_CACHE") or Path.home() / "Library/Caches/murmurs")
INDEX_NAME = "index.sqlite"
INDEX_SCHEMA = "3"
_TIMESTAMP_PREFIX = re.compile(r"^\[(?:(\d+):)?(\d+):(\d{2})\]\s*")
_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class MemoNotFound(LookupError):
    pass


def _validate_date(value: str | None, name: str) -> str | None:
    if value is None:
        return None
    if not _ISO_DATE.match(value):
        raise ValueError(f"{name} must be YYYY-MM-DD, got {value!r}")
    datetime.strptime(value, "%Y-%m-%d")
    return value


def _strip_timestamp(line: str) -> str:
    return _TIMESTAMP_PREFIX.sub("", line, count=1)


def _plain_text(text: str) -> str:
    return "\n".join(_strip_timestamp(ln) for ln in text.split("\n"))


def _fts_query(words: list[str], phrase: str | None) -> str:
    if phrase is not None:
        escaped = phrase.replace('"', '""')
        return f'"{escaped}"'
    return " AND ".join(f'"{w.replace(chr(34), chr(34) * 2)}"*' for w in words)


def _init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS memos (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            recorded_at TEXT NOT NULL,
            recorded_at_utc TEXT NOT NULL,
            duration_s REAL,
            folder TEXT,
            language TEXT,
            words INTEGER NOT NULL,
            audio_path TEXT,
            signature TEXT NOT NULL,
            has_transcript INTEGER NOT NULL,
            text TEXT
        );
        CREATE VIRTUAL TABLE IF NOT EXISTS memos_fts USING fts5(
            id UNINDEXED,
            title,
            plain_text,
            tokenize='unicode61'
        );
        """
    )
    conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('schema', ?)", (INDEX_SCHEMA,))


def _connect_index(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute("SELECT value FROM meta WHERE key = 'schema'").fetchone()
    except sqlite3.DatabaseError:
        row = None
    if row is None or row["value"] != INDEX_SCHEMA:
        conn.close()
        db_path.unlink(missing_ok=True)
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        _init_schema(conn)
        conn.commit()
    os.chmod(db_path, 0o600)
    return conn


class Store:
    def __init__(
        self,
        library: Path = DEFAULT_LIBRARY,
        cache: Path = DEFAULT_CACHE,
        include_deleted: bool = False,
    ):
        self.library = Path(library)
        self.cache = Path(cache)
        self.include_deleted = include_deleted

    @property
    def index_path(self) -> Path:
        return self.cache / INDEX_NAME

    def recordings(self) -> list[Recording]:
        return read_recordings(self.library, include_deleted=self.include_deleted)

    def _sync(self) -> tuple[list[Recording], dict]:
        """Single-snapshot refresh into ``<cache>/index.sqlite`` with stale-entry pruning."""
        export._check_non_overlapping(self.cache, self.library)
        recs = self.recordings()
        counts = {
            "recordings": len(recs),
            "in_range": len(recs),
            "no_audio_here": 0,
            "no_transcript": 0,
            "unreadable": 0,
            "unchanged": 0,
            "written": 0,
        }
        with export._dir_lock(self.cache, enabled=True):
            conn = _connect_index(self.index_path)
            try:
                existing = {
                    r["id"]: (r["signature"], bool(r["has_transcript"]))
                    for r in conn.execute("SELECT id, signature, has_transcript FROM memos")
                }
                live_ids = {rec.id for rec in recs}
                stale_ids = set(existing) - live_ids
                for stale_id in stale_ids:
                    conn.execute("DELETE FROM memos WHERE id = ?", (stale_id,))
                    conn.execute("DELETE FROM memos_fts WHERE id = ?", (stale_id,))

                for rec in recs:
                    if rec.path is None:
                        counts["no_audio_here"] += 1
                        sig = export.signature(rec)
                        prev = existing.get(rec.id)
                        if prev != (sig, False):
                            self._upsert_row(conn, rec, sig, None)
                        continue
                    try:
                        sig = export.signature(rec)
                    except OSError:
                        counts["unreadable"] += 1
                        continue
                    prev = existing.get(rec.id)
                    if prev == (sig, True):
                        counts["unchanged"] += 1
                        continue
                    if prev == (sig, False):
                        counts["no_transcript"] += 1
                        continue
                    try:
                        doc = export.build(rec)
                    except OSError:
                        counts["unreadable"] += 1
                        continue
                    if doc is None:
                        counts["no_transcript"] += 1
                        self._upsert_row(conn, rec, sig, None)
                        continue
                    counts["written"] += 1
                    self._upsert_row(conn, rec, sig, doc)
                conn.commit()
            finally:
                conn.close()
        return recs, counts

    @staticmethod
    def _upsert_row(conn: sqlite3.Connection, rec: Recording, sig: str, doc: dict | None) -> None:
        conn.execute("DELETE FROM memos_fts WHERE id = ?", (rec.id,))
        has_tx = 1 if doc is not None else 0
        text = doc["text"] if doc is not None else None
        conn.execute(
            """
            INSERT OR REPLACE INTO memos (
                id, title, recorded_at, recorded_at_utc, duration_s, folder,
                language, words, audio_path, signature, has_transcript, text
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rec.id,
                rec.title,
                rec.local_iso,
                rec.recorded_at.isoformat(timespec="seconds"),
                round(rec.duration_s, 1) if rec.duration_s is not None else None,
                rec.folder,
                doc["language"] if doc is not None else None,
                doc["words"] if doc is not None else 0,
                str(rec.path) if rec.path else None,
                sig,
                has_tx,
                text,
            ),
        )
        if text is not None:
            conn.execute(
                "INSERT INTO memos_fts (id, title, plain_text) VALUES (?, ?, ?)",
                (rec.id, rec.title, _plain_text(text)),
            )

    def refresh(self) -> dict:
        """Bring the SQLite FTS5 cache up to date and prune stale entries. Returns counts."""
        _, counts = self._sync()
        return counts

    def _read_row(self, rec_id: str) -> dict | None:
        if not self.index_path.exists():
            return None
        try:
            conn = _connect_index(self.index_path)
        except sqlite3.DatabaseError:
            return None
        try:
            row = conn.execute("SELECT * FROM memos WHERE id = ?", (rec_id,)).fetchone()
            return dict(row) if row is not None and row["has_transcript"] else None
        finally:
            conn.close()

    def _read_all_docs(self) -> dict[str, dict]:
        if not self.index_path.exists():
            return {}
        conn = _connect_index(self.index_path)
        try:
            return {
                r["id"]: dict(r)
                for r in conn.execute("SELECT * FROM memos WHERE has_transcript = 1")
            }
        finally:
            conn.close()

    def list(
        self,
        since: str | None = None,
        until: str | None = None,
        title: str | None = None,
        folder: str | None = None,
        limit: int = 25,
        offset: int = 0,
        refresh: bool = True,
    ) -> dict:
        """Newest first. Dates are YYYY-MM-DD in the recording's local time."""
        since = _validate_date(since, "since")
        until = _validate_date(until, "until")
        recs = self._sync()[0] if refresh else self.recordings()
        docs = self._read_all_docs()
        rows = []
        for rec in reversed(recs):
            day = rec.local_iso[:10]
            if (since and day < since) or (until and day > until):
                continue
            if title and title.lower() not in rec.title.lower():
                continue
            if folder and (rec.folder or "").lower() != folder.lower():
                continue
            rows.append(summary(rec, docs.get(rec.id)))
        return {"total": len(rows), "memos": rows[offset:offset + limit]}

    def _find_in(self, recs: list[Recording], memo: str) -> Recording:
        key = memo.strip().lower()
        hits = [r for r in recs if r.id == key] or [r for r in recs if len(key) >= 6 and r.id.startswith(key)]
        if len(hits) > 1:
            raise MemoNotFound(f"id prefix {memo!r} matches {len(hits)} memos; use more characters")
        if not hits:
            hits = [r for r in recs if r.title.lower() == key][-1:]
        if not hits:
            raise MemoNotFound(f"no memo with id or title {memo!r}")
        return hits[0]

    def find(self, memo: str) -> Recording:
        """By id, unique id prefix, or exact title (the newest wins on a title tie)."""
        return self._find_in(self.recordings(), memo)

    def get(
        self,
        memo: str,
        start_s: int | None = None,
        end_s: int | None = None,
        max_chars: int = 40000,
        offset_chars: int = 0,
    ) -> dict:
        """Metadata and transcript text. start_s/end_s keep only paragraphs starting in that
        span; long transcripts are paged with offset_chars and next_offset_chars."""
        recs, _ = self._sync()
        rec = self._find_in(recs, memo)
        doc = self._read_row(rec.id)
        out = summary(rec, doc)
        out["audio_path"] = str(rec.path) if rec.path else None
        out["speakers"] = "not identified"
        if doc is None:
            out["text"] = None
            return out
        out["recorded_at_utc"] = doc["recorded_at_utc"]
        out["language"] = doc["language"]
        lines = doc["text"].split("\n")
        if start_s is not None or end_s is not None:
            lines = [
                ln
                for ln in lines
                if (start_s or 0) <= line_seconds(ln) <= (end_s if end_s is not None else 10**9)
            ]
        text = "\n".join(lines)
        out["text"] = text[offset_chars:offset_chars + max_chars]
        if offset_chars + max_chars < len(text):
            out["next_offset_chars"] = offset_chars + max_chars
        return out

    def get_words(self, memo: str) -> tuple[Recording, list[Word]]:
        """Extract timed words directly from the audio file for subtitle (SRT/VTT) rendering."""
        rec = self.find(memo)
        if rec.path is None:
            return rec, []
        parsed = extract(rec.path)
        if parsed is None:
            return rec, []
        words, _ = words_from_payload(parsed)
        return rec, words

    def search(
        self,
        query: str,
        since: str | None = None,
        until: str | None = None,
        limit: int = 20,
        context: int = 1,
    ) -> dict:
        """Paragraphs containing every word of the query (or the exact phrase if quoted),
        case-insensitive, newest memo first, with `context` paragraphs either side.
        Uses SQLite FTS5 to narrow candidate memos before paragraph extraction."""
        since = _validate_date(since, "since")
        until = _validate_date(until, "until")
        recs, _ = self._sync()
        q = query.strip()
        phrase = q[1:-1].lower() if len(q) > 2 and q[0] == q[-1] == '"' else None
        words = re.findall(r"\w+", q.lower())
        if not words:
            return {"memos_matched": 0, "returned": 0, "hits": [], "speakers": "not identified"}

        fts_expr = _fts_query(words, phrase)
        conn = _connect_index(self.index_path)
        try:
            candidate_ids = {
                r["id"]
                for r in conn.execute(
                    "SELECT id FROM memos_fts WHERE plain_text MATCH ?",
                    (fts_expr,),
                )
            }
            if not candidate_ids:
                return {"memos_matched": 0, "returned": 0, "hits": [], "speakers": "not identified"}
            docs = {
                r["id"]: r["text"]
                for r in conn.execute(
                    f"SELECT id, text FROM memos WHERE has_transcript = 1 AND id IN ({','.join('?' for _ in candidate_ids)})",
                    tuple(candidate_ids),
                )
            }
        finally:
            conn.close()

        hits, memos = [], 0
        for rec in reversed(recs):
            if rec.id not in docs:
                continue
            day = rec.local_iso[:10]
            if (since and day < since) or (until and day > until):
                continue
            lines = docs[rec.id].split("\n")
            found = False
            for i, ln in enumerate(lines):
                low = _strip_timestamp(ln).lower()
                if (phrase in low) if phrase else all(re.search(rf"\b{re.escape(w)}", low) for w in words):
                    found = True
                    if len(hits) < limit:
                        hits.append(
                            {
                                "id": rec.id,
                                "title": rec.title,
                                "recorded_at": rec.local_iso,
                                "at_s": line_seconds(ln),
                                "text": "\n".join(lines[max(0, i - context):i + context + 1]),
                            }
                        )
            memos += found
        return {"memos_matched": memos, "returned": len(hits), "hits": hits, "speakers": "not identified"}

    def stats(self) -> dict:
        recs, counts = self._sync()
        docs = self._read_all_docs()
        with_text = sum(1 for r in recs if r.id in docs)
        return {
            "library": str(self.library),
            "cache": str(self.cache),
            "recordings": len(recs),
            "with_transcript": with_text,
            "without_transcript": len(recs) - with_text,
            "audio_not_on_this_mac": counts["no_audio_here"],
            "first": recs[0].local_iso if recs else None,
            "last": recs[-1].local_iso if recs else None,
            "hours": round(sum(r.duration_s or 0 for r in recs) / 3600, 1),
        }


def summary(rec: Recording, doc: dict | None) -> dict:
    return {
        "id": rec.id,
        "title": rec.title,
        "recorded_at": rec.local_iso,
        "duration_s": round(rec.duration_s, 1) if rec.duration_s is not None else None,
        "folder": rec.folder,
        "has_transcript": doc is not None,
        "words": doc["words"] if doc else 0,
        "audio_on_this_mac": rec.path is not None,
    }


def line_seconds(line: str) -> int:
    m = _TIMESTAMP_PREFIX.match(line)
    if not m:
        return 0
    return int(m.group(1) or 0) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
