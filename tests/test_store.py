"""python3 -m unittest discover -s tests   (a synthetic library; no real recordings)"""
import json
import sqlite3
import struct
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from murmurs import MemoNotFound, Store  # noqa: E402


def box(typ, body):
    return struct.pack(">I", 8 + len(body)) + typ + body


def m4a(words):
    runs, table = [], []
    for i, (w, t) in enumerate(words):
        runs += [w, i]
        table.append({"timeRange": [t, t + 0.3]})
    raw = json.dumps({"locale": {"identifier": "en_US"},
                      "attributedString": {"runs": runs, "attributeTable": table}}).encode()
    return box(b"ftyp", b"M4A ") + box(b"mdat", b"\x00" * 4096) + box(b"moov", box(b"trak", box(b"udta", box(b"tsrp", raw))))


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        lib = Path(self.tmp.name) / "Recordings"
        lib.mkdir()
        con = sqlite3.connect(lib / "CloudRecordings.db")
        con.execute("CREATE TABLE ZFOLDER (Z_PK INTEGER PRIMARY KEY, ZENCRYPTEDNAME TEXT)")
        con.execute("CREATE TABLE ZCLOUDRECORDING (Z_PK INTEGER PRIMARY KEY, ZDATE REAL, ZDURATION REAL, "
                    "ZENCRYPTEDTITLE TEXT, ZCUSTOMLABEL TEXT, ZPATH TEXT, ZUNIQUEID TEXT, ZFOLDER INTEGER)")
        con.execute("INSERT INTO ZFOLDER VALUES (1, 'Ideas')")
        # 2026-12-06 22:15:40 UTC and one day earlier, as Core Data seconds since 2001
        rows = [(1, 818288140.0, 60.0, "Roof plan", None, "20261206 161540-AAAA0001.m4a", "AAAAAAAA-0001", 1),
                (2, 818201740.0, 5.0, "Tap", None, "20261205 161540-AAAA0002.m4a", "BBBBBBBB-0002", None),
                (3, 818115340.0, 30.0, "Not here", None, "20261204 161540-AAAA0003.m4a", "CCCCCCCC-0003", None)]
        con.executemany("INSERT INTO ZCLOUDRECORDING VALUES (?,?,?,?,?,?,?,?)", rows)
        con.commit()
        con.close()
        (lib / rows[0][5]).write_bytes(m4a([("The", 0.0), ("roof", 0.3), ("leaks.", 0.6), ("Call", 8.0), ("the", 8.3), ("roofer", 8.6), ("Monday.", 9.0)]))
        (lib / rows[1][5]).write_bytes(box(b"ftyp", b"M4A ") + box(b"mdat", b"\x00" * 64))
        self.store = Store(lib, Path(self.tmp.name) / "cache")

    def tearDown(self):
        self.tmp.cleanup()

    def test_status_and_list(self):
        s = self.store.stats()
        self.assertEqual((s["recordings"], s["with_transcript"], s["audio_not_on_this_mac"]), (3, 1, 1))
        out = self.store.list()
        self.assertEqual([m["title"] for m in out["memos"]], ["Roof plan", "Tap", "Not here"])
        self.assertEqual(out["memos"][0]["recorded_at"], "2026-12-06T16:15:40-06:00")
        self.assertEqual(self.store.list(folder="ideas")["total"], 1)
        self.assertEqual(self.store.list(until="2026-12-05")["total"], 2)

    def test_search_words_and_phrase(self):
        hit = self.store.search("roofer monday")["hits"][0]
        self.assertEqual((hit["title"], hit["at_s"]), ("Roof plan", 8))
        self.assertEqual(self.store.search('"roof leaks"')["memos_matched"], 1)
        self.assertEqual(self.store.search("roof tuesday")["memos_matched"], 0)

    def test_get_by_prefix_title_and_span(self):
        self.assertIn("[0:00] The roof leaks.", self.store.get("aaaaaaaa")["text"])
        self.assertEqual(self.store.get("roof plan", start_s=5)["text"], "[0:08] Call the roofer Monday.")
        self.assertIsNone(self.store.get("Tap")["text"])
        with self.assertRaises(MemoNotFound):
            self.store.get("nothing")

    def test_second_refresh_reads_nothing_new(self):
        self.store.refresh()
        self.assertEqual(self.store.refresh()["written"], 0)
        self.assertTrue((self.store.cache / ".skipped.json").exists())


if __name__ == "__main__":
    unittest.main()
