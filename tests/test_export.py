"""Unit tests for murmurs.export (100% synthetic data)."""
import json
import os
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

from murmurs import Word, export
from murmurs.library import Recording


class ExportTest(unittest.TestCase):
    def test_stamp_signature_parse_since_and_formatters(self):
        self.assertEqual(export.stamp(0), "0:00")
        self.assertEqual(export.stamp(65_000), "1:05")
        self.assertEqual(export.stamp(3_661_000), "1:01:01")
        dt = datetime(2026, 12, 6, 22, 0, 0, tzinfo=timezone.utc)
        rec = Recording("abc", "Title", dt, 0, None, "Ideas", None)
        sig_parts = json.loads(export.signature(rec))
        self.assertEqual(sig_parts[0], export.EXTRACTOR_VERSION)
        self.assertEqual(sig_parts[1], export.SCHEMA)
        self.assertEqual(sig_parts[2:4], ["Title", "Ideas"])
        self.assertEqual(export.parse_since("2026-12-06"), datetime(2026, 12, 6, tzinfo=timezone.utc))
        with self.assertRaises(ValueError):
            export.parse_since("not-a-date")

        words = [
            Word("R&D", 0, 300),
            Word("a<b-->c.", 300, 900),
            Word("Next", 3000, 3000),
        ]
        srt = export.format_srt(words)
        self.assertIn("1\n00:00:00,000 --> 00:00:00,900\nR&D a<b->c.", srt)
        self.assertIn("2\n00:00:03,000 --> 00:00:03,001\nNext", srt)
        self.assertEqual(export.format_srt([]), "")

        vtt = export.format_vtt(words)
        self.assertTrue(vtt.startswith("WEBVTT\n\n"))
        self.assertIn("00:00:00.000 --> 00:00:00.900\nR&amp;D a&lt;b--&gt;c.", vtt)
        self.assertIn("00:00:03.000 --> 00:00:03.001\nNext", vtt)
        self.assertEqual(export.format_vtt([]), "WEBVTT\n")

        md = export.format_markdown(
            {
                "id": "abc",
                "title": 'Line1\nLine2: "Test"',
                "recorded_at": "2026-12-06T16:15:40-06:00",
                "recorded_at_utc": "2026-12-06T22:15:40+00:00",
                "duration_s": 12.5,
                "folder": None,
                "language": "en-US",
                "words": 3,
                "speakers": "not identified",
                "audio_path": "/tmp/a.m4a",
                "text": "[0:00] Hello world.",
            }
        )
        self.assertTrue(md.startswith("---\n"))
        self.assertIn("folder: null\n", md)
        self.assertIn("duration_s: 12.5\n", md)
        self.assertIn('# Line1 Line2: "Test"\n\n[0:00] Hello world.\n', md)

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

    def test_refuses_overlap_symlinks_non_dir_and_bad_format(self):
        with tempfile.TemporaryDirectory() as tmp:
            lib = create_synthetic_library(Path(tmp))
            with self.assertRaises(ValueError):
                export.run(lib, lib)
            with self.assertRaises(ValueError):
                export.run(lib / "nested", lib)
            with self.assertRaises(ValueError):
                export.run(Path(tmp) / "out", lib, fmt="docx")

            # Existing file as output dir raises ValueError
            not_a_dir = Path(tmp) / "file.txt"
            not_a_dir.write_text("hi")
            with self.assertRaises(ValueError):
                export.run(not_a_dir, lib)

            # Symlinked output dir rejected
            real_out = Path(tmp) / "real_out"
            real_out.mkdir()
            sym_out = Path(tmp) / "sym_out"
            sym_out.symlink_to(real_out)
            with self.assertRaises(ValueError):
                export.run(sym_out, lib)

            # Symlinked lock file rejected
            locked_out = Path(tmp) / "locked_out"
            locked_out.mkdir()
            (locked_out / ".murmurs.lock").symlink_to(not_a_dir)
            with self.assertRaises(ValueError):
                export.run(locked_out, lib)

            # Existing shared directory is NOT silently chmodded
            shared = Path(tmp) / "shared"
            shared.mkdir()
            os.chmod(shared, 0o755)
            export.run(shared, lib)
            self.assertEqual(stat.S_IMODE(shared.stat().st_mode), 0o755)

    def test_export_md_vtt_srt_incremental_and_safe_prune(self):
        with tempfile.TemporaryDirectory() as tmp:
            lib = create_synthetic_library(Path(tmp))
            for fmt, needle in (
                ("md", "# Roof plan"),
                ("vtt", "WEBVTT\n\n00:00:00.000 --> 00:00:00.900\nThe roof leaks."),
                ("srt", "1\n00:00:00,000 --> 00:00:00,900\nThe roof leaks."),
            ):
                out = Path(tmp) / f"out_{fmt}"
                first = export.run(out, lib, fmt=fmt)
                self.assertEqual(first["written"], 1)
                dest = out / "2026" / f"aaaaaaaa-0001.{fmt}"
                self.assertTrue(dest.exists())
                self.assertEqual(stat.S_IMODE(dest.stat().st_mode), 0o600)
                self.assertIn(needle, dest.read_text(encoding="utf-8"))
                second = export.run(out, lib, fmt=fmt)
                self.assertEqual((second["written"], second["unchanged"]), (0, 1))
                # Truncated output is rewritten even if manifest matches
                dest.write_text("")
                self.assertEqual(export.run(out, lib, fmt=fmt)["written"], 1)

            # Prune on Markdown keeps unrelated user file 2026/notes.md while removing deleted murmurs export
            md_out = Path(tmp) / "out_md"
            user_note = md_out / "2026" / "notes.md"
            user_note.write_text("# My personal note\n")
            stale_tracked = md_out / "2026" / "old-memo.md"
            stale_tracked.write_text("stale")
            manifest_path = md_out / ".exported.md.json"
            m = json.loads(manifest_path.read_text())
            m["old-memo"] = "old-sig"
            manifest_path.write_text(json.dumps(m))
            export.run(md_out, lib, fmt="md", prune=True)
            self.assertTrue(user_note.exists())
            self.assertFalse(stale_tracked.exists())
            self.assertNotIn("old-memo", json.loads(manifest_path.read_text()))
            # Second prune run with no stale manifest entries is a clean no-op
            self.assertEqual(export.run(md_out, lib, fmt="md", prune=True)["unchanged"], 1)

    def test_run_incremental_since_dry_run_permissions_and_corrupt_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            lib = create_synthetic_library(Path(tmp))
            out = Path(tmp) / "export"

            dry = export.run(out, lib, dry_run=True)
            self.assertEqual((dry["recordings"], dry["written"], dry["no_transcript"], dry["no_audio_here"]), (3, 1, 1, 1))
            self.assertFalse(out.exists())

            first = export.run(out, lib)
            self.assertEqual(first["written"], 1)
            memo_file = out / "2026" / "aaaaaaaa-0001.json"
            self.assertTrue(memo_file.exists())
            self.assertEqual(stat.S_IMODE(out.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE(memo_file.parent.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE(memo_file.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE((out / ".murmurs.lock").stat().st_mode), 0o600)
            self.assertTrue((out / ".skipped.json").exists())

            second = export.run(out, lib)
            self.assertEqual((second["written"], second["unchanged"], second["no_transcript"]), (0, 1, 1))

            con = sqlite3.connect(lib / "CloudRecordings.db")
            con.execute("INSERT INTO ZFOLDER VALUES (2, 'Projects')")
            con.execute("UPDATE ZCLOUDRECORDING SET ZFOLDER = 2 WHERE Z_PK = 1")
            con.commit()
            con.close()
            moved = export.run(out, lib)
            self.assertEqual(moved["written"], 1)
            self.assertEqual(json.loads(memo_file.read_text())["folder"], "Projects")

            filtered = export.run(out, lib, since=export.parse_since("2026-12-06"))
            self.assertEqual((filtered["recordings"], filtered["in_range"], filtered["unchanged"]), (3, 1, 1))

            memo_file.write_text("{corrupt")
            (out / ".skipped.json").write_text("[1, 2, 3]")
            recovered = export.run(out, lib)
            self.assertEqual((recovered["written"], recovered["no_transcript"]), (1, 1))
            self.assertEqual(json.loads(memo_file.read_text())["speakers"], "not identified")

            (out / ".skipped.json").write_text("{bad")
            self.assertEqual(export.run(out, lib)["unchanged"], 1)

            doc = json.loads(memo_file.read_text())
            doc["signature"] = "stale"
            memo_file.write_text(json.dumps(doc))
            self.assertEqual(export.run(out, lib)["written"], 1)

    def test_prune_preserves_unreadable_and_user_files_and_concurrent(self):
        with tempfile.TemporaryDirectory() as tmp:
            lib = create_synthetic_library(Path(tmp))
            cache = Path(tmp) / "cache"
            export.run(cache, lib, prune=True)
            memo_file = cache / "2026" / "aaaaaaaa-0001.json"
            self.assertTrue(memo_file.exists())

            # Unrelated JSON file is preserved during prune, while murmurs-owned stale JSON is removed
            (cache / "notes").mkdir()
            unrelated = cache / "2026" / "unrelated.json"
            unrelated.write_text('{"custom": true}')
            stale = cache / "2026" / "stale-id.json"
            stale.write_text('{"schema": 2, "signature": "x", "speakers": "not identified"}')
            export.run(cache, lib, prune=True)
            self.assertFalse(stale.exists())
            self.assertTrue(unrelated.exists())
            self.assertTrue((cache / "notes").exists())

            # Unreadable on cold output dir (dest does not exist yet)
            cold_out = Path(tmp) / "cold_out"
            with patch("murmurs.export.signature", side_effect=OSError("evicted")):
                self.assertEqual(export.run(cold_out, lib)["unreadable"], 2)
            with patch("murmurs.export.build_with_words", side_effect=OSError("io fail")):
                self.assertEqual(export.run(cold_out, lib)["unreadable"], 2)

            # Temporarily unreadable recording preserves its previous export under prune=True
            with patch("murmurs.export.signature", side_effect=OSError("evicted")):
                c1 = export.run(cache, lib, prune=True)
            self.assertEqual(c1["unreadable"], 2)
            self.assertTrue(memo_file.exists())

            # Force signature mismatch so build_with_words runs and raises OSError -> still preserves dest
            doc = json.loads(memo_file.read_text())
            doc["signature"] = "stale"
            memo_file.write_text(json.dumps(doc))
            with patch("murmurs.export.build_with_words", side_effect=OSError("io fail")):
                c2 = export.run(cache, lib, prune=True)
            self.assertEqual(c2["unreadable"], 1)
            self.assertTrue(memo_file.exists())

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

            audio_path = lib / "20261206 161540-AAAA0001.m4a"
            audio_path.write_bytes(box(b"ftyp", b"M4A ") + box(b"mdat", b"\x00" * 16))
            res = export.run(cache, lib, prune=True)
            self.assertEqual(res["no_transcript"], 2)
            self.assertFalse(memo_file.exists())

            memo_file.write_text("{}")
            export.run(cache, lib, prune=True)
            self.assertFalse(memo_file.exists())

            memo_file.write_text("{}")
            audio_path.unlink()
            export.run(cache, lib, prune=True)
            self.assertFalse(memo_file.exists())

            con = sqlite3.connect(lib / "CloudRecordings.db")
            con.execute("DELETE FROM ZCLOUDRECORDING WHERE Z_PK = 2")
            con.commit()
            con.close()
            export.run(cache, lib, prune=True)
            self.assertNotIn("bbbbbbbb-0002", json.loads((cache / ".skipped.json").read_text()))

            with (
                patch("murmurs.export.os.replace", side_effect=RuntimeError("boom")),
                self.assertRaises(RuntimeError),
            ):
                export._write(cache / "2026" / "fail.json", {"a": 1})
            self.assertEqual(list((cache / "2026").glob("*.tmp")), [])


if __name__ == "__main__":
    unittest.main()
