"""Unit tests for murmurs.tsrp (100% synthetic data)."""
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from helpers import box, box64, box_eof, qta, qta_structured

from murmurs import tsrp

PAYLOAD = {
    "attributedString": {
        "runs": ["Hello", 0, " there.", 1, "Later", 2],
        "attributeTable": [
            {"timeRange": [0.0, 0.4]},
            {"timeRange": [0.4, 0.9]},
            {"timeRange": [5.0, 5.5]},
        ],
    },
    "locale": {"identifier": "en_US"},
}


class TsrpTest(unittest.TestCase):
    def test_m4a_box_walk(self):
        raw = json.dumps(PAYLOAD).encode()
        data = box(b"ftyp", b"M4A ") + box(b"moov", box(b"trak", box(b"udta", box(b"tsrp", raw))))
        parsed = tsrp.parse_payload(tsrp.find_payload(data))
        words, lang = tsrp.words_from_payload(parsed)
        self.assertEqual([w.text for w in words], ["Hello", "there.", "Later"])
        self.assertEqual(lang, "en-US")
        self.assertEqual(words[2].start_ms, 5000)

    def test_iter_boxes_edge_cases(self):
        raw = json.dumps(PAYLOAD).encode()
        iso_meta = box(b"meta", b"\x00\x00\x00\x00" + box_eof(b"tsrp", raw))
        data = box64(b"moov", iso_meta)
        self.assertEqual(tsrp.parse_payload(tsrp.find_payload(data)), PAYLOAD)

        self.assertEqual(list(tsrp._iter_boxes(struct.pack(">I", 1) + b"moov", 0, 8)), [])
        self.assertEqual(list(tsrp._iter_boxes(struct.pack(">I", 4) + b"moov", 0, 8)), [])
        self.assertEqual(list(tsrp._iter_boxes(struct.pack(">I", 99) + b"moov", 0, 8)), [])
        nested = box(b"tsrp", raw)
        for _ in range(10):
            nested = box(b"moov", nested)
        types = [t for t, _, _ in tsrp._iter_boxes(nested, 0, len(nested))]
        self.assertNotIn(b"tsrp", types)

    def test_walk_file_and_bounded_fallback_edge_cases(self):
        raw = json.dumps(PAYLOAD).encode()
        with tempfile.TemporaryDirectory() as tmp:
            p1 = Path(tmp) / "iso_meta.m4a"
            p1.write_bytes(box64(b"moov", box(b"meta", b"\x00\x00\x00\x00" + box_eof(b"tsrp", raw))))
            self.assertEqual(tsrp.extract(p1), PAYLOAD)

            p2 = Path(tmp) / "qt_meta.m4a"
            p2.write_bytes(box(b"moov", box(b"meta", box(b"hdlr", b"mdta") + box(b"tsrp", raw))))
            self.assertEqual(tsrp.extract(p2), PAYLOAD)

            for idx, content in enumerate(
                [
                    struct.pack(">I", 1) + b"moov",
                    struct.pack(">I", 4) + b"moov",
                    struct.pack(">I", 99) + b"moov",
                ]
            ):
                pf = Path(tmp) / f"bad_{idx}.m4a"
                pf.write_bytes(content)
                with open(pf, "rb") as f:
                    self.assertEqual(list(tsrp._walk_file(f, 0, len(content))), [])

            p_short = Path(tmp) / "short.m4a"
            p_short.write_bytes(b"1234")
            with open(p_short, "rb") as f:
                self.assertEqual(list(tsrp._walk_file(f, 0, 20)), [])

            nested = box(b"tsrp", raw)
            for _ in range(10):
                nested = box(b"moov", nested)
            p_deep = Path(tmp) / "deep.m4a"
            p_deep.write_bytes(nested)
            with open(p_deep, "rb") as f:
                types = [t for t, _, _ in tsrp._walk_file(f, 0, len(nested))]
            self.assertNotIn(b"tsrp", types)

            # Invalid tsrp box followed by valid sentinel falls back cleanly
            p_fallback = Path(tmp) / "fallback.m4a"
            p_fallback.write_bytes(box(b"tsrp", b"not-json") + b"\x00" + raw)
            self.assertEqual(tsrp.extract(p_fallback), PAYLOAD)

            # Oversized tsrp box skipped by size cap, no sentinel -> None
            p_big_tsrp = Path(tmp) / "big_tsrp.m4a"
            p_big_tsrp.write_bytes(box(b"tsrp", b"x" * 64))
            with patch.object(tsrp, "MAX_STRUCTURED_JSON_BYTES", 16):
                self.assertIsNone(tsrp.extract(p_big_tsrp))

            # Bounded window scan reads head + tail for files exceeding MAX_FALLBACK_BYTES
            p_tail = Path(tmp) / "tail.qta"
            p_tail.write_bytes(b"\x00" * 512 + raw)
            with patch.object(tsrp, "MAX_FALLBACK_BYTES", 600):
                self.assertEqual(tsrp.extract(p_tail), PAYLOAD)

            # Valid .qta file extracted via sentinel fallback
            p_qta = Path(tmp) / "voice.qta"
            p_qta.write_bytes(qta([("Alpha", 0.0), ("Beta", 0.5)]))
            parsed_qta = tsrp.extract(p_qta)
            self.assertIsNotNone(parsed_qta)
            self.assertEqual([w.text for w in tsrp.words_from_payload(parsed_qta)[0]], ["Alpha", "Beta"])

            # Sentinel present but invalid JSON returns None
            p_bad_sent = Path(tmp) / "bad_sent.qta"
            p_bad_sent.write_bytes(b'{"locale":{"identifier":"en_US"}}')
            self.assertIsNone(tsrp.extract(p_bad_sent))

            # Spec-accurate QuickTime .qta extracted via meta -> keys + ilst -> data seeking
            p_qta_meta = Path(tmp) / "structured.qta"
            p_qta_meta.write_bytes(qta_structured([("QuickTime", 0.0), ("seeking.", 0.4)]))
            with patch.object(tsrp, "_read_bounded_windows", side_effect=AssertionError("should not fall back")):
                parsed_struct = tsrp.extract(p_qta_meta)
            self.assertIsNotNone(parsed_struct)
            self.assertEqual([w.text for w in tsrp.words_from_payload(parsed_struct)[0]], ["QuickTime", "seeking."])

            # QuickTime meta with leading free box still recognized by both _iter_boxes and _extract_qta_meta
            k = tsrp.QTA_TSRP_KEY
            p_lead_free = Path(tmp) / "leading_free.qta"
            qt_free_bytes = box(
                b"moov",
                box(
                    b"meta",
                    box(b"free", b"")
                    + box(b"hdlr", b"\x00" * 4 + b"mdta")
                    + box(b"keys", struct.pack(">II", 0, 1) + struct.pack(">I", 8 + len(k)) + b"mdta" + k)
                    + box(b"ilst", box(struct.pack(">I", 1), box(b"data", struct.pack(">II", 1, 0) + raw))),
                ),
            )
            p_lead_free.write_bytes(qt_free_bytes)
            with patch.object(tsrp, "_read_bounded_windows", side_effect=AssertionError("should not fall back")):
                self.assertEqual(tsrp.extract(p_lead_free), PAYLOAD)
            self.assertIn(b"keys", [t for t, _, _ in tsrp._iter_boxes(qt_free_bytes, 0, len(qt_free_bytes))])
            self.assertFalse(tsrp._is_quicktime_meta_header(b"short", 5))

            # Non-mdta namespace is ignored in _find_qta_tsrp_key_index
            self.assertIsNone(
                tsrp._find_qta_tsrp_key_index(
                    struct.pack(">II", 0, 1) + struct.pack(">I", 8 + len(k)) + b"udta" + k
                )
            )

            # _find_qta_tsrp_key_index edge cases (short, truncated entry, invalid key size, missing key)
            self.assertIsNone(tsrp._find_qta_tsrp_key_index(b"\x00\x00"))
            self.assertIsNone(tsrp._find_qta_tsrp_key_index(struct.pack(">II", 0, 1) + b"\x00\x00"))
            self.assertIsNone(tsrp._find_qta_tsrp_key_index(struct.pack(">II", 0, 1) + struct.pack(">I", 4) + b"mdta"))
            other_key = b"com.apple.other"
            self.assertIsNone(
                tsrp._find_qta_tsrp_key_index(
                    struct.pack(">II", 0, 1) + struct.pack(">I", 8 + len(other_key)) + b"mdta" + other_key
                )
            )

            # _extract_qta_meta edge cases: missing keys/ilst, missing key, non-data child, invalid JSON in data
            p_meta_empty = Path(tmp) / "meta_empty.qta"
            p_meta_empty.write_bytes(box(b"moov", box(b"meta", b"\x00\x00\x00\x00" + box(b"keys", struct.pack(">II", 0, 0)))))
            self.assertIsNone(tsrp.extract(p_meta_empty))

            p_meta_nokey = Path(tmp) / "meta_nokey.qta"
            p_meta_nokey.write_bytes(
                box(
                    b"moov",
                    box(
                        b"meta",
                        box(b"hdlr", b"\x00" * 4 + b"mdta")
                        + box(b"keys", struct.pack(">II", 0, 1) + struct.pack(">I", 8 + len(other_key)) + b"mdta" + other_key)
                        + box(b"ilst", box(struct.pack(">I", 1), box(b"data", struct.pack(">II", 1, 0) + b"x"))),
                    ),
                )
            )
            self.assertIsNone(tsrp.extract(p_meta_nokey))

            p_meta_bad_data = Path(tmp) / "meta_bad_data.qta"
            k = tsrp.QTA_TSRP_KEY
            p_meta_bad_data.write_bytes(
                box(
                    b"moov",
                    box(
                        b"meta",
                        box(b"hdlr", b"\x00" * 4 + b"mdta")
                        + box(b"keys", struct.pack(">II", 0, 1) + struct.pack(">I", 8 + len(k)) + b"mdta" + k)
                        + box(
                            b"ilst",
                            box(
                                struct.pack(">I", 1),
                                box(b"free", b"skip") + box(b"data", struct.pack(">II", 1, 0) + b"not-json"),
                            ),
                        ),
                    ),
                )
            )
            self.assertIsNone(tsrp.extract(p_meta_bad_data))

            # Audio file with no transcript at all
            p_none = Path(tmp) / "empty.m4a"
            p_none.write_bytes(box(b"ftyp", b"M4A ") + box(b"mdat", b"\x00" * 32))
            self.assertIsNone(tsrp.extract(p_none))

    def test_brace_match_and_parse_payload_edge_cases(self):
        self.assertIsNone(tsrp._brace_match(b"{}", -1))
        self.assertIsNone(tsrp._brace_match(b'{"unclosed": 1', 0))
        self.assertIsNone(tsrp._brace_match(b'{"a": "long_value"}', 0, max_bytes=5))
        self.assertEqual(tsrp._brace_match(b'{"s": "a \\" } b"}rest', 0), b'{"s": "a \\" } b"}')

        self.assertIsNone(tsrp._json_with_transcript(None))
        self.assertIsNone(tsrp._json_with_transcript(b""))
        self.assertIsNone(tsrp._json_with_transcript(b"\xff\xfe"))
        self.assertIsNone(tsrp._json_with_transcript(b"[1, 2, 3]"))
        self.assertIsNone(tsrp._json_with_transcript(b'{"attributedString": Infinity}'))
        self.assertEqual(tsrp._ms([float("inf"), 1.0], 500), (500, 500))
        self.assertEqual(tsrp._ms([1e308, 1e308], 500), (500, 500))

        raw = json.dumps(PAYLOAD).encode()
        noisy = b'junk{"locale":{"id":"x"}}{"attributedString": broken}pad' + raw + b"tail"
        self.assertEqual(tsrp.parse_payload(noisy), PAYLOAD)

        self.assertIsNone(tsrp.parse_payload(b'{"locale": {"identifier": "en_US"}}'))
        self.assertIsNone(tsrp.parse_payload(b'{"attributedString": bad'))

    def test_qta_sentinel_fallback(self):
        data = box(b"ftyp", b"qt  ") + b"\x00\x00\x00\x10junkjunk" + b"\x00\x01" + json.dumps(PAYLOAD).encode() + b"\x00tail"
        parsed = tsrp.parse_payload(tsrp.find_payload(data))
        self.assertEqual(len(tsrp.words_from_payload(parsed)[0]), 3)

    def test_no_transcript(self):
        self.assertIsNone(tsrp.find_payload(box(b"ftyp", b"M4A ") + box(b"mdat", b"\x00" * 64)))

    def test_flat_shape_splits_range_across_words_and_skips_blanks(self):
        parsed = {
            "attributedString": [
                "   ",
                {"timeRange": [0.0, 0.5]},
                "two words",
                {"timeRange": [1.0, 2.0]},
                "bare",
                123,
            ]
        }
        words, lang = tsrp.words_from_payload(parsed)
        self.assertEqual([w.text for w in words], ["two", "words", "bare"])
        self.assertEqual(words[0].start_ms, 1000)
        self.assertEqual(words[2].start_ms, words[1].end_ms)
        self.assertIsNone(lang)

    def test_malformed_shapes_never_crash(self):
        # String locale, string attributedString
        self.assertEqual(tsrp.words_from_payload({"locale": "en_US", "attributedString": "raw"}), ([], None))
        # Non-list runs
        self.assertEqual(tsrp.words_from_payload({"attributedString": {"runs": "bad"}}), ([], None))
        # Non-list attributeTable, non-dict table entry, non-numeric timeRange
        words, lang = tsrp.words_from_payload(
            {
                "locale": {"identifier": "en_GB"},
                "attributedString": {"runs": ["Hi", 0], "attributeTable": "bad"},
            }
        )
        self.assertEqual((len(words), lang), (1, "en-GB"))
        words2, _ = tsrp.words_from_payload(
            {
                "attributedString": {
                    "runs": ["A", 0, "B", 1],
                    "attributeTable": [["not-a-dict"], {"timeRange": ["bad", "vals"]}],
                }
            }
        )
        self.assertEqual([(w.text, w.start_ms, w.end_ms) for w in words2], [("A", 0, 0), ("B", 0, 0)])

    def test_runs_shape_edge_cases(self):
        parsed = {
            "attributedString": {
                "runs": ["  ", 0, 123, 0, "ok", 99, "clamped", 0, "bad_idx", "nope"],
                "attributeTable": [{"timeRange": [2.0, 1.0]}],
            },
            "locale": {"identifier": 42},
        }
        words, lang = tsrp.words_from_payload(parsed)
        self.assertIsNone(lang)
        self.assertEqual([w.text for w in words], ["ok", "clamped", "bad_idx"])
        self.assertEqual((words[0].start_ms, words[0].end_ms), (0, 0))
        self.assertEqual((words[1].start_ms, words[1].end_ms), (2000, 2000))
        self.assertEqual((words[2].start_ms, words[2].end_ms), (2000, 2000))

    def test_paragraph_breaks_on_pause_max_words_and_empty(self):
        words, _ = tsrp.words_from_payload(PAYLOAD)
        self.assertEqual(tsrp.paragraphs(words), [(0, "Hello there."), (5000, "Later")])
        self.assertEqual(tsrp.paragraphs([]), [])
        seq = [
            tsrp.Word("One", 0, 100),
            tsrp.Word('two."', 100, 200),
            tsrp.Word("Three", 200, 300),
        ]
        self.assertEqual(tsrp.paragraphs(seq, gap_ms=5000, max_words=2), [(0, 'One two."'), (200, "Three")])
        # Unpunctuated monologue splits cleanly on hard_max_words and max_duration_ms
        runon = [tsrp.Word(f"w{i}", i * 200, (i + 1) * 200) for i in range(6)]
        split_hard = tsrp.cues(runon, gap_ms=9000, max_words=10, hard_max_words=3)
        self.assertEqual(len(split_hard), 2)
        split_dur = tsrp.cues(runon, gap_ms=9000, max_words=10, max_duration_ms=500)
        self.assertGreaterEqual(len(split_dur), 3)

    def test_locale_first_key_order(self):
        raw = json.dumps({"locale": PAYLOAD["locale"], "attributedString": PAYLOAD["attributedString"]}).encode()
        for data in (box(b"moov", box(b"trak", box(b"udta", box(b"tsrp", raw)))), b"qt\x00\x01" + raw + b"\x00x"):
            parsed = tsrp.parse_payload(tsrp.find_payload(data))
            self.assertEqual(len(tsrp.words_from_payload(parsed)[0]), 3)

    def test_braces_inside_strings(self):
        p = {"attributedString": {"runs": ["a } b {", 0], "attributeTable": [{"timeRange": [0, 1]}]}}
        self.assertEqual(tsrp.parse_payload(b"xx" + json.dumps(p).encode() + b"}}"), p)


if __name__ == "__main__":
    unittest.main()
