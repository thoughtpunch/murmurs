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

from helpers import create_synthetic_library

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

    def test_snapshot_missing_and_permission_denied(self):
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

    def test_rows_from_db_fallbacks_and_skips(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows = [
                (1, None, 10.0, "No date", None, None, "ID-SKIP-1", None),
                (2, 818288140.0, 10.0, "No id", None, None, None, None),
                (3, 818288140.0, None, None, "Custom label", None, "ID-CUSTOM", None),
                (4, 818288150.0, 12.5, None, None, "missing.m4a", "ID-UNTITLED", None),
            ]
            lib = create_synthetic_library(Path(tmp), rows=rows, folders=[])
            recs = read_recordings(lib)
            self.assertEqual(len(recs), 2)
            self.assertEqual((recs[0].id, recs[0].title, recs[0].duration_s, recs[0].path), ("id-custom", "Custom label", None, None))
            self.assertEqual((recs[1].id, recs[1].title, recs[1].duration_s, recs[1].path), ("id-untitled", "Untitled", 12.5, None))


if __name__ == "__main__":
    unittest.main()
