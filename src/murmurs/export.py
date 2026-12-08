"""Export recordings as one JSON file each: metadata plus Apple's transcript as text.

Text only: audio never leaves the library. Incremental: a memo is rewritten only when its
audio file, title, folder or duration changed. Explicit exports never delete files when a memo
is deleted in Voice Memos; live cache refreshes (``prune=True``) remove stale cache entries.
"""
from __future__ import annotations

import contextlib
import fcntl
import json
import os
import tempfile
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
    return f"{SCHEMA}:{rec.title}:{rec.folder or ''}:{rec.duration_s}:{st.st_size if st else 0}:{st.st_mtime_ns if st else 0}"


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


def _ensure_private_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path, 0o700)


@contextlib.contextmanager
def _dir_lock(out: Path, enabled: bool):
    if not enabled:
        yield
        return
    _ensure_private_dir(out)
    lock_path = out / ".murmurs.lock"
    fd = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        os.fchmod(fd, 0o600)
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


def _check_non_overlapping(out: Path, library: Path) -> None:
    out_r = Path(out).resolve()
    lib_r = Path(library).resolve()
    if out_r == lib_r or out_r.is_relative_to(lib_r):
        raise ValueError(f"Refusing to write inside Apple's Voice Memos library: {out}")


def _prune_stale(out: Path, active_files: set[Path]) -> None:
    for year_dir in out.iterdir():
        if not year_dir.is_dir() or not year_dir.name.isdigit():
            continue
        for cached in year_dir.glob("*.json"):
            if cached not in active_files:
                cached.unlink(missing_ok=True)


def run(
    out: Path,
    library: Path = DEFAULT_LIBRARY,
    since: datetime | None = None,
    dry_run: bool = False,
    prune: bool = False,
) -> dict:
    """Export new or changed memos into out/<year>/<id>.json. Returns counts only. Recordings
    with no transcript are remembered in out/.skipped.json (by signature) so the next run
    does not read them again. When ``prune=True`` (used for the live cache), cached JSON files
    for deleted, offloaded, or now-untranscribed recordings are removed."""
    out = Path(out)
    library = Path(library)
    _check_non_overlapping(out, library)
    recs = read_recordings(library)
    counts = {
        "recordings": 0,
        "in_range": 0,
        "no_audio_here": 0,
        "no_transcript": 0,
        "unreadable": 0,
        "unchanged": 0,
        "written": 0,
    }
    with _dir_lock(out, enabled=not dry_run):
        skip_path = out / ".skipped.json"
        try:
            skipped = json.loads(skip_path.read_text())
            if not isinstance(skipped, dict):
                skipped = {}
        except (OSError, ValueError):
            skipped = {}
        dirty = False
        active_files: set[Path] = set()
        for rec in recs:
            counts["recordings"] += 1
            if since and rec.recorded_at < since:
                continue
            counts["in_range"] += 1
            dest = out / f"{rec.recorded_at.year}" / f"{rec.id}.json"
            if rec.path is None:
                counts["no_audio_here"] += 1
                if prune and not dry_run:
                    dest.unlink(missing_ok=True)
                continue
            try:
                sig = signature(rec)
            except OSError:
                counts["unreadable"] += 1
                continue
            if skipped.get(rec.id) == sig:
                counts["no_transcript"] += 1
                if prune and not dry_run:
                    dest.unlink(missing_ok=True)
                continue
            if dest.exists():
                try:
                    if json.loads(dest.read_text()).get("signature") == sig:
                        counts["unchanged"] += 1
                        active_files.add(dest)
                        continue
                except (OSError, ValueError):
                    pass
            try:
                doc = build(rec)
            except OSError:
                counts["unreadable"] += 1
                continue
            if doc is None:
                counts["no_transcript"] += 1
                skipped[rec.id] = sig
                dirty = True
                if prune and not dry_run:
                    dest.unlink(missing_ok=True)
                continue
            counts["written"] += 1
            active_files.add(dest)
            if dry_run:
                continue
            _write(dest, doc)
        if prune and not dry_run and since is None:
            _prune_stale(out, active_files)
            live_ids = {rec.id for rec in recs}
            pruned_skipped = {k: v for k, v in skipped.items() if k in live_ids}
            if len(pruned_skipped) != len(skipped):
                skipped = pruned_skipped
                dirty = True
        if dirty and not dry_run:
            _write(skip_path, skipped)
    return counts


def _write(dest: Path, doc: dict) -> None:
    _ensure_private_dir(dest.parent)
    fd, tmp_name = tempfile.mkstemp(dir=dest.parent, prefix=f".{dest.name}.", suffix=".tmp")
    tmp = Path(tmp_name)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=1)
        os.replace(tmp, dest)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def parse_since(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%d").replace(tzinfo=timezone.utc)
