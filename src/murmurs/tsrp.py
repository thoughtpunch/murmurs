"""Extract Apple's on-device transcript from a Voice Memos recording (.m4a or .qta).

Ported from Voice Vault. Apple stores the transcript as JSON in:
- a ``tsrp`` box (.m4a), or
- a QuickTime metadata item keyed ``com.apple.VoiceMemos.tsrp`` inside ``meta → keys + ilst → data`` (.qta)::

    {"attributedString": {"runs": [token, attrIndex, token, attrIndex, ...],
                          "attributeTable": [{"timeRange": [startSec, endSec]}, ...]},
     "locale": {"identifier": "en_US", ...}}

We walk ISO-BMFF and QuickTime boxes by seeking (without reading audio streams) and fall back
to scanning bounded metadata windows if no structured box matches. Standard library only.
"""
from __future__ import annotations

import json
import math
import struct
from pathlib import Path
from typing import Any, NamedTuple

SENTINELS = (b'{"attributedString":', b'{"locale":')
QTA_TSRP_KEY = b"com.apple.VoiceMemos.tsrp"
QTA_META_CHILDREN = {b"hdlr", b"keys", b"ilst", b"free", b"skip"}
CONTAINERS = {b"moov", b"udta", b"meta", b"trak", b"mdia", b"minf", b"stbl", b"ilst"}
MAX_FALLBACK_BYTES = 16 * 1024 * 1024          # Bound fallback reads to avoid loading huge audio payloads into RAM
MAX_JSON_BYTES = 4 * 1024 * 1024               # Bound fallback brace matching to prevent quadratic scans
MAX_STRUCTURED_JSON_BYTES = 32 * 1024 * 1024   # Structured tsrp/data boxes have explicit sizes (handles multi-hour memos)
SENTENCE_ENDINGS = ".!?\u3002\uff1f\uff01"


class Word(NamedTuple):
    text: str
    start_ms: int
    end_ms: int


class Cue(NamedTuple):
    start_ms: int
    end_ms: int
    text: str


def _is_quicktime_meta_header(head: bytes, available: int) -> bool:
    """True when the bytes at the start of a ``meta`` body look like a direct QuickTime child box."""
    if len(head) < 8:
        return False
    size = struct.unpack(">I", head[:4])[0]
    typ = head[4:8]
    return typ in QTA_META_CHILDREN and (size == 0 or size == 1 or (8 <= size <= available))


def _iter_boxes(data: bytes, start: int, end: int, depth: int = 0):
    off = start
    while off + 8 <= end:
        size = struct.unpack(">I", data[off:off + 4])[0]
        typ = data[off + 4:off + 8]
        header = 8
        if size == 1:
            if off + 16 > end:
                return
            size = struct.unpack(">Q", data[off + 8:off + 16])[0]
            header = 16
        elif size == 0:
            size = end - off
        if size < header or off + size > end:
            return
        yield typ, off + header, off + size
        if typ in CONTAINERS and depth < 8:
            inner = off + header
            if typ == b"meta" and not _is_quicktime_meta_header(data[inner:inner + 8], (off + size) - inner):
                inner += 4  # ISO full box: version + flags
            yield from _iter_boxes(data, inner, off + size, depth + 1)
        off += size


def _brace_match(data: bytes, i: int, max_bytes: int = MAX_JSON_BYTES) -> bytes | None:
    """The complete JSON object starting at data[i] (which must be '{'), or None."""
    if i < 0:
        return None
    limit = min(len(data), i + max_bytes)
    depth, in_str, esc = 0, False, False
    for k in range(i, limit):
        b = data[k]
        if in_str:
            if esc:
                esc = False
            elif b == 0x5C:
                esc = True
            elif b == 0x22:
                in_str = False
        elif b == 0x22:
            in_str = True
        elif b == 0x7B:
            depth += 1
        elif b == 0x7D:
            depth -= 1
            if depth == 0:
                return data[i:k + 1]
    return None


def _reject_constant(token: str) -> None:
    raise ValueError(f"Non-finite JSON constant: {token}")


def _json_with_transcript(chunk: bytes | None) -> dict[str, Any] | None:
    if not chunk:
        return None
    try:
        obj = json.loads(chunk.decode("utf-8").strip("\x00 \n"), parse_constant=_reject_constant)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError, RecursionError):
        return None
    return obj if isinstance(obj, dict) and "attributedString" in obj else None


def parse_payload(payload: bytes) -> dict[str, Any] | None:
    """The transcript JSON inside a payload. Apple writes the keys in either order
    ({"attributedString":..., "locale":...} or {"locale":..., "attributedString":...}), so try the
    whole payload first, then every place an object with one of those first keys could start."""
    whole = _json_with_transcript(payload)
    if whole is not None:
        return whole
    for sentinel in SENTINELS:
        i = payload.find(sentinel)
        while i >= 0:
            obj = _json_with_transcript(_brace_match(payload, i))
            if obj is not None:
                return obj
            i = payload.find(sentinel, i + 1)
    return None


def find_payload(data: bytes) -> bytes | None:
    """The bytes holding the transcript: the ``tsrp`` box if there is one (.m4a), else the whole
    file when it contains the JSON's opening bytes (.qta keeps it in a QuickTime metadata item)."""
    for typ, s, e in _iter_boxes(data, 0, len(data)):
        if typ == b"tsrp":
            return data[s:e]
    return data if any(x in data for x in SENTINELS) else None


def _walk_direct_children(f, start: int, end: int):
    """Yield direct child boxes (typ, body_start, body_end) without recursing."""
    off = start
    while off + 8 <= end:
        f.seek(off)
        head = f.read(16)
        if len(head) < 8:
            return
        size = struct.unpack(">I", head[:4])[0]
        typ = head[4:8]
        header = 8
        if size == 1:
            if len(head) < 16:
                return
            size = struct.unpack(">Q", head[8:16])[0]
            header = 16
        elif size == 0:
            size = end - off
        if size < header or off + size > end:
            return
        yield typ, off + header, off + size
        off += size


def _walk_file(f, start: int, end: int, depth: int = 0):
    """Box headers by seeking, never reading box bodies (ported from Voice Vault)."""
    for typ, body_start, body_end in _walk_direct_children(f, start, end):
        yield typ, body_start, body_end
        if typ in CONTAINERS and depth < 8:
            inner = body_start
            if typ == b"meta":
                f.seek(inner)
                if not _is_quicktime_meta_header(f.read(8), body_end - inner):
                    inner += 4  # ISO full box: version + flags
            yield from _walk_file(f, inner, body_end, depth + 1)


def _find_qta_tsrp_key_index(keys_body: bytes) -> int | None:
    """Return 1-based QuickTime ``mdta`` key index for ``com.apple.VoiceMemos.tsrp``, or None."""
    if len(keys_body) < 8:
        return None
    count = struct.unpack(">I", keys_body[4:8])[0]
    off = 8
    for idx in range(1, count + 1):
        if off + 8 > len(keys_body):
            return None
        key_size = struct.unpack(">I", keys_body[off:off + 4])[0]
        if key_size < 8 or off + key_size > len(keys_body):
            return None
        namespace = keys_body[off + 4:off + 8]
        key_name = keys_body[off + 8:off + key_size]
        if namespace == b"mdta" and key_name == QTA_TSRP_KEY:
            return idx
        off += key_size
    return None


def _extract_qta_meta(f, meta_start: int, meta_end: int) -> dict[str, Any] | None:
    """Extract ``com.apple.VoiceMemos.tsrp`` JSON from a QuickTime ``meta`` box via seeking."""
    inner = meta_start
    f.seek(inner)
    if not _is_quicktime_meta_header(f.read(8), meta_end - inner):
        inner += 4
    keys_span: tuple[int, int] | None = None
    ilst_span: tuple[int, int] | None = None
    for typ, s, e in _walk_direct_children(f, inner, meta_end):
        if typ == b"keys":
            keys_span = (s, e)
        elif typ == b"ilst":
            ilst_span = (s, e)
    if not keys_span or not ilst_span or keys_span[1] - keys_span[0] > MAX_STRUCTURED_JSON_BYTES:
        return None
    f.seek(keys_span[0])
    target_idx = _find_qta_tsrp_key_index(f.read(keys_span[1] - keys_span[0]))
    if target_idx is None:
        return None
    for item_typ, item_s, item_e in _walk_direct_children(f, ilst_span[0], ilst_span[1]):
        if struct.unpack(">I", item_typ)[0] != target_idx:
            continue
        for child_typ, data_s, data_e in _walk_direct_children(f, item_s, item_e):
            if child_typ == b"data" and data_e - data_s > 8 and (data_e - data_s - 8) <= MAX_STRUCTURED_JSON_BYTES:
                f.seek(data_s + 8)  # skip 4-byte type indicator + 4-byte locale indicator
                parsed = parse_payload(f.read(data_e - data_s - 8))
                if parsed is not None:
                    return parsed
    return None


def _read_bounded_windows(f, size: int, limit: int | None = None) -> list[bytes]:
    """Read whole file if <= limit, otherwise read leading and trailing metadata windows."""
    cap = MAX_FALLBACK_BYTES if limit is None else limit
    if size <= cap:
        f.seek(0)
        return [f.read(size)]
    half = cap // 2
    f.seek(0)
    head = f.read(half)
    f.seek(size - half)
    tail = f.read(half)
    return [head, tail]


def extract(path: Path) -> dict[str, Any] | None:
    """The parsed transcript JSON of a recording, or None if it has none. Seeks ``tsrp`` (.m4a)
    and QuickTime ``meta → keys/ilst/data`` (.qta) boxes without loading audio streams; falls
    back to scanning bounded metadata windows if needed."""
    path = Path(path)
    with open(path, "rb") as f:
        size = path.stat().st_size
        for typ, s, e in _walk_file(f, 0, size):
            if typ == b"tsrp" and e - s <= MAX_STRUCTURED_JSON_BYTES:
                f.seek(s)
                parsed = parse_payload(f.read(e - s))
                if parsed is not None:
                    return parsed
            elif typ == b"meta":
                parsed = _extract_qta_meta(f, s, e)
                if parsed is not None:
                    return parsed
        for chunk in _read_bounded_windows(f, size):
            if any(x in chunk for x in SENTINELS):
                parsed = parse_payload(chunk)
                if parsed is not None:
                    return parsed
    return None


def _ms(tr: Any, prev: int) -> tuple[int, int]:
    if isinstance(tr, list) and len(tr) == 2:
        try:
            a, b = float(tr[0]), float(tr[1])
            if not (math.isfinite(a) and math.isfinite(b)):
                return prev, prev
            s, e = round(a * 1000), round(b * 1000)
        except (TypeError, ValueError, OverflowError):
            return prev, prev
        return max(0, s), max(max(0, s), e)
    return prev, prev


def words_from_payload(parsed: dict[str, Any]) -> tuple[list[Word], str | None]:
    """(words with times, language tag such as "en-US" or None)."""
    attr = parsed.get("attributedString")
    locale_obj = parsed.get("locale")
    locale = locale_obj.get("identifier") if isinstance(locale_obj, dict) else None
    language = locale.replace("_", "-") if isinstance(locale, str) else None
    words: list[Word] = []
    if isinstance(attr, list):
        # Older shape: ["some text", {"timeRange": [s, e]}, "more", {...}]. A text item may hold
        # several words; its range is split across them in proportion to their length.
        i = 0
        while i < len(attr):
            text = attr[i]
            attrs = attr[i + 1] if i + 1 < len(attr) and isinstance(attr[i + 1], dict) else None
            i += 2 if attrs is not None else 1
            if not isinstance(text, str) or not text.strip():
                continue
            start, end = _ms((attrs or {}).get("timeRange"), words[-1].end_ms if words else 0)
            parts = text.split()
            total = sum(len(p) for p in parts) or 1
            t = start
            for p in parts:
                dur = round((end - start) * len(p) / total)
                words.append(Word(p, t, t + dur))
                t += dur
        return words, language
    if not isinstance(attr, dict):
        return words, language
    runs = attr.get("runs")
    table = attr.get("attributeTable")
    if not isinstance(runs, list):
        return words, language
    if not isinstance(table, list):
        table = []
    for i in range(0, len(runs) - 1, 2):
        tok, idx = runs[i], runs[i + 1]
        if not isinstance(tok, str) or not tok.strip():
            continue
        clean = " ".join(tok.split())
        entry = table[idx] if isinstance(idx, int) and 0 <= idx < len(table) else None
        tr = entry.get("timeRange") if isinstance(entry, dict) else None
        start, end = _ms(tr, words[-1].end_ms if words else 0)
        words.append(Word(clean, start, end))
    return words, language


def _ends_sentence(token: str) -> bool:
    stripped = token.rstrip("\"\'\u201d\u2019)]}")
    return bool(stripped) and stripped[-1] in SENTENCE_ENDINGS


def cues(
    words: list[Word],
    gap_ms: int = 1500,
    max_words: int = 120,
    hard_max_words: int | None = None,
    max_duration_ms: int | None = None,
) -> list[Cue]:
    """Group words into timed ``Cue(start_ms, end_ms, text)`` segments.

    Starts a new cue after a pause of ``gap_ms``, at a sentence end once ``max_words`` is
    reached, or unconditionally when ``hard_max_words`` or ``max_duration_ms`` is exceeded
    (ensuring unpunctuated monologues still produce readable subtitles).
    """
    out: list[Cue] = []
    cur: list[str] = []
    start = 0
    prev_end: int | None = None
    for w in words:
        pause = prev_end is not None and w.start_ms - prev_end >= gap_ms
        sentence_break = len(cur) >= max_words and _ends_sentence(cur[-1])
        hard_word_break = hard_max_words is not None and len(cur) >= hard_max_words
        duration_break = max_duration_ms is not None and prev_end is not None and (w.end_ms - start) > max_duration_ms
        if cur and (pause or sentence_break or hard_word_break or duration_break):
            end = max(start, prev_end if prev_end is not None else start)
            out.append(Cue(start, end, " ".join(cur)))
            cur = []
        if not cur:
            start = max(w.start_ms, out[-1].end_ms) if out else w.start_ms
        cur.append(w.text)
        prev_end = max(w.end_ms, start)
    if cur:
        end = max(start, prev_end if prev_end is not None else start)
        out.append(Cue(start, end, " ".join(cur)))
    return out


def paragraphs(words: list[Word], gap_ms: int = 1500, max_words: int = 120) -> list[tuple[int, str]]:
    """Group words into (start_ms, text) paragraphs: a new one after a pause of gap_ms, or at a
    sentence end once max_words is passed. Apple gives no speaker labels, so none are invented."""
    return [(c.start_ms, c.text) for c in cues(words, gap_ms=gap_ms, max_words=max_words)]
