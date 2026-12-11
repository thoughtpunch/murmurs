"""Build a 100% synthetic Voice Memos library for terminal demos (zero real user data)."""
from __future__ import annotations

import argparse
import json
import sqlite3
import struct
from pathlib import Path


def _box(typ: bytes, body: bytes) -> bytes:
    return struct.pack(">I", 8 + len(body)) + typ + body


def _make_m4a(words: list[tuple[str, float]], locale: str = "en_US") -> bytes:
    runs: list[object] = []
    table: list[dict[str, list[float]]] = []
    for i, (word, start_s) in enumerate(words):
        runs.extend([word, i])
        table.append({"timeRange": [start_s, round(start_s + 0.35, 2)]})
    raw = json.dumps(
        {
            "locale": {"identifier": locale},
            "attributedString": {"runs": runs, "attributeTable": table},
        }
    ).encode("utf-8")
    return (
        _box(b"ftyp", b"M4A ")
        + _box(b"mdat", b"\x00" * 2048)
        + _box(b"moov", _box(b"trak", _box(b"udta", _box(b"tsrp", raw))))
    )


def _make_qta(words: list[tuple[str, float]], locale: str = "en_US") -> bytes:
    runs: list[object] = []
    table: list[dict[str, list[float]]] = []
    for i, (word, start_s) in enumerate(words):
        runs.extend([word, i])
        table.append({"timeRange": [start_s, round(start_s + 0.35, 2)]})
    raw = json.dumps(
        {
            "locale": {"identifier": locale},
            "attributedString": {"runs": runs, "attributeTable": table},
        }
    ).encode("utf-8")
    key1 = b"com.apple.quicktime.software"
    key2 = b"com.apple.VoiceMemos.tsrp"
    keys_entries = (
        struct.pack(">I", 8 + len(key1))
        + b"mdta"
        + key1
        + struct.pack(">I", 8 + len(key2))
        + b"mdta"
        + key2
    )
    keys_box = _box(b"keys", struct.pack(">II", 0, 2) + keys_entries)
    item1 = _box(struct.pack(">I", 1), _box(b"data", struct.pack(">II", 1, 0) + b"Voice Memos"))
    item2 = _box(struct.pack(">I", 2), _box(b"data", struct.pack(">II", 1, 0) + raw))
    ilst_box = _box(b"ilst", item1 + item2)
    meta_box = _box(b"meta", _box(b"hdlr", b"\x00" * 4 + b"mdta") + keys_box + ilst_box)
    return _box(b"ftyp", b"qt  ") + _box(b"mdat", b"\x00" * 2048) + _box(b"moov", _box(b"trak", meta_box))


def build_demo_library(out_dir: Path) -> Path:
    """Create a synthetic Recordings directory with CloudRecordings.db and synthetic audio."""
    recordings = out_dir / "Recordings"
    recordings.mkdir(parents=True, exist_ok=True)
    db_path = recordings / "CloudRecordings.db"
    if db_path.exists():
        db_path.unlink()

    con = sqlite3.connect(db_path)
    con.execute("CREATE TABLE ZFOLDER (Z_PK INTEGER PRIMARY KEY, ZENCRYPTEDNAME TEXT)")
    con.execute(
        "CREATE TABLE ZCLOUDRECORDING ("
        "Z_PK INTEGER PRIMARY KEY, ZDATE REAL, ZDURATION REAL, "
        "ZENCRYPTEDTITLE TEXT, ZCUSTOMLABEL TEXT, ZCUSTOMLABELFORSORTING TEXT, "
        "ZPATH TEXT, ZUNIQUEID TEXT, ZFOLDER INTEGER, ZEVICTIONDATE REAL)"
    )
    con.executemany("INSERT INTO ZFOLDER VALUES (?, ?)", [(1, "Work"), (2, "Ideas")])
    con.executemany(
        "INSERT INTO ZCLOUDRECORDING VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (
                1,
                818288140.0,
                42.5,
                "Q3 Architecture Notes",
                None,
                None,
                "20261206 161540-DEMO0001.m4a",
                "demo-arch-0001",
                1,
                None,
            ),
            (
                2,
                818201740.0,
                28.0,
                None,
                None,
                "Local-First CLI Ideas",
                "20261205 161540-DEMO0002.qta",
                "demo-qta-0002",
                2,
                None,
            ),
            (
                3,
                818115340.0,
                15.0,
                "Weekend Errands",
                None,
                None,
                "20261204 161540-DEMO0003.m4a",
                "demo-errands-0003",
                None,
                None,
            ),
        ],
    )
    con.commit()
    con.close()

    (recordings / "20261206 161540-DEMO0001.m4a").write_bytes(
        _make_m4a(
            [
                ("Keep", 0.0),
                ("the", 0.35),
                ("core", 0.7),
                ("architecture", 1.05),
                ("strictly", 1.5),
                ("read-only.", 1.9),
                ("Index", 4.0),
                ("locally", 4.35),
                ("with", 4.7),
                ("SQLite", 5.05),
                ("FTS5.", 5.45),
            ]
        )
    )
    (recordings / "20261205 161540-DEMO0002.qta").write_bytes(
        _make_qta(
            [
                ("QuickTime", 0.0),
                ("box", 0.4),
                ("seeking", 0.8),
                ("avoids", 1.2),
                ("scanning", 1.6),
                ("audio", 2.0),
                ("bytes.", 2.4),
            ]
        )
    )
    (recordings / "20261204 161540-DEMO0003.m4a").write_bytes(
        _make_m4a([("Pick", 0.0), ("up", 0.3), ("coffee", 0.6), ("beans.", 1.0)])
    )
    return recordings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out_dir", type=Path, help="Temporary directory for synthetic demo library")
    args = parser.parse_args()
    recordings = build_demo_library(args.out_dir)
    print(recordings)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
