"""python3 -m unittest discover -s tests   (synthetic data only; no real recordings)"""
import json
import struct
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from apple_voice_memos import tsrp  # noqa: E402
from apple_voice_memos.library import utc_offset_minutes  # noqa: E402

PAYLOAD = {"attributedString": {"runs": ["Hello", 0, " there.", 1, "Later", 2],
                                "attributeTable": [{"timeRange": [0.0, 0.4]}, {"timeRange": [0.4, 0.9]},
                                                   {"timeRange": [5.0, 5.5]}]},
           "locale": {"identifier": "en_US"}}


def box(typ: bytes, body: bytes) -> bytes:
    return struct.pack(">I", 8 + len(body)) + typ + body


class Tsrp(unittest.TestCase):
    def test_m4a_box_walk(self):
        raw = json.dumps(PAYLOAD).encode()
        data = box(b"ftyp", b"M4A ") + box(b"moov", box(b"trak", box(b"udta", box(b"tsrp", raw))))
        parsed = tsrp.parse_payload(tsrp.find_payload(data))
        words, lang = tsrp.words_from_payload(parsed)
        self.assertEqual([w.text for w in words], ["Hello", "there.", "Later"])
        self.assertEqual(lang, "en-US")
        self.assertEqual(words[2].start_ms, 5000)

    def test_qta_sentinel_fallback(self):
        # .qta keeps the JSON in a QuickTime metadata item, not a tsrp box
        data = box(b"ftyp", b"qt  ") + b"\x00\x00\x00\x10junkjunk" + b"\x00\x01" + json.dumps(PAYLOAD).encode() + b"\x00tail"
        parsed = tsrp.parse_payload(tsrp.find_payload(data))
        self.assertEqual(len(tsrp.words_from_payload(parsed)[0]), 3)

    def test_no_transcript(self):
        self.assertIsNone(tsrp.find_payload(box(b"ftyp", b"M4A ") + box(b"mdat", b"\x00" * 64)))

    def test_flat_shape_splits_range_across_words(self):
        parsed = {"attributedString": ["two words", {"timeRange": [1.0, 2.0]}]}
        words, lang = tsrp.words_from_payload(parsed)
        self.assertEqual([w.text for w in words], ["two", "words"])
        self.assertEqual(words[0].start_ms, 1000)
        self.assertIsNone(lang)

    def test_paragraph_breaks_on_pause(self):
        words, _ = tsrp.words_from_payload(PAYLOAD)
        self.assertEqual(tsrp.paragraphs(words), [(0, "Hello there."), (5000, "Later")])

    def test_locale_first_key_order(self):
        raw = json.dumps({"locale": PAYLOAD["locale"], "attributedString": PAYLOAD["attributedString"]}).encode()
        for data in (box(b"moov", box(b"trak", box(b"udta", box(b"tsrp", raw)))), b"qt\x00\x01" + raw + b"\x00x"):
            parsed = tsrp.parse_payload(tsrp.find_payload(data))
            self.assertEqual(len(tsrp.words_from_payload(parsed)[0]), 3)

    def test_other_json_is_not_a_transcript(self):
        self.assertIsNone(tsrp.parse_payload(b'{"locale": {"identifier": "en_US"}}'))

    def test_braces_inside_strings(self):
        p = {"attributedString": {"runs": ["a } b {", 0], "attributeTable": [{"timeRange": [0, 1]}]}}
        self.assertEqual(tsrp.parse_payload(b"xx" + json.dumps(p).encode() + b"}}"), p)


class Offset(unittest.TestCase):
    def test_offset_from_filename(self):
        utc = datetime(2026, 12, 6, 22, 15, 40, tzinfo=timezone.utc)
        self.assertEqual(utc_offset_minutes(utc, "20261206 161540-67CEF09C.qta"), -360)
        self.assertIsNone(utc_offset_minutes(utc, "renamed.m4a"))


if __name__ == "__main__":
    unittest.main()
