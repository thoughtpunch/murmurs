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
from murmurs.store import _connect_readonly_index, _connect_writable_index, line_seconds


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

    def test_validation_dates_and_ranges(self):
        for bad in ("2026-1-5", "Dec 1", "2026/12/01", "2026-02-30"):
            with self.assertRaises(ValueError):
                self.store.list(since=bad, refresh=False)
            with self.assertRaises(ValueError):
                self.store.search("roof", until=bad)
        with self.assertRaises(ValueError):
            self.store.list(limit=0, refresh=False)
        with self.assertRaises(ValueError):
            self.store.list(offset=-1, refresh=False)
        with self.assertRaises(ValueError):
            self.store.search("roof", context=-1)
        with self.assertRaises(ValueError):
            self.store.get("Roof plan", start_s=-1)
        with self.assertRaises(ValueError):
            self.store.get("Roof plan", end_s=-1)
        with self.assertRaises(ValueError):
            self.store.get("Roof plan", start_s=10, end_s=5)

    def test_stats_empty_library(self):
        with tempfile.TemporaryDirectory() as tmp:
            empty_lib = create_synthetic_library(Path(tmp), rows=[], folders=[])
            st = Store(empty_lib, Path(tmp) / "cache").stats()
            self.assertEqual((st["recordings"], st["first"], st["last"], st["hours"]), (0, None, None, 0.0))

    def test_index_ownership_corrupt_locked_and_migration(self):
        # Legacy v0.1 cache files are cleaned up on upgrade while unrelated files are kept
        cache = self.store.cache
        (cache / "2026").mkdir(parents=True)
        (cache / "notes").mkdir()
        legacy_memo = cache / "2026" / "old.json"
        legacy_memo.write_text('{"schema": 2, "signature": "old", "speakers": "not identified"}')
        unrelated = cache / "2026" / "keep.json"
        unrelated.write_text('{"custom": 1}')
        (cache / ".skipped.json").write_text("{}")
        self.store.refresh()
        self.assertFalse(legacy_memo.exists())
        self.assertFalse((cache / ".skipped.json").exists())
        self.assertTrue(unrelated.exists())

        # Corrupt DB (not a database) is rebuilt cleanly
        self.store.index_path.write_bytes(b"corrupt sqlite bytes")
        self.assertEqual(self.store.refresh()["written"], 1)

        # Schema/library mismatch triggers clean rebuild
        other_lib = create_synthetic_library(Path(self.tmp.name) / "other_lib")
        other_store = Store(other_lib, cache)
        self.assertEqual(other_store.refresh()["written"], 1)

        # Unrelated SQLite DB without meta or with non-murmurs app is NEVER overwritten
        foreign_no_meta = Path(self.tmp.name) / "foreign1.sqlite"
        con = sqlite3.connect(foreign_no_meta)
        con.execute("CREATE TABLE other_app (x INT)")
        con.commit()
        con.close()
        with self.assertRaises(RuntimeError):
            _connect_writable_index(foreign_no_meta, str(self.lib.resolve()))
        self.assertTrue(foreign_no_meta.exists())

        foreign_meta = Path(self.tmp.name) / "foreign2.sqlite"
        con = sqlite3.connect(foreign_meta)
        con.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)")
        con.execute("INSERT INTO meta VALUES ('app', 'someone_else')")
        con.commit()
        con.close()
        with self.assertRaises(RuntimeError):
            _connect_writable_index(foreign_meta, str(self.lib.resolve()))
        self.assertIsNone(_connect_readonly_index(foreign_meta))

        # Empty pre-created SQLite file is initialized cleanly
        empty_db = Path(self.tmp.name) / "empty.sqlite"
        empty_db.write_bytes(b"")
        conn = _connect_writable_index(empty_db, str(self.lib.resolve()))
        conn.close()

        # Symlinked DB path rejected
        sym_db = Path(self.tmp.name) / "sym.sqlite"
        sym_db.symlink_to(empty_db)
        with self.assertRaises(ValueError):
            _connect_writable_index(sym_db, str(self.lib.resolve()))
        self.assertIsNone(_connect_readonly_index(sym_db))

        # Non-corrupt DatabaseError (e.g. locked) propagates without unlinking
        with (
            patch("murmurs.store._open_private_sqlite", side_effect=sqlite3.OperationalError("database is locked")),
            self.assertRaises(sqlite3.OperationalError),
        ):
            _connect_writable_index(self.store.index_path, str(self.lib.resolve()))
        self.assertTrue(self.store.index_path.exists())

        with (
            patch("murmurs.store._open_private_sqlite", side_effect=sqlite3.DatabaseError("file is not a database")),
            self.assertRaises(sqlite3.DatabaseError),
        ):
            _connect_writable_index(self.store.index_path, str(self.lib.resolve()))

        # Non-corrupt error during table inspection propagates without unlinking
        class FakeConn:
            def execute(self, *args, **kwargs):
                raise sqlite3.OperationalError("database is locked")

            def close(self):
                pass

        with (
            patch("murmurs.store._open_private_sqlite", return_value=FakeConn()),
            self.assertRaises(sqlite3.OperationalError),
        ):
            _connect_writable_index(empty_db, str(self.lib.resolve()))

        class CorruptConn:
            def execute(self, *args, **kwargs):
                raise sqlite3.DatabaseError("database disk image is malformed")

            def close(self):
                pass

        from murmurs.store import _open_private_sqlite as real_open

        calls = {"n": 0}

        def corrupt_once(path):
            calls["n"] += 1
            if calls["n"] == 1:
                return CorruptConn()
            return real_open(path)

        with patch("murmurs.store._open_private_sqlite", side_effect=corrupt_once):
            c = _connect_writable_index(empty_db, str(self.lib.resolve()))
            c.close()

        # _connect_readonly_index handles corrupt DB cleanly
        corrupt_ro = Path(self.tmp.name) / "corrupt_ro.sqlite"
        corrupt_ro.write_bytes(b"not sqlite")
        self.assertIsNone(_connect_readonly_index(corrupt_ro))

    def test_include_deleted_uses_separate_index_and_surfaces_deleted_at(self):
        with tempfile.TemporaryDirectory() as tmp:
            lib = Path(tmp) / "Recordings"
            lib.mkdir()
            con = sqlite3.connect(lib / "CloudRecordings.db")
            con.execute("CREATE TABLE ZFOLDER (Z_PK INTEGER PRIMARY KEY, ZENCRYPTEDNAME TEXT)")
            con.execute(
                "CREATE TABLE ZCLOUDRECORDING (Z_PK INTEGER PRIMARY KEY, ZDATE REAL, ZDURATION REAL, "
                "ZENCRYPTEDTITLE TEXT, ZCUSTOMLABEL TEXT, ZEVICTIONDATE REAL, ZPATH TEXT, ZUNIQUEID TEXT, ZFOLDER INTEGER)"
            )
            con.execute(
                "INSERT INTO ZCLOUDRECORDING VALUES (1, 818288140.0, 10.0, 'Trashed', NULL, 818290000.0, NULL, 'DEL-0001', NULL)"
            )
            con.commit()
            con.close()
            cache = Path(tmp) / "cache"
            st_default = Store(lib, cache, include_deleted=False)
            st_all = Store(lib, cache, include_deleted=True)
            self.assertNotEqual(st_default.index_path, st_all.index_path)
            self.assertEqual(st_default.list()["total"], 0)
            listed = st_all.list()
            self.assertEqual(listed["total"], 1)
            self.assertIn("deleted_at", listed["memos"][0])

    def test_unreadable_clears_stale_transcript(self):
        # Cold build() failure (prev is None) counts as unreadable cleanly
        with patch("murmurs.store.export.build", side_effect=OSError("cold fail")):
            self.assertEqual(self.store.refresh()["unreadable"], 2)

        # First index Roof plan cleanly
        self.assertEqual(self.store.search("roofer")["memos_matched"], 1)

        # Simulate stat() failing -> clears stale cached transcript
        real_sig = export.signature

        def fail_on_audio(rec):
            if rec.path is not None:
                raise OSError("evicted")
            return real_sig(rec)

        with patch("murmurs.store.export.signature", side_effect=fail_on_audio):
            c1 = self.store.refresh()
        self.assertEqual(c1["unreadable"], 2)
        self.assertEqual(self.store.list(refresh=False)["memos"][0]["has_transcript"], False)

        # Re-index, then simulate build() failing on updated audio -> clears stale transcript
        self.store.refresh()
        audio_path = self.lib / "20261206 161540-AAAA0001.m4a"
        audio_path.write_bytes(audio_path.read_bytes() + b"\x00")
        with patch("murmurs.store.export.build", side_effect=OSError("io fail")):
            c2 = self.store.refresh()
        self.assertEqual(c2["unreadable"], 1)
        self.assertEqual(self.store.list(refresh=False)["memos"][0]["has_transcript"], False)

    def test_search_words_phrase_substring_timestamps_and_limit(self):
        hit = self.store.search("roofer monday")["hits"][0]
        self.assertEqual((hit["title"], hit["at_s"]), ("Roof plan", 8))
        # Quoted exact substring (including mid-word substring!) works
        self.assertEqual(self.store.search('"roof leaks"')["memos_matched"], 1)
        self.assertEqual(self.store.search('"oof leak"')["memos_matched"], 1)
        self.assertEqual(self.store.search("roof tuesday")["memos_matched"], 0)
        self.assertEqual(self.store.search("leaks monday")["memos_matched"], 0)
        # Timestamps like [0:08] must NOT match numeric or timestamp queries
        self.assertEqual(self.store.search("08")["memos_matched"], 0)
        self.assertEqual(self.store.search('"0:08"')["memos_matched"], 0)
        empty = self.store.search("   !!!")
        self.assertEqual(empty, {"memos_matched": 0, "returned": 0, "hits": [], "speakers": "not identified"})
        self.assertEqual(self.store.search("roof", until="2026-12-05")["memos_matched"], 0)
        self.assertEqual(self.store.search("roof", since="2026-12-07")["memos_matched"], 0)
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

    def test_removed_offloaded_and_deleted_memos_pruned_from_fts_cache(self):
        self.assertEqual(self.store.search("roofer")["memos_matched"], 1)
        audio_path = self.lib / "20261206 161540-AAAA0001.m4a"
        audio_path.write_bytes(box(b"ftyp", b"M4A ") + box(b"mdat", b"\x00" * 16))
        self.assertEqual(self.store.search("roofer")["memos_matched"], 0)
        self.assertIsNone(self.store.get("Roof plan")["text"])

        # Restore transcript then offload audio -> transcript cleared
        audio_path.write_bytes(m4a([("Back", 0.0)]))
        self.assertEqual(self.store.search("back")["memos_matched"], 1)
        audio_path.unlink()
        self.assertEqual(self.store.search("back")["memos_matched"], 0)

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
