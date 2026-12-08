"""Unit tests for murmurs.store (100% synthetic data)."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from helpers import box, create_synthetic_library, m4a

from murmurs import MemoNotFound, Store
from murmurs.store import line_seconds


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.lib = create_synthetic_library(Path(self.tmp.name))
        self.store = Store(self.lib, Path(self.tmp.name) / "cache")

    def tearDown(self):
        self.tmp.cleanup()

    def test_status_and_list_filters_and_pagination(self):
        s = self.store.stats()
        self.assertEqual((s["recordings"], s["with_transcript"], s["audio_not_on_this_mac"]), (3, 1, 1))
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

    def test_corrupt_cache_doc_returns_none(self):
        self.store.refresh()
        cached = self.store.cache / "2026" / "aaaaaaaa-0001.json"
        cached.write_text("{broken")
        recs = self.store.recordings()
        self.assertIsNone(self.store._doc(recs[-1]))

    def test_search_words_phrase_timestamps_stripped_and_limit(self):
        hit = self.store.search("roofer monday")["hits"][0]
        self.assertEqual((hit["title"], hit["at_s"]), ("Roof plan", 8))
        self.assertEqual(self.store.search('"roof leaks"')["memos_matched"], 1)
        self.assertEqual(self.store.search("roof tuesday")["memos_matched"], 0)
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

    def test_get_by_prefix_title_span_pagination_and_speakers(self):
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

    def test_removed_transcript_is_pruned_from_live_search(self):
        self.assertEqual(self.store.search("roofer")["memos_matched"], 1)
        # Replace audio with an untranscribed file -> live cache prunes stale text
        (self.lib / "20261206 161540-AAAA0001.m4a").write_bytes(box(b"ftyp", b"M4A ") + box(b"mdat", b"\x00" * 16))
        self.assertEqual(self.store.search("roofer")["memos_matched"], 0)
        self.assertIsNone(self.store.get("Roof plan")["text"])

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
        self.assertEqual(self.store.refresh()["written"], 0)
        self.assertTrue((self.store.cache / ".skipped.json").exists())

    def test_line_seconds(self):
        self.assertEqual(line_seconds("[0:08] hello"), 8)
        self.assertEqual(line_seconds("[1:02:03] long"), 3723)
        self.assertEqual(line_seconds("plain line without timestamp"), 0)


if __name__ == "__main__":
    unittest.main()
