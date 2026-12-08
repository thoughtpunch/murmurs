"""Synthetic Voice Memos fixtures for tests (never touches real user recordings)."""
from __future__ import annotations

import json
import sqlite3
import struct
from pathlib import Path


def box(typ: bytes, body: bytes) -> bytes:
    return struct.pack(">I", 8 + len(body)) + typ + body


def box64(typ: bytes, body: bytes) -> bytes:
    return struct.pack(">I", 1) + typ + struct.pack(">Q", 16 + len(body)) + body


def box_eof(typ: bytes, body: bytes) -> bytes:
    return struct.pack(">I", 0) + typ + body


def m4a(words: list[tuple[str, float]], locale: str = "en_US") -> bytes:
    runs: list = []
    table: list[dict] = []
    for i, (w, t) in enumerate(words):
        runs += [w, i]
        table.append({"timeRange": [t, t + 0.3]})
    raw = json.dumps(
        {
            "locale": {"identifier": locale},
            "attributedString": {"runs": runs, "attributeTable": table},
        }
    ).encode()
    return (
        box(b"ftyp", b"M4A ")
        + box(b"mdat", b"\x00" * 4096)
        + box(b"moov", box(b"trak", box(b"udta", box(b"tsrp", raw))))
    )


def qta(words: list[tuple[str, float]], locale: str = "en_US") -> bytes:
    runs: list = []
    table: list[dict] = []
    for i, (w, t) in enumerate(words):
        runs += [w, i]
        table.append({"timeRange": [t, t + 0.3]})
    raw = json.dumps(
        {
            "attributedString": {"runs": runs, "attributeTable": table},
            "locale": {"identifier": locale},
        }
    ).encode()
    return box(b"ftyp", b"qt  ") + b"\x00\x00\x00\x10junkjunk\x00\x01" + raw + b"\x00tail"


def create_synthetic_library(
    root: Path,
    rows: list[tuple] | None = None,
    folders: list[tuple[int, str]] | None = None,
) -> Path:
    lib = root / "Recordings"
    lib.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(lib / "CloudRecordings.db")
    con.execute("CREATE TABLE ZFOLDER (Z_PK INTEGER PRIMARY KEY, ZENCRYPTEDNAME TEXT)")
    con.execute(
        "CREATE TABLE ZCLOUDRECORDING (Z_PK INTEGER PRIMARY KEY, ZDATE REAL, ZDURATION REAL, "
        "ZENCRYPTEDTITLE TEXT, ZCUSTOMLABEL TEXT, ZPATH TEXT, ZUNIQUEID TEXT, ZFOLDER INTEGER)"
    )
    if folders is None:
        folders = [(1, "Ideas")]
    if folders:
        con.executemany("INSERT INTO ZFOLDER VALUES (?,?)", folders)
    if rows is None:
        rows = [
            (1, 818288140.0, 60.0, "Roof plan", None, "20261206 161540-AAAA0001.m4a", "AAAAAAAA-0001", 1),
            (2, 818201740.0, 5.0, "Tap", None, "20261205 161540-AAAA0002.m4a", "BBBBBBBB-0002", None),
            (3, 818115340.0, 30.0, "Not here", None, "20261204 161540-AAAA0003.m4a", "CCCCCCCC-0003", None),
        ]
    if rows:
        con.executemany("INSERT INTO ZCLOUDRECORDING VALUES (?,?,?,?,?,?,?,?)", rows)
    con.commit()
    con.close()
    if rows and rows[0][5] == "20261206 161540-AAAA0001.m4a":
        (lib / rows[0][5]).write_bytes(
            m4a(
                [
                    ("The", 0.0),
                    ("roof", 0.3),
                    ("leaks.", 0.6),
                    ("Call", 8.0),
                    ("the", 8.3),
                    ("roofer", 8.6),
                    ("Monday.", 9.0),
                ]
            )
        )
    if len(rows) > 1 and rows[1][5] == "20261205 161540-AAAA0002.m4a":
        (lib / rows[1][5]).write_bytes(box(b"ftyp", b"M4A ") + box(b"mdat", b"\x00" * 64))
    return lib
