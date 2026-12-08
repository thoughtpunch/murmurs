"""Export recordings as one JSON file each: metadata plus Apple's transcript as text.

Text only: audio never leaves the library. Incremental: a memo is rewritten only when its
audio file or title changed. Nothing is deleted from the output when a memo is deleted in
Voice Memos.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from .library import DEFAULT_LIBRARY, Recording, read_recordings
from .tsrp import extract, paragraphs, words_from_payload

SCHEMA = 2


def stamp(ms: int) -> str:
    s = ms // 1000
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def signature(rec: Recording) -> str:
    st = rec.path.stat() if rec.path else None
    return f"{SCHEMA}:{rec.title}:{st.st_size if st else 0}:{st.st_mtime_ns if st else 0}"


def build(rec: Recording) -> dict | None:
    """The export document for one recording, or None if it has no transcript with words."""
    if rec.path is None:
        return None
    parsed = extract(rec.path)
    if parsed is None:
        return None
    words, language = words_from_payload(parsed)
    if not words:
        return None
    paras = paragraphs(words)
    return {
        "schema": SCHEMA,
        "id": rec.id,
        "title": rec.title,
        "recorded_at": rec.local_iso,
        "recorded_at_utc": rec.recorded_at.isoformat(timespec="seconds"),
        "duration_s": round(rec.duration_s, 1) if rec.duration_s is not None else None,
        "folder": rec.folder,
        "language": language,
        "words": len(words),
        "speakers": "not identified",  # Apple's transcript has no speaker labels
        "text": "\n".join(f"[{stamp(ms)}] {text}" for ms, text in paras),
        "audio_path": str(rec.path),
        "signature": signature(rec),
    }


def run(out: Path, library: Path = DEFAULT_LIBRARY, since: datetime | None = None,
        dry_run: bool = False) -> dict:
    """Export new or changed memos into out/<year>/<id>.json. Returns counts only. Recordings
    with no transcript are remembered in out/.skipped.json (by size and mtime) so the next run
    does not read them again."""
    counts = {"recordings": 0, "in_range": 0, "no_audio_here": 0, "no_transcript": 0,
              "unchanged": 0, "written": 0}
    skip_path = out / ".skipped.json"
    try:
        skipped = json.loads(skip_path.read_text())
    except (OSError, ValueError):
        skipped = {}
    dirty = False
    for rec in read_recordings(library):
        counts["recordings"] += 1
        if since and rec.recorded_at < since:
            continue
        counts["in_range"] += 1
        if rec.path is None:
            counts["no_audio_here"] += 1
            continue
        sig = signature(rec)
        if skipped.get(rec.id) == sig:
            counts["no_transcript"] += 1
            continue
        dest = out / f"{rec.recorded_at.year}" / f"{rec.id}.json"
        if dest.exists():
            try:
                if json.loads(dest.read_text()).get("signature") == sig:
                    counts["unchanged"] += 1
                    continue
            except (OSError, ValueError):
                pass
        doc = build(rec)
        if doc is None:
            counts["no_transcript"] += 1
            skipped[rec.id] = sig
            dirty = True
            continue
        counts["written"] += 1
        if dry_run:
            continue
        _write(dest, doc)
    if dirty and not dry_run:
        _write(skip_path, skipped)
    return counts


def _write(dest: Path, doc: dict) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = dest.with_name(dest.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    os.replace(tmp, dest)


def parse_since(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%d").replace(tzinfo=timezone.utc)
