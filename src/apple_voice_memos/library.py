"""Read-only access to Apple Voice Memos' CloudRecordings.db.

Ported from Voice Vault (voicevault/apple/db.py). The live database is never copied file by
file: it is opened ``mode=ro`` and snapshotted with SQLite's Online Backup API into a temp
file, and the snapshot is read. Needs Full Disk Access for the program that runs it.
"""
from __future__ import annotations

import re
import shutil
import sqlite3
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

CORE_DATA_EPOCH = datetime(2001, 1, 1, tzinfo=timezone.utc)
DB_NAME = "CloudRecordings.db"
DEFAULT_LIBRARY = Path.home() / "Library/Group Containers/group.com.apple.VoiceMemos.shared/Recordings"
REQUIRED = {"ZCLOUDRECORDING": {"Z_PK", "ZDATE", "ZDURATION", "ZENCRYPTEDTITLE", "ZCUSTOMLABEL", "ZPATH",
                                "ZUNIQUEID", "ZFOLDER"},
            "ZFOLDER": {"Z_PK", "ZENCRYPTEDNAME"}}


class AppleSchemaChanged(RuntimeError):
    """Apple changed the database layout; stop rather than read the wrong columns."""


class AppleLibraryUnreadable(RuntimeError):
    pass


@dataclass
class Recording:
    id: str                    # Apple's unique id, lower case; stable across renames
    title: str
    recorded_at: datetime      # UTC
    utc_offset_minutes: int | None  # local offset at recording time, from the file name
    duration_s: float | None
    folder: str | None
    path: Path | None          # audio file, if it is on this Mac

    @property
    def local_iso(self) -> str:
        """Recording time as local wall-clock ISO 8601 with offset (UTC if the offset is unknown)."""
        off = timezone(timedelta(minutes=self.utc_offset_minutes or 0))
        return self.recorded_at.astimezone(off).isoformat(timespec="seconds")


_LOCAL_NAME = re.compile(r"^(\d{4})(\d{2})(\d{2}) (\d{2})(\d{2})(\d{2})")


def utc_offset_minutes(recorded_utc: datetime, path: str | None) -> int | None:
    """Apple names files with the local wall-clock time at recording (``20261030 105024-XXXX.m4a``);
    comparing it with the UTC date in the database gives the offset, rounded to 15 minutes."""
    m = _LOCAL_NAME.match(Path(path).name) if path else None
    if not m:
        return None
    try:
        local = datetime(*(int(x) for x in m.groups()))
    except ValueError:
        return None
    minutes = round((local - recorded_utc.replace(tzinfo=None)).total_seconds() / 60 / 15) * 15
    return int(minutes) if abs(minutes) <= 14 * 60 else None


def snapshot(library: Path, dest_dir: Path, retries: int = 5) -> Path:
    src = library / DB_NAME
    if not src.exists():
        raise AppleLibraryUnreadable(f"{src} does not exist")
    try:
        with open(src, "rb") as f:
            f.read(16)
    except PermissionError as e:
        raise AppleLibraryUnreadable(
            f"Permission denied reading {src}. Grant Full Disk Access to the program running this.") from e
    dest = dest_dir / "snapshot.db"
    last: Exception | None = None
    for attempt in range(retries):
        try:
            source = sqlite3.connect(f"file:{src}?mode=ro", uri=True, timeout=5)
            try:
                target = sqlite3.connect(dest)
                try:
                    source.backup(target)
                finally:
                    target.close()
            finally:
                source.close()
            return dest
        except sqlite3.OperationalError as e:
            last = e
            time.sleep(0.5 * (attempt + 1))
    raise AppleLibraryUnreadable(f"Could not snapshot {src}: {last}")


def rows_from_db(db: Path, library: Path) -> list[Recording]:
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        missing = {}
        for table, cols in REQUIRED.items():
            have = {r[1] for r in conn.execute(f'PRAGMA table_info("{table}")')}
            if cols - have:
                missing[table] = sorted(cols - have)
        if missing:
            raise AppleSchemaChanged(f"Apple schema changed: missing {missing}")
        out = []
        for r in conn.execute("SELECT r.*, f.ZENCRYPTEDNAME AS folder_name FROM ZCLOUDRECORDING r "
                              "LEFT JOIN ZFOLDER f ON r.ZFOLDER = f.Z_PK ORDER BY r.ZDATE"):
            if r["ZDATE"] is None or not r["ZUNIQUEID"]:
                continue
            recorded = (CORE_DATA_EPOCH + timedelta(seconds=float(r["ZDATE"]))).replace(microsecond=0)
            audio = library / r["ZPATH"] if r["ZPATH"] else None
            out.append(Recording(
                id=str(r["ZUNIQUEID"]).lower(),
                title=str(r["ZENCRYPTEDTITLE"] or r["ZCUSTOMLABEL"] or "Untitled"),
                recorded_at=recorded,
                utc_offset_minutes=utc_offset_minutes(recorded, r["ZPATH"]),
                duration_s=float(r["ZDURATION"]) if r["ZDURATION"] is not None else None,
                folder=r["folder_name"],
                path=audio if audio and audio.exists() else None))
        return out
    finally:
        conn.close()


def read_recordings(library: Path = DEFAULT_LIBRARY) -> list[Recording]:
    """Every recording in the library, oldest first. Reads a snapshot; never writes."""
    tmp = Path(tempfile.mkdtemp(prefix="apple-voice-memos-"))
    try:
        return rows_from_db(snapshot(Path(library), tmp), Path(library))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
