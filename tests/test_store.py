"""Unit tests for murmurs.store (SQLite FTS5 cache, 100% synthetic data)."""
import sqlite3
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from helpers import box, create_synthetic_library, m4a

from murmurs import MemoNotFound, Store, export
from murmurs.library import read_recordings
from murmurs.store import line_seconds


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.lib = create_synthetic_library(Path(self.tmp.name))
        self.store = Store(self.lib, Path(self.tmp.name) / "cache")

    def tearDown(self):
        self.tmp.cleanup()

    def test_single_snapshot_and_permissions(self):
        with patch("murmurs.store.read_recordings", wraps=read_recordings) as spy:
            s = self.store.stats()
            self.assertEqual(spy.call_count, 1)
            self.assertEqual((s["recordings"], s["with_transcript"], s["audio_not_on_this_mac"]), (3, 1, 1))
            self.assertEqual(stat.S_IMODE(self.store.index_path.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(self.store.cache.stat().st_mode), 0o700)

            self.store.list()
            self.assertEqual(spy.call_count, 2)
            self.store.search("roofer")
            self.assertEqual(spy.call_count, 3)
            self.store.get("Roof plan")
            self.assertEqual(spy.call_count, 4)

    def test_status_and_list_filters_and_pagination(self):
        # refresh=False before index exists still returns recordings with has_transcript=False
        cold = self.store.list(refresh=False)
        self.assertEqual(cold["total"], 3)
        self.assertFalse(cold["memos"][0]["has_transcript"])

        out = self.store.list()
        self.assertEqual([m["title"] for m in out["memos"]], ["Roof plan", "Tap", "Not here"])
        self.assertEqual(out["memos"][0]["recorded_at"], "2026-12-06T16:15:40-06:00")
        self.assertEqual(self.store.list(folder="ideas", refresh=False)["total"], 1)
        self.assertEqual(self.store.list(since="2026-12-06", refresh=False)["total"], 1)
        self.assertEqual(self.store.list(until="2026-12-05", refresh=False)["total"], 2)
        self.assertEqual(self.store.list(title="roof", refresh=False)["total"], 1)
        paged = self.store.list(limit=1, offset=1, refresh=False)
        self.assertEqual([m["title"] for m in paged["memos"]], ["Tap"])

    def test_date_validation(self):
        for bad in ("2026-1-5", "Dec 1", "2026/12/01", "2026-02-30"):
            with self.assertRaises(ValueError):
                self.store.list(since=bad, refresh=False)
            with self.assertRaises(ValueError):
                self.store.search("roof", until=bad)

    def test_stats_empty_library(self):
        with tempfile.TemporaryDirectory() as tmp:
            empty_lib = create_synthetic_library(Path(tmp), rows=[], folders=[])
            st = Store(empty_lib, Path(tmp) / "cache").stats()
            self.assertEqual((st["recordings"], st["first"], st["last"], st["hours"]), (0, None, None, 0.0))

    def test_corrupt_index_rebuilds_and_read_row_guards(self):
        self.assertIsNone(self.store._read_row("aaaaaaaa-0001"))
        self.store.refresh()
        self.store.index_path.write_bytes(b"corrupt sqlite bytes")
        # Refresh automatically rebuilds corrupt index.sqlite
        counts = self.store.refresh()
        self.assertEqual(counts["written"], 1)
        # _read_row handles sqlite3.DatabaseError cleanly
        with patch("murmurs.store._connect_index", side_effect=sqlite3.DatabaseError("locked")):
            self.assertIsNone(self.store._read_row("aaaaaaaa-0001"))

    def test_unreadable_stat_and_build_in_sync(self):
        real_sig = export.signature

        def fail_on_audio(rec):
            if rec.path is not None:
                raise OSError("evicted")
            return real_sig(rec)

        with patch("murmurs.store.export.signature", side_effect=fail_on_audio):
            c1 = self.store.refresh()
        self.assertEqual(c1["unreadable"], 2)
        with patch("murmurs.store.export.build", side_effect=OSError("io fail")):
            c2 = self.store.refresh()
        self.assertEqual(c2["unreadable"], 2)

    def test_search_words_phrase_timestamps_stripped_and_limit(self):
        hit = self.store.search("roofer monday")["hits"][0]
        self.assertEqual((hit["title"], hit["at_s"]), ("Roof plan", 8))
        self.assertEqual(self.store.search('"roof leaks"')["memos_matched"], 1)
        self.assertEqual(self.store.search("roof tuesday")["memos_matched"], 0)
        # Words in different paragraphs match FTS5 candidate but not same-paragraph check
        self.assertEqual(self.store.search("leaks monday")["memos_matched"], 0)
        # Timestamps like [0:08] must NOT match numeric or timestamp queries
        self.assertEqual(self.store.search("08")["memos_matched"], 0)
        self.assertEqual(self.store.search('"0:08"')["memos_matched"], 0)
        # Empty / punctuation-only query
        empty = self.store.search("   !!!")
        self.assertEqual(empty, {"memos_matched": 0, "returned": 0, "hits": [], "speakers": "not identified"})
        # Date filtering skips memo outside range
        self.assertEqual(self.store.search("roof", until="2026-12-05")["memos_matched"], 0)
        self.assertEqual(self.store.search("roof", since="2026-12-07")["memos_matched"], 0)
        # Limit truncates returned hits when multiple paragraphs match
        limited = self.store.search("the", limit=1)
        self.assertEqual((limited["memos_matched"], limited["returned"]), (1, 1))

    def test_get_by_prefix_title_span_pagination_speakers_and_words(self):
        self.assertIn("[0:00] The roof leaks.", self.store.get("aaaaaaaa")["text"])
        self.assertEqual(self.store.get("roof plan", start_s=5)["text"], "[0:08] Call the roofer Monday.")
        self.assertEqual(self.store.get("roof plan", end_s=5)["text"], "[0:00] The roof leaks.")
        page1 = self.store.get("roof plan", max_chars=15, offset_chars=0)
        self.assertEqual(page1["next_offset_chars"], 15)
        page2 = self.store.get("roof plan", max_chars=200, offset_chars=page1["next_offset_chars"])
        self.assertNotIn("next_offset_chars", page2)
        no_tx = self.store.get("Tap")
        self.assertIsNone(no_tx["text"])
        self.assertEqual(no_tx["speakers"], "not identified")
        with self.assertRaises(MemoNotFound):
            self.store.get("nothing")

        _, words = self.store.get_words("Roof plan")
        self.assertEqual(len(words), 7)
        self.assertEqual(self.store.get_words("Tap")[1], [])
        self.assertEqual(self.store.get_words("Not here")[1], [])

    def test_removed_and_deleted_memos_pruned_from_fts_cache(self):
        self.assertEqual(self.store.search("roofer")["memos_matched"], 1)
        # Replace audio with an untranscribed file -> live FTS5 cache prunes stale text
        (self.lib / "20261206 161540-AAAA0001.m4a").write_bytes(box(b"ftyp", b"M4A ") + box(b"mdat", b"\x00" * 16))
        self.assertEqual(self.store.search("roofer")["memos_matched"], 0)
        self.assertIsNone(self.store.get("Roof plan")["text"])

        # Delete row from DB -> pruned cleanly from index.sqlite
        con = sqlite3.connect(self.lib / "CloudRecordings.db")
        con.execute("DELETE FROM ZCLOUDRECORDING WHERE Z_PK = 2")
        con.commit()
        con.close()
        self.store.refresh()
        self.assertEqual(self.store.list(refresh=False)["total"], 2)

    def test_find_ambiguous_prefix_and_title_tie(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows = [
                (1, 818200000.0, 10.0, "Same", None, "20261205 100000-1.m4a", "11111111-aaaa", None),
                (2, 818288140.0, 10.0, "Same", None, "20261206 161540-2.m4a", "11111111-bbbb", None),
            ]
            lib = create_synthetic_library(Path(tmp), rows=rows, folders=[])
            (lib / rows[1][5]).write_bytes(m4a([("Newest", 0.0)]))
            st = Store(lib, Path(tmp) / "cache")
            with self.assertRaises(MemoNotFound) as ctx:
                st.find("11111111")
            self.assertIn("matches 2 memos", str(ctx.exception))
            self.assertEqual(st.find("same").id, "11111111-bbbb")

    def test_second_refresh_reads_nothing_new(self):
        self.store.refresh()
        counts = self.store.refresh()
        self.assertEqual((counts["written"], counts["unchanged"], counts["no_transcript"]), (0, 1, 1))
        self.assertTrue(self.store.index_path.exists())

    def test_line_seconds(self):
        self.assertEqual(line_seconds("[0:08] hello"), 8)
        self.assertEqual(line_seconds("[1:02:03] long"), 3723)
        self.assertEqual(line_seconds("plain line without timestamp"), 0)


if __name__ == "__main__":
    unittest.main()
