"""Read-only access to Apple Voice Memos' CloudRecordings.db.

Ported from Voice Vault. The live database is never copied file by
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
REQUIRED = {
    "ZCLOUDRECORDING": {
        "Z_PK",
        "ZDATE",
        "ZDURATION",
        "ZENCRYPTEDTITLE",
        "ZCUSTOMLABEL",
        "ZPATH",
        "ZUNIQUEID",
        "ZFOLDER",
    },
    "ZFOLDER": {"Z_PK", "ZENCRYPTEDNAME"},
}


class AppleSchemaChanged(RuntimeError):
    """Apple changed the database layout; stop rather than read the wrong columns."""


class AppleLibraryUnreadable(RuntimeError):
    pass


@dataclass
class Recording:
    id: str                         # Apple's unique id, lower case; stable across renames
    title: str
    recorded_at: datetime           # UTC
    utc_offset_minutes: int | None  # local offset at recording time, from the file name
    duration_s: float | None
    folder: str | None
    path: Path | None               # audio file, if it is on this Mac
    deleted_at: datetime | None = None  # non-None when in Voice Memos "Recently Deleted"

    @property
    def local_iso(self) -> str:
        """Recording time as local wall-clock ISO 8601 with offset (UTC if the offset is unknown)."""
        off = timezone(timedelta(minutes=self.utc_offset_minutes or 0))
        return self.recorded_at.astimezone(off).isoformat(timespec="seconds")


_LOCAL_NAME = re.compile(r"^(\d{4})(\d{2})(\d{2}) (\d{2})(\d{2})(\d{2})")


def _sqlite_ro_uri(path: Path) -> str:
    """Build a properly percent-encoded SQLite read-only file URI (handles #, ?, %, spaces)."""
    return f"{path.resolve().as_uri()}?mode=ro"


def _is_safe_id(value: str) -> bool:
    """True when value is a safe single filename component (no slashes, NUL, or dot traversal)."""
    return bool(value) and value not in (".", "..") and "/" not in value and "\\" not in value and "\x00" not in value


def _resolve_audio_path(library_root: Path, rel: str | None) -> Path | None:
    """Resolve a database ZPATH strictly inside library_root as an existing regular file."""
    if not rel or Path(rel).is_absolute():
        return None
    try:
        candidate = (library_root / rel).resolve(strict=True)
    except OSError:
        return None
    if not candidate.is_relative_to(library_root) or not candidate.is_file():
        return None
    return candidate


def _core_data_dt(value: object) -> datetime | None:
    try:
        return (CORE_DATA_EPOCH + timedelta(seconds=float(value))).replace(microsecond=0)
    except (TypeError, ValueError, OverflowError):
        return None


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
    src = Path(library) / DB_NAME
    try:
        with open(src, "rb") as f:
            f.read(16)
    except FileNotFoundError as e:
        raise AppleLibraryUnreadable(f"{src} does not exist") from e
    except PermissionError as e:
        raise AppleLibraryUnreadable(
            f"Permission denied reading {src}. Grant Full Disk Access to the program running this."
        ) from e
    except OSError as e:
        raise AppleLibraryUnreadable(f"Could not read {src}: {e}") from e
    dest = dest_dir / "snapshot.db"
    uri = _sqlite_ro_uri(src)
    last: Exception | None = None
    for attempt in range(retries):
        try:
            source = sqlite3.connect(uri, uri=True, timeout=5)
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
        except sqlite3.DatabaseError as e:
            raise AppleLibraryUnreadable(f"Could not snapshot {src}: {e}") from e
    raise AppleLibraryUnreadable(f"Could not snapshot {src}: {last}")


def rows_from_db(db: Path, library: Path, include_deleted: bool = False) -> list[Recording]:
    library_root = Path(library).resolve()
    try:
        conn = sqlite3.connect(_sqlite_ro_uri(Path(db)), uri=True)
    except sqlite3.DatabaseError as e:
        raise AppleLibraryUnreadable(f"Could not open snapshot {db}: {e}") from e
    conn.row_factory = sqlite3.Row
    try:
        missing = {}
        table_cols: dict[str, set[str]] = {}
        for table, cols in REQUIRED.items():
            have = {r[1] for r in conn.execute(f'PRAGMA table_info("{table}")')}
            table_cols[table] = have
            if cols - have:
                missing[table] = sorted(cols - have)
        if missing:
            raise AppleSchemaChanged(f"Apple schema changed: missing {missing}")
        rec_cols = table_cols["ZCLOUDRECORDING"]
        has_eviction = "ZEVICTIONDATE" in rec_cols
        has_sort_label = "ZCUSTOMLABELFORSORTING" in rec_cols
        out = []
        for r in conn.execute(
            "SELECT r.*, f.ZENCRYPTEDNAME AS folder_name FROM ZCLOUDRECORDING r "
            "LEFT JOIN ZFOLDER f ON r.ZFOLDER = f.Z_PK ORDER BY r.ZDATE"
        ):
            if r["ZDATE"] is None or not r["ZUNIQUEID"]:
                continue
            deleted_at: datetime | None = None
            if has_eviction and r["ZEVICTIONDATE"] is not None:
                if not include_deleted:
                    continue
                deleted_at = _core_data_dt(r["ZEVICTIONDATE"])
            rec_id = str(r["ZUNIQUEID"]).strip().lower()
            if not _is_safe_id(rec_id):
                continue
            recorded = _core_data_dt(r["ZDATE"])
            if recorded is None:
                continue
            try:
                duration_s = float(r["ZDURATION"]) if r["ZDURATION"] is not None else None
            except (TypeError, ValueError):
                duration_s = None
            sort_label = r["ZCUSTOMLABELFORSORTING"] if has_sort_label else None
            out.append(
                Recording(
                    id=rec_id,
                    title=str(r["ZENCRYPTEDTITLE"] or r["ZCUSTOMLABEL"] or sort_label or "Untitled"),
                    recorded_at=recorded,
                    utc_offset_minutes=utc_offset_minutes(recorded, r["ZPATH"]),
                    duration_s=duration_s,
                    folder=r["folder_name"],
                    path=_resolve_audio_path(library_root, r["ZPATH"]),
                    deleted_at=deleted_at,
                )
            )
        return out
    except sqlite3.DatabaseError as e:
        raise AppleLibraryUnreadable(f"Could not read database {db}: {e}") from e
    finally:
        conn.close()


def read_recordings(library: Path = DEFAULT_LIBRARY, include_deleted: bool = False) -> list[Recording]:
    """Every recording in the library, oldest first. Excludes Recently Deleted unless
    ``include_deleted=True``. Reads a snapshot; never writes."""
    tmp = Path(tempfile.mkdtemp(prefix="apple-voice-memos-"))
    try:
        return rows_from_db(snapshot(Path(library), tmp), Path(library), include_deleted=include_deleted)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
