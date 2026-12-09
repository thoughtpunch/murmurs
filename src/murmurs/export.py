"""Export recordings as JSON, Markdown, WebVTT (.vtt), or SubRip (.srt).

Text only: audio never leaves the library. Incremental: a memo is rewritten only when its
audio file or exported metadata changed. Explicit exports never delete files unless
``prune=True`` is requested, in which case only murmurs-owned exports are pruned.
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
from .tsrp import Word, cues, extract, paragraphs, words_from_payload

SCHEMA = 2
EXTRACTOR_VERSION = 3  # Bump whenever extraction/parsing behavior improves (invalidates stale .skipped.json)
EXPORT_FORMATS = ("json", "md", "vtt", "srt")


def stamp(ms: int) -> str:
    s = ms // 1000
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def _subtitle_time(ms: int, sep: str) -> str:
    ms = max(0, ms)
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, milli = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{milli:03d}"


def _clean_srt_text(text: str) -> str:
    return " ".join(text.split()).replace("-->", "->")


def _escape_vtt_text(text: str) -> str:
    cleaned = " ".join(text.split())
    return cleaned.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def format_srt(
    words: list[Word],
    gap_ms: int = 1200,
    max_words: int = 14,
    hard_max_words: int = 18,
    max_duration_ms: int = 7000,
) -> str:
    """Format timed words as a valid SubRip (.srt) subtitle file."""
    blocks = []
    prev_end = 0
    for idx, cue in enumerate(
        cues(words, gap_ms=gap_ms, max_words=max_words, hard_max_words=hard_max_words, max_duration_ms=max_duration_ms),
        start=1,
    ):
        start_ms = max(cue.start_ms, prev_end)
        end_ms = max(cue.end_ms, start_ms + 1)
        prev_end = end_ms
        blocks.append(f"{idx}\n{_subtitle_time(start_ms, ',')} --> {_subtitle_time(end_ms, ',')}\n{_clean_srt_text(cue.text)}")
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def format_vtt(
    words: list[Word],
    gap_ms: int = 1200,
    max_words: int = 14,
    hard_max_words: int = 18,
    max_duration_ms: int = 7000,
) -> str:
    """Format timed words as a valid WebVTT (.vtt) caption file."""
    blocks = ["WEBVTT"]
    prev_end = 0
    for cue in cues(
        words, gap_ms=gap_ms, max_words=max_words, hard_max_words=hard_max_words, max_duration_ms=max_duration_ms
    ):
        start_ms = max(cue.start_ms, prev_end)
        end_ms = max(cue.end_ms, start_ms + 1)
        prev_end = end_ms
        blocks.append(f"{_subtitle_time(start_ms, '.')} --> {_subtitle_time(end_ms, '.')}\n{_escape_vtt_text(cue.text)}")
    return "\n\n".join(blocks) + "\n"


def _yaml_scalar(value: object) -> str:
    if value is None:
        return "null"
    if isinstance(value, (int, float)):
        return str(value)
    return json.dumps(str(value), ensure_ascii=False)


def format_markdown(doc: dict) -> str:
    """Format an export document as Markdown with YAML frontmatter."""
    frontmatter_keys = (
        "id",
        "title",
        "recorded_at",
        "recorded_at_utc",
        "duration_s",
        "folder",
        "language",
        "words",
        "speakers",
        "audio_path",
    )
    lines = ["---"]
    for key in frontmatter_keys:
        lines.append(f"{key}: {_yaml_scalar(doc.get(key))}")
    lines.append("---")
    lines.append("")
    heading = " ".join(str(doc["title"]).splitlines()) or "Untitled"
    lines.append(f"# {heading}")
    lines.append("")
    lines.append(doc["text"] or "(no transcript)")
    return "\n".join(lines) + "\n"


def signature(rec: Recording) -> str:
    """Unambiguous signature covering extractor version, metadata fields, and audio file stat."""
    st = rec.path.stat() if rec.path else None
    return json.dumps(
        [
            EXTRACTOR_VERSION,
            SCHEMA,
            rec.title,
            rec.folder,
            rec.duration_s,
            rec.local_iso,
            rec.recorded_at.isoformat(timespec="seconds"),
            str(rec.path) if rec.path else None,
            st.st_size if st else 0,
            st.st_mtime_ns if st else 0,
        ],
        ensure_ascii=False,
        separators=(",", ":"),
    )


def build_with_words(rec: Recording) -> tuple[dict, list[Word]] | None:
    """Return ``(export_doc, words)`` for one recording, or None if it has no transcript with words."""
    if rec.path is None:
        return None
    parsed = extract(rec.path)
    if parsed is None:
        return None
    words, language = words_from_payload(parsed)
    if not words:
        return None
    paras = paragraphs(words)
    doc = {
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
    return doc, words


def build(rec: Recording) -> dict | None:
    """The export document for one recording, or None if it has no transcript with words."""
    res = build_with_words(rec)
    return res[0] if res is not None else None


def _ensure_private_dir(path: Path) -> None:
    """Create ``path`` (with mode 0700 if newly created); reject symlinks without chmodding existing shared dirs."""
    if path.is_symlink():
        raise ValueError(f"Refusing to follow symlinked output directory: {path}")
    if path.exists():
        if not path.is_dir():
            raise ValueError(f"Output path exists and is not a directory: {path}")
        return
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path, 0o700)


@contextlib.contextmanager
def _dir_lock(out: Path, enabled: bool):
    if not enabled:
        yield
        return
    _ensure_private_dir(out)
    lock_path = out / ".murmurs.lock"
    if lock_path.is_symlink():
        raise ValueError(f"Refusing to follow symlinked lock file: {lock_path}")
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


def _load_json_dict(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _is_murmurs_export_json(path: Path) -> bool:
    doc = _load_json_dict(path)
    return isinstance(doc.get("schema"), int) and "signature" in doc and doc.get("speakers") == "not identified"


def _prune_stale(out: Path, active_files: set[Path], ext: str, known_ids: set[str]) -> None:
    """Remove only murmurs-owned stale export files (never unrelated user documents)."""
    for year_dir in out.iterdir():
        if year_dir.is_symlink() or not year_dir.is_dir() or not year_dir.name.isdigit():
            continue
        for cached in year_dir.glob(f"*.{ext}"):
            if cached in active_files or cached.is_symlink():
                continue
            if ext == "json":
                if _is_murmurs_export_json(cached):
                    cached.unlink(missing_ok=True)
            elif cached.stem in known_ids:
                cached.unlink(missing_ok=True)


def _render_format(fmt: str, doc: dict, words: list[Word]) -> str:
    if fmt == "md":
        return format_markdown(doc)
    if fmt == "vtt":
        return format_vtt(words)
    return format_srt(words)


def run(
    out: Path,
    library: Path = DEFAULT_LIBRARY,
    since: datetime | None = None,
    dry_run: bool = False,
    prune: bool = False,
    fmt: str = "json",
    include_deleted: bool = False,
) -> dict:
    """Export new or changed memos into ``out/<year>/<id>.<fmt>`` (``json``, ``md``, ``vtt``, or
    ``srt``). Returns counts only. Recordings with no transcript are remembered in
    ``out/.skipped.json`` (by signature) so the next run does not read them again. When
    ``prune=True``, stale murmurs-owned exports for deleted, offloaded, or untranscribed memos
    are removed (preserving exports for temporarily unreadable recordings)."""
    if fmt not in EXPORT_FORMATS:
        raise ValueError(f"Unsupported export format {fmt!r}; expected one of {', '.join(EXPORT_FORMATS)}")
    out = Path(out)
    library = Path(library)
    _check_non_overlapping(out, library)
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
        recs = read_recordings(library, include_deleted=include_deleted)
        skip_path = out / ".skipped.json"
        skipped = _load_json_dict(skip_path)
        manifest_path = out / f".exported.{fmt}.json"
        manifest = _load_json_dict(manifest_path) if fmt != "json" else {}
        known_manifest_ids = set(manifest)
        dirty_skip = False
        dirty_manifest = False
        active_files: set[Path] = set()
        for rec in recs:
            counts["recordings"] += 1
            if since and rec.recorded_at < since:
                continue
            counts["in_range"] += 1
            dest = out / f"{rec.recorded_at.year}" / f"{rec.id}.{fmt}"
            if rec.path is None:
                counts["no_audio_here"] += 1
                if prune and not dry_run:
                    dest.unlink(missing_ok=True)
                continue
            try:
                sig = signature(rec)
            except OSError:
                counts["unreadable"] += 1
                if dest.exists():
                    active_files.add(dest)
                continue
            if skipped.get(rec.id) == sig:
                counts["no_transcript"] += 1
                if prune and not dry_run:
                    dest.unlink(missing_ok=True)
                continue
            if dest.exists():
                if fmt == "json":
                    if _load_json_dict(dest).get("signature") == sig:
                        counts["unchanged"] += 1
                        active_files.add(dest)
                        continue
                elif manifest.get(rec.id) == sig and dest.stat().st_size > 0:
                    counts["unchanged"] += 1
                    active_files.add(dest)
                    continue
            try:
                built = build_with_words(rec)
            except (OSError, ValueError, OverflowError, RecursionError):
                counts["unreadable"] += 1
                if dest.exists():
                    active_files.add(dest)
                continue
            if built is None:
                counts["no_transcript"] += 1
                skipped[rec.id] = sig
                dirty_skip = True
                if prune and not dry_run:
                    dest.unlink(missing_ok=True)
                continue
            doc, words = built
            counts["written"] += 1
            active_files.add(dest)
            if dry_run:
                continue
            if fmt == "json":
                _write(dest, doc)
            else:
                _write_text(dest, _render_format(fmt, doc, words))
                manifest[rec.id] = sig
                dirty_manifest = True
        if prune and not dry_run and since is None:
            _prune_stale(out, active_files, fmt, known_manifest_ids)
            live_ids = {rec.id for rec in recs}
            pruned_skipped = {k: v for k, v in skipped.items() if k in live_ids}
            if len(pruned_skipped) != len(skipped):
                skipped = pruned_skipped
                dirty_skip = True
            if fmt != "json":
                pruned_manifest = {k: v for k, v in manifest.items() if k in live_ids}
                if len(pruned_manifest) != len(manifest):
                    manifest = pruned_manifest
                    dirty_manifest = True
        if dirty_skip and not dry_run:
            _write(skip_path, skipped)
        if dirty_manifest and not dry_run:
            _write(manifest_path, manifest)
    return counts


def _write_text(dest: Path, text: str) -> None:
    _ensure_private_dir(dest.parent)
    fd, tmp_name = tempfile.mkstemp(dir=dest.parent, prefix=f".{dest.name}.", suffix=".tmp")
    tmp = Path(tmp_name)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, dest)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def _write(dest: Path, doc: dict) -> None:
    _write_text(dest, json.dumps(doc, ensure_ascii=False, indent=1))


def parse_since(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%d").replace(tzinfo=timezone.utc)
