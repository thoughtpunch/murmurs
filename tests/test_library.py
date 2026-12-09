"""Unit tests for murmurs.library (100% synthetic data)."""
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from helpers import create_synthetic_library, m4a

from murmurs.library import (
    AppleLibraryUnreadable,
    AppleSchemaChanged,
    Recording,
    read_recordings,
    rows_from_db,
    snapshot,
    utc_offset_minutes,
)


class LibraryTest(unittest.TestCase):
    def test_recording_local_iso(self):
        dt = datetime(2026, 12, 6, 22, 15, 40, tzinfo=timezone.utc)
        rec_local = Recording("id", "T", dt, -360, 10.0, None, None)
        self.assertEqual(rec_local.local_iso, "2026-12-06T16:15:40-06:00")
        rec_utc = Recording("id", "T", dt, None, None, None, None)
        self.assertEqual(rec_utc.local_iso, "2026-12-06T22:15:40+00:00")

    def test_utc_offset_minutes_cases(self):
        utc = datetime(2026, 12, 6, 22, 15, 40, tzinfo=timezone.utc)
        self.assertEqual(utc_offset_minutes(utc, "20261206 161540-ABCD1234.qta"), -360)
        self.assertEqual(utc_offset_minutes(utc, "20261207 034540-ABCD1234.m4a"), 330)
        self.assertIsNone(utc_offset_minutes(utc, "renamed.m4a"))
        self.assertIsNone(utc_offset_minutes(utc, None))
        # Invalid calendar date in filename
        self.assertIsNone(utc_offset_minutes(utc, "20260230 161540-BAD.m4a"))
        # Offset exceeding +/- 14 hours
        self.assertIsNone(utc_offset_minutes(utc, "20261208 221540-FAR.m4a"))

    def test_snapshot_missing_permission_and_os_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            lib = Path(tmp) / "empty"
            lib.mkdir()
            with self.assertRaises(AppleLibraryUnreadable) as ctx:
                snapshot(lib, Path(tmp))
            self.assertIn("does not exist", str(ctx.exception))

            db = lib / "CloudRecordings.db"
            db.write_bytes(b"placeholder")
            with patch("builtins.open", side_effect=PermissionError("denied")):
                with self.assertRaises(AppleLibraryUnreadable) as ctx2:
                    snapshot(lib, Path(tmp))
                self.assertIn("Full Disk Access", str(ctx2.exception))

            with patch("builtins.open", side_effect=OSError("io error")):
                with self.assertRaises(AppleLibraryUnreadable) as ctx3:
                    snapshot(lib, Path(tmp))
                self.assertIn("Could not read", str(ctx3.exception))

    def test_snapshot_uri_special_chars_and_corrupt_db(self):
        with tempfile.TemporaryDirectory() as tmp:
            special = Path(tmp) / "Backup #2 ?100%"
            lib = create_synthetic_library(special)
            recs = read_recordings(lib)
            self.assertEqual(len(recs), 3)

            # Corrupt (non-SQLite) database raises AppleLibraryUnreadable
            bad_lib = Path(tmp) / "corrupt"
            bad_lib.mkdir()
            (bad_lib / "CloudRecordings.db").write_bytes(b"not a sqlite database at all")
            with self.assertRaises(AppleLibraryUnreadable):
                snapshot(bad_lib, Path(tmp))
            with self.assertRaises(AppleLibraryUnreadable):
                rows_from_db(bad_lib / "CloudRecordings.db", bad_lib)

            # sqlite3.connect DatabaseError during rows_from_db open
            with (
                patch("murmurs.library.sqlite3.connect", side_effect=sqlite3.DatabaseError("cannot open")),
                self.assertRaises(AppleLibraryUnreadable),
            ):
                rows_from_db(lib / "CloudRecordings.db", lib)

    def test_snapshot_retries_and_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            lib = create_synthetic_library(Path(tmp))
            dest_dir = Path(tmp) / "snap"
            dest_dir.mkdir()
            real_connect = sqlite3.connect
            calls = {"n": 0}

            def flaky_connect(*args, **kwargs):
                calls["n"] += 1
                if calls["n"] == 1:
                    raise sqlite3.OperationalError("database is locked")
                return real_connect(*args, **kwargs)

            with patch("murmurs.library.sqlite3.connect", side_effect=flaky_connect), patch("murmurs.library.time.sleep"):
                snap_path = snapshot(lib, dest_dir, retries=3)
            self.assertTrue(snap_path.exists())

            with (
                patch("murmurs.library.sqlite3.connect", side_effect=sqlite3.OperationalError("busy")),
                patch("murmurs.library.time.sleep"),
                self.assertRaises(AppleLibraryUnreadable) as ctx,
            ):
                snapshot(lib, dest_dir, retries=2)
            self.assertIn("Could not snapshot", str(ctx.exception))

    def test_rows_from_db_schema_changed(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "CloudRecordings.db"
            con = sqlite3.connect(db)
            con.execute("CREATE TABLE ZFOLDER (Z_PK INTEGER PRIMARY KEY)")
            con.execute("CREATE TABLE ZCLOUDRECORDING (Z_PK INTEGER PRIMARY KEY)")
            con.commit()
            con.close()
            with self.assertRaises(AppleSchemaChanged) as ctx:
                rows_from_db(db, Path(tmp))
            self.assertIn("ZCLOUDRECORDING", str(ctx.exception))
            self.assertIn("ZFOLDER", str(ctx.exception))

    def test_rows_from_db_fallbacks_skips_and_containment(self):
        with tempfile.TemporaryDirectory() as tmp:
            outside = Path(tmp) / "outside.m4a"
            outside.write_bytes(m4a([("Secret", 0.0)]))
            rows = [
                (1, None, 10.0, "No date", None, None, "ID-SKIP-1", None),
                (2, 818288140.0, 10.0, "No id", None, None, None, None),
                (3, 818288140.0, 10.0, "Bad id", None, None, "../escape", None),
                (4, 818288140.0, None, None, "Custom label", None, "ID-CUSTOM", None),
                (5, 818288150.0, 12.5, None, None, "missing.m4a", "ID-UNTITLED", None),
                (6, 818288160.0, 12.5, "Traversal", None, "../outside.m4a", "ID-TRAV", None),
                (7, 818288170.0, 12.5, "Absolute", None, str(outside), "ID-ABS", None),
                (8, 818288180.0, 12.5, "Symlink", None, "link.m4a", "ID-LINK", None),
                (9, 818288190.0, 12.5, "DirPath", None, "subdir", "ID-DIR", None),
            ]
            lib = create_synthetic_library(Path(tmp), rows=rows, folders=[])
            (lib / "link.m4a").symlink_to(outside)
            (lib / "subdir").mkdir()

            recs = read_recordings(lib)
            by_id = {r.id: r for r in recs}
            self.assertNotIn("../escape", by_id)
            self.assertEqual((by_id["id-custom"].title, by_id["id-custom"].duration_s, by_id["id-custom"].path), ("Custom label", None, None))
            self.assertEqual((by_id["id-untitled"].title, by_id["id-untitled"].duration_s, by_id["id-untitled"].path), ("Untitled", 12.5, None))
            for blocked in ("id-trav", "id-abs", "id-link", "id-dir"):
                self.assertIsNone(by_id[blocked].path, f"{blocked} should not resolve outside library or to dir")

    def test_eviction_date_and_sort_label_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            lib = Path(tmp) / "Recordings"
            lib.mkdir()
            con = sqlite3.connect(lib / "CloudRecordings.db")
            con.execute("CREATE TABLE ZFOLDER (Z_PK INTEGER PRIMARY KEY, ZENCRYPTEDNAME TEXT)")
            con.execute(
                "CREATE TABLE ZCLOUDRECORDING (Z_PK INTEGER PRIMARY KEY, ZDATE REAL, ZDURATION REAL, "
                "ZENCRYPTEDTITLE TEXT, ZCUSTOMLABEL TEXT, ZCUSTOMLABELFORSORTING TEXT, "
                "ZEVICTIONDATE REAL, ZPATH TEXT, ZUNIQUEID TEXT, ZFOLDER INTEGER)"
            )
            con.executemany(
                "INSERT INTO ZCLOUDRECORDING VALUES (?,?,?,?,?,?,?,?,?,?)",
                [
                    (1, 818288140.0, 20.0, None, None, "Sort Fallback Title", None, None, "ACTIVE-0001", None),
                    (2, 818288200.0, 15.0, "Trashed memo", None, None, 818290000.0, None, "TRASH-0002", None),
                    (3, "not-a-date", 10.0, "Bad date", None, None, None, None, "BAD-DATE-0003", None),
                    (4, 818288210.0, "bad-dur", "Bad dur", None, None, "bad-evict", None, "BAD-DUR-0004", None),
                ],
            )
            con.commit()
            con.close()

            active_only = read_recordings(lib)
            self.assertEqual([(r.id, r.title, r.deleted_at) for r in active_only], [("active-0001", "Sort Fallback Title", None)])

            with_deleted = read_recordings(lib, include_deleted=True)
            self.assertEqual(len(with_deleted), 3)
            self.assertIsNotNone(with_deleted[1].deleted_at)
            self.assertEqual(with_deleted[1].title, "Trashed memo")
            self.assertEqual((with_deleted[2].id, with_deleted[2].duration_s, with_deleted[2].deleted_at), ("bad-dur-0004", None, None))


if __name__ == "__main__":
    unittest.main()
