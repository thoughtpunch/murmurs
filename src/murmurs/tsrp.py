"""Extract Apple's on-device transcript from a Voice Memos recording (.m4a or .qta).

Ported from Voice Vault. Apple stores the transcript as JSON in a
``tsrp`` box (.m4a) or a QuickTime metadata item keyed ``com.apple.VoiceMemos.tsrp`` (.qta)::

    {"attributedString": {"runs": [token, attrIndex, token, attrIndex, ...],
                          "attributeTable": [{"timeRange": [startSec, endSec]}, ...]},
     "locale": {"identifier": "en_US", ...}}

We walk ISO-BMFF boxes to find ``tsrp`` and fall back to scanning bounded metadata windows for
the JSON's opening bytes, which is what finds it in .qta files. Standard library only.
"""
from __future__ import annotations

import json
import struct
from pathlib import Path
from typing import Any, NamedTuple

SENTINELS = (b'{"attributedString":', b'{"locale":')
CONTAINERS = {b"moov", b"udta", b"meta", b"trak", b"mdia", b"minf", b"stbl", b"ilst"}
MAX_FALLBACK_BYTES = 16 * 1024 * 1024  # Bound fallback reads to avoid loading huge audio payloads into RAM
MAX_JSON_BYTES = 4 * 1024 * 1024       # Bound brace matching to prevent quadratic scans on malformed files


class Word(NamedTuple):
    text: str
    start_ms: int
    end_ms: int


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
            if typ == b"meta":
                inner += 4  # full box: version + flags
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


def _json_with_transcript(chunk: bytes | None) -> dict[str, Any] | None:
    if not chunk:
        return None
    try:
        obj = json.loads(chunk.decode("utf-8").strip("\x00 \n"))
    except (UnicodeDecodeError, json.JSONDecodeError):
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


def _walk_file(f, start: int, end: int, depth: int = 0):
    """Box headers by seeking, never reading box bodies (ported from Voice Vault)."""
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
        if typ in CONTAINERS and depth < 8:
            inner = off + header
            if typ == b"meta":
                f.seek(inner)
                if f.read(8)[4:8] != b"hdlr":  # ISO 'meta' is a full box; QuickTime's is not
                    inner += 4
            yield from _walk_file(f, inner, off + size, depth + 1)
        off += size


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
    """The parsed transcript JSON of a recording, or None if it has none. Reads only the
    ``tsrp`` box when the file has one; otherwise scans bounded metadata windows (needed for .qta)."""
    path = Path(path)
    with open(path, "rb") as f:
        size = path.stat().st_size
        for typ, s, e in _walk_file(f, 0, size):
            if typ == b"tsrp" and e - s <= MAX_JSON_BYTES:
                f.seek(s)
                parsed = parse_payload(f.read(e - s))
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
            s, e = round(float(tr[0]) * 1000), round(float(tr[1]) * 1000)
        except (TypeError, ValueError):
            return prev, prev
        return s, max(s, e)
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
        entry = table[idx] if isinstance(idx, int) and 0 <= idx < len(table) else None
        tr = entry.get("timeRange") if isinstance(entry, dict) else None
        start, end = _ms(tr, words[-1].end_ms if words else 0)
        words.append(Word(tok.strip(), start, end))
    return words, language


def paragraphs(words: list[Word], gap_ms: int = 1500, max_words: int = 120) -> list[tuple[int, str]]:
    """Group words into (start_ms, text) paragraphs: a new one after a pause of gap_ms, or at a
    sentence end once max_words is passed. Apple gives no speaker labels, so none are invented."""
    out: list[tuple[int, str]] = []
    cur: list[str] = []
    start = 0
    prev_end = None
    for w in words:
        pause = prev_end is not None and w.start_ms - prev_end >= gap_ms
        long_enough = len(cur) >= max_words and cur[-1][-1:] in ".!?"
        if cur and (pause or long_enough):
            out.append((start, " ".join(cur)))
            cur = []
        if not cur:
            start = w.start_ms
        cur.append(w.text)
        prev_end = w.end_ms
    if cur:
        out.append((start, " ".join(cur)))
    return out
