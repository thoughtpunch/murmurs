"""Unit tests for murmurs.export (100% synthetic data)."""
import json
import os
import stat
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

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
        rec = Recording("abc", "Title", dt, 0, None, None, None)
        self.assertEqual(export.signature(rec), f"{export.SCHEMA}:Title:0:0")
        self.assertEqual(export.parse_since("2026-12-06"), datetime(2026, 12, 6, tzinfo=timezone.utc))
        with self.assertRaises(ValueError):
            export.parse_since("not-a-date")

    def test_build_none_cases(self):
        dt = datetime(2026, 12, 6, 22, 0, 0, tzinfo=timezone.utc)
        self.assertIsNone(export.build(Recording("a", "No path", dt, 0, 5.0, None, None)))

        with tempfile.TemporaryDirectory() as tmp:
            # File with no transcript
            p1 = Path(tmp) / "no_tsrp.m4a"
            p1.write_bytes(box(b"ftyp", b"M4A "))
            self.assertIsNone(export.build(Recording("b", "No tsrp", dt, 0, 5.0, None, p1)))

            # File with transcript payload containing zero words
            empty_json = json.dumps({"attributedString": {"runs": [], "attributeTable": []}}).encode()
            p2 = Path(tmp) / "empty_words.m4a"
            p2.write_bytes(box(b"tsrp", empty_json))
            self.assertIsNone(export.build(Recording("c", "Empty words", dt, 0, None, None, p2)))

    def test_run_incremental_since_dry_run_and_corrupt_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            lib = create_synthetic_library(Path(tmp))
            out = Path(tmp) / "export"

            # Dry run writes nothing
            dry = export.run(out, lib, dry_run=True)
            self.assertEqual((dry["recordings"], dry["written"], dry["no_transcript"], dry["no_audio_here"]), (3, 1, 1, 1))
            self.assertFalse(out.exists())

            # Real run writes JSON (0600) inside 0700 dir and .skipped.json
            first = export.run(out, lib)
            self.assertEqual(first["written"], 1)
            memo_file = out / "2026" / "aaaaaaaa-0001.json"
            self.assertTrue(memo_file.exists())
            self.assertEqual(stat.S_IMODE(memo_file.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(memo_file.parent.stat().st_mode), 0o700)
            self.assertTrue((out / ".skipped.json").exists())

            # Second run hits unchanged + skipped cache
            second = export.run(out, lib)
            self.assertEqual((second["written"], second["unchanged"], second["no_transcript"]), (0, 1, 1))

            # --since filters out older memos
            filtered = export.run(out, lib, since=export.parse_since("2026-12-06"))
            self.assertEqual((filtered["recordings"], filtered["in_range"], filtered["unchanged"]), (3, 1, 1))

            # Corrupt existing output JSON & corrupt .skipped.json recover cleanly
            memo_file.write_text("{corrupt")
            (out / ".skipped.json").write_text("{corrupt")
            recovered = export.run(out, lib)
            self.assertEqual((recovered["written"], recovered["no_transcript"]), (1, 1))
            self.assertEqual(json.loads(memo_file.read_text())["speakers"], "not identified")

            # Signature mismatch rewrites file
            doc = json.loads(memo_file.read_text())
            doc["signature"] = "stale"
            memo_file.write_text(json.dumps(doc))
            rewritten = export.run(out, lib)
            self.assertEqual(rewritten["written"], 1)
            # Ensure temp file cleaned up
            self.assertFalse(os.path.exists(str(memo_file) + ".tmp"))


if __name__ == "__main__":
    unittest.main()
