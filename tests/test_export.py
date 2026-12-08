"""Unit tests for murmurs.export (100% synthetic data)."""
import json
import sqlite3
import stat
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from helpers import box, create_synthetic_library

from murmurs import export
from murmurs.library import Recording


class ExportTest(unittest.TestCase):
    def test_stamp_and_signature_and_parse_since(self):
        self.assertEqual(export.stamp(0), "0:00")
        self.assertEqual(export.stamp(65_000), "1:05")
        self.assertEqual(export.stamp(3_661_000), "1:01:01")
        dt = datetime(2026, 12, 6, 22, 0, 0, tzinfo=timezone.utc)
        rec = Recording("abc", "Title", dt, 0, None, "Ideas", None)
        self.assertEqual(export.signature(rec), f"{export.SCHEMA}:Title:Ideas:None:0:0")
        self.assertEqual(export.parse_since("2026-12-06"), datetime(2026, 12, 6, tzinfo=timezone.utc))
        with self.assertRaises(ValueError):
            export.parse_since("not-a-date")

    def test_build_none_cases(self):
        dt = datetime(2026, 12, 6, 22, 0, 0, tzinfo=timezone.utc)
        self.assertIsNone(export.build(Recording("a", "No path", dt, 0, 5.0, None, None)))

        with tempfile.TemporaryDirectory() as tmp:
            p1 = Path(tmp) / "no_tsrp.m4a"
            p1.write_bytes(box(b"ftyp", b"M4A "))
            self.assertIsNone(export.build(Recording("b", "No tsrp", dt, 0, 5.0, None, p1)))

            empty_json = json.dumps({"attributedString": {"runs": [], "attributeTable": []}}).encode()
            p2 = Path(tmp) / "empty_words.m4a"
            p2.write_bytes(box(b"tsrp", empty_json))
            self.assertIsNone(export.build(Recording("c", "Empty words", dt, 0, None, None, p2)))

    def test_refuses_output_inside_library(self):
        with tempfile.TemporaryDirectory() as tmp:
            lib = create_synthetic_library(Path(tmp))
            with self.assertRaises(ValueError):
                export.run(lib, lib)
            with self.assertRaises(ValueError):
                export.run(lib / "nested", lib)

    def test_run_incremental_since_dry_run_permissions_and_corrupt_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            lib = create_synthetic_library(Path(tmp))
            out = Path(tmp) / "export"

            # Dry run writes nothing
            dry = export.run(out, lib, dry_run=True)
            self.assertEqual((dry["recordings"], dry["written"], dry["no_transcript"], dry["no_audio_here"]), (3, 1, 1, 1))
            self.assertFalse(out.exists())

            # Real run writes JSON (0600) inside 0700 top-level and 0700 year dir
            first = export.run(out, lib)
            self.assertEqual(first["written"], 1)
            memo_file = out / "2026" / "aaaaaaaa-0001.json"
            self.assertTrue(memo_file.exists())
            self.assertEqual(stat.S_IMODE(out.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE(memo_file.parent.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE(memo_file.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE((out / ".murmurs.lock").stat().st_mode), 0o600)
            self.assertTrue((out / ".skipped.json").exists())

            # Second run hits unchanged + skipped cache
            second = export.run(out, lib)
            self.assertEqual((second["written"], second["unchanged"], second["no_transcript"]), (0, 1, 1))

            # Moving memo to another folder updates signature and re-exports
            con = sqlite3.connect(lib / "CloudRecordings.db")
            con.execute("INSERT INTO ZFOLDER VALUES (2, 'Projects')")
            con.execute("UPDATE ZCLOUDRECORDING SET ZFOLDER = 2 WHERE Z_PK = 1")
            con.commit()
            con.close()
            moved = export.run(out, lib)
            self.assertEqual(moved["written"], 1)
            self.assertEqual(json.loads(memo_file.read_text())["folder"], "Projects")

            # --since filters out older memos
            filtered = export.run(out, lib, since=export.parse_since("2026-12-06"))
            self.assertEqual((filtered["recordings"], filtered["in_range"], filtered["unchanged"]), (3, 1, 1))

            # Corrupt existing output JSON & non-dict .skipped.json recover cleanly
            memo_file.write_text("{corrupt")
            (out / ".skipped.json").write_text("[1, 2, 3]")
            recovered = export.run(out, lib)
            self.assertEqual((recovered["written"], recovered["no_transcript"]), (1, 1))
            self.assertEqual(json.loads(memo_file.read_text())["speakers"], "not identified")

            # Corrupt .skipped.json JSON syntax
            (out / ".skipped.json").write_text("{bad")
            self.assertEqual(export.run(out, lib)["unchanged"], 1)

            # Signature mismatch rewrites file
            doc = json.loads(memo_file.read_text())
            doc["signature"] = "stale"
            memo_file.write_text(json.dumps(doc))
            self.assertEqual(export.run(out, lib)["written"], 1)

    def test_prune_and_unreadable_and_concurrent_and_write_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            lib = create_synthetic_library(Path(tmp))
            cache = Path(tmp) / "cache"
            export.run(cache, lib, prune=True)
            memo_file = cache / "2026" / "aaaaaaaa-0001.json"
            self.assertTrue(memo_file.exists())

            # Extra non-year dir and stale year file are handled safely during prune
            (cache / "notes").mkdir()
            stale = cache / "2026" / "stale-id.json"
            stale.write_text("{}")
            export.run(cache, lib, prune=True)
            self.assertFalse(stale.exists())
            self.assertTrue((cache / "notes").exists())

            # Concurrent refreshes do not race or raise
            errors: list[Exception] = []

            def worker():
                try:
                    export.run(cache, lib, prune=True)
                except Exception as exc:
                    errors.append(exc)

            threads = [threading.Thread(target=worker) for _ in range(4)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.assertEqual(errors, [])

            # Rewriting audio without transcript prunes stale JSON on prune=True
            audio_path = lib / "20261206 161540-AAAA0001.m4a"
            audio_path.write_bytes(box(b"ftyp", b"M4A ") + box(b"mdat", b"\x00" * 16))
            res = export.run(cache, lib, prune=True)
            self.assertEqual(res["no_transcript"], 2)
            self.assertFalse(memo_file.exists())

            # Skipped hit also unlinks if a stale file reappears
            memo_file.write_text("{}")
            export.run(cache, lib, prune=True)
            self.assertFalse(memo_file.exists())

            # Offloaded audio unlinks cached file on prune=True
            memo_file.write_text("{}")
            audio_path.unlink()
            export.run(cache, lib, prune=True)
            self.assertFalse(memo_file.exists())

            # Deleted row from DB prunes its .skipped.json entry too
            con = sqlite3.connect(lib / "CloudRecordings.db")
            con.execute("DELETE FROM ZCLOUDRECORDING WHERE Z_PK = 2")
            con.commit()
            con.close()
            export.run(cache, lib, prune=True)
            self.assertNotIn("bbbbbbbb-0002", json.loads((cache / ".skipped.json").read_text()))

            # Unreadable recording on stat() and build() increments unreadable without aborting
            lib2 = create_synthetic_library(Path(tmp) / "lib2")
            out2 = Path(tmp) / "out2"
            with patch("murmurs.export.signature", side_effect=OSError("evicted")):
                c1 = export.run(out2, lib2)
            self.assertEqual(c1["unreadable"], 2)
            with patch("murmurs.export.build", side_effect=OSError("io fail")):
                c2 = export.run(out2, lib2)
            self.assertEqual(c2["unreadable"], 2)

            # _write cleans up temp file if json.dump fails
            with (
                patch("murmurs.export.json.dump", side_effect=RuntimeError("boom")),
                self.assertRaises(RuntimeError),
            ):
                export._write(out2 / "2026" / "fail.json", {"a": 1})
            self.assertEqual(list((out2 / "2026").glob("*.tmp")), [])


if __name__ == "__main__":
    unittest.main()
