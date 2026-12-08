"""List, read and search memos. Works from a text cache (the export folder) that is brought
up to date on each call, so the audio library is only read for new or changed recordings."""
from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path

from . import export
from .library import DEFAULT_LIBRARY, Recording, read_recordings

DEFAULT_CACHE = Path(os.environ.get("MURMURS_CACHE") or Path.home() / "Library/Caches/murmurs")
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


class Store:
    def __init__(self, library: Path = DEFAULT_LIBRARY, cache: Path = DEFAULT_CACHE):
        self.library, self.cache = Path(library), Path(cache)

    def refresh(self) -> dict:
        """Bring the text cache up to date and prune stale entries. Returns counts."""
        return export.run(self.cache, self.library, prune=True)

    def recordings(self) -> list[Recording]:
        return read_recordings(self.library)

    def _doc(self, rec: Recording) -> dict | None:
        path = self.cache / f"{rec.recorded_at.year}" / f"{rec.id}.json"
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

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
        if refresh:
            self.refresh()
        rows = []
        for rec in reversed(self.recordings()):
            day = rec.local_iso[:10]
            if (since and day < since) or (until and day > until):
                continue
            if title and title.lower() not in rec.title.lower():
                continue
            if folder and (rec.folder or "").lower() != folder.lower():
                continue
            doc = self._doc(rec)
            rows.append(summary(rec, doc))
        return {"total": len(rows), "memos": rows[offset:offset + limit]}

    def find(self, memo: str) -> Recording:
        """By id, unique id prefix, or exact title (the newest wins on a title tie)."""
        recs = self.recordings()
        key = memo.strip().lower()
        hits = [r for r in recs if r.id == key] or [r for r in recs if len(key) >= 6 and r.id.startswith(key)]
        if len(hits) > 1:
            raise MemoNotFound(f"id prefix {memo!r} matches {len(hits)} memos; use more characters")
        if not hits:
            hits = [r for r in recs if r.title.lower() == key][-1:]
        if not hits:
            raise MemoNotFound(f"no memo with id or title {memo!r}")
        return hits[0]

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
        rec = self.find(memo)
        self.refresh()
        doc = self._doc(rec)
        out = summary(rec, doc)
        out["audio_path"] = str(rec.path) if rec.path else None
        out["speakers"] = "not identified"
        if doc is None:
            out["text"] = None
            return out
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
        Leading `[m:ss]` timestamps are stripped before matching."""
        since = _validate_date(since, "since")
        until = _validate_date(until, "until")
        self.refresh()
        q = query.strip()
        phrase = q[1:-1].lower() if len(q) > 2 and q[0] == q[-1] == '"' else None
        words = re.findall(r"\w+", q.lower())
        if not words:
            return {"memos_matched": 0, "returned": 0, "hits": [], "speakers": "not identified"}
        hits, memos = [], 0
        for rec in reversed(self.recordings()):
            day = rec.local_iso[:10]
            if (since and day < since) or (until and day > until):
                continue
            doc = self._doc(rec)
            if doc is None:
                continue
            lines = doc["text"].split("\n")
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
        counts = self.refresh()
        recs = self.recordings()
        with_text = sum(1 for r in recs if self._doc(r) is not None)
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
