# Design: `exported-tsrp-writer`

## Context

In `murmurs` (`docs/architecture.md:41`, `src/murmurs/tsrp.py`, `tests/helpers.py:22-37`), Apple Voice Memos `.m4a` transcripts live in an ISO-BMFF `tsrp` box at **`moov → trak → udta → tsrp`** containing UTF-8 JSON in the modern `runs` / `attributeTable` layout:

```json
{
  "locale": {"current": 0, "identifier": "en_US"},
  "attributedString": {
    "runs": ["Hello ", 0, "world.", 1],
    "attributeTable": [
      {"timeRange": [0.0, 0.42]},
      {"timeRange": [0.42, 0.97]}
    ]
  }
}
```

**Critical timing contract (`src/murmurs/tsrp.py:270-280`):** Both `runs`/`attributeTable` and the legacy flat-list shape store **`timeRange` as `[start_seconds, end_seconds]`** (absolute start and absolute end, NOT `[start, duration]`). Writing duration as the second element silently corrupts every word that starts after `0.0s` because `_ms()` clamps `max(s, e)`.

## Goals / Non-Goals

### Goals
- Embed or replace a `moov/trak/udta/tsrp` box on an **exported `.m4a` copy** using 100% Python stdlib without touching or re-encoding `mdat`.
- Enforce a hard containment firewall protecting BOTH the entire `~/Library/Group Containers/group.com.apple.VoiceMemos.shared` root AND the active `--library` root (and refusing same-file writes and symlinks).
- Define an unambiguous, mathematically verifiable v1 MP4 profile and reject unsupported container layouts cleanly before writing output.
- Verify structural integrity, exact single structured `tsrp` presence, chunk-offset mapping, and exact `(text, start_ms, end_ms)` round-trip via `murmurs.tsrp.extract()` + `murmurs.tsrp.words_from_payload()` before atomic `os.replace()`.

### Non-Goals
- Mutating Apple's container or supporting `--in-place`.
- Writing `.qta` (`meta → keys + ilst → data`) in v1.
- Supporting fragmented MP4 (`moof`/`mvex`/`sidx`), multi-`mdat`, `iloc`/`saio`, external `dref`, or `stco → co64` widening in v1.

## Decisions

### Decision 1: Copy-Only Containment Firewall (No `--in-place`)
Every call receives `src_path`, `dst_path`, and the active `library_root` (from CLI `--library` or `DEFAULT_LIBRARY`; note there is no `MURMURS_LIBRARY_DIR` env var in `murmurs`).
1. Reject if `dst_path` is an existing symlink (`lstat`) or if any parent component redirects into a protected root.
2. Reuse `export._check_non_overlapping` against `library_root` AND explicitly check containment against the full `~/Library/Group Containers/group.com.apple.VoiceMemos.shared` root (not merely its `Recordings/` subdirectory).
3. Reject if `src_path.resolve() == dst_path.resolve()` (strictly copy-only; no `--in-place`).
4. If `dst_path` already exists (and is a regular non-protected file), require explicit `--overwrite` (fail cleanly by default so users don't clobber exports accidentally).
5. Open/verify the destination parent directory once and bind both temporary file creation and `os.replace()` to that same verified directory.

### Decision 2: Scoped v1 ISO-BMFF Profile & Exact Offset Rule
- **Supported v1 input profile:**
  - Single top-level `moov` and single top-level `mdat` (no `moof`, `mvex`, `sidx`, `iloc`, `saio`, or non-self-contained `dref`).
  - Exactly one audio `trak` (or an existing single `tsrp` box inside a `trak/udta` to replace in place inside its original track). Ambiguous multi-audio-track files without an existing `tsrp` are rejected cleanly in v1.
- **Exact placement:** Insert or replace `tsrp` strictly at **`moov → trak → udta → tsrp`** (creating `udta` inside the audio `trak` if absent; never creating duplicate `tsrp` atoms or top-level `tsrp` atoms).
- **General chunk-offset adjustment rule:**
  - Let `edit_end` be the original byte offset immediately following the replaced/inserted region (`udta` end inside `moov`), and `delta = new_moov_size - old_moov_size`.
  - If `delta != 0`: inspect every `stco` (32-bit big-endian) and `co64` (64-bit big-endian) box inside `moov`, validate exact entry counts against box lengths, and adjust **every chunk offset `>= edit_end`** by `+delta`.
  - If any `stco` entry would become `< 0` or `> 0xFFFFFFFF`, reject cleanly with `UnsupportedContainerError` in v1 (never silently truncate a 32-bit offset!).
  - If `moov` sits after `mdat` (`edit_end > mdat_end`), zero chunk offsets are `>= edit_end`, so `stco`/`co64` naturally stay invariant.
  - Handle `size == 0` EOF boxes (rewriting explicit byte length if a following box changes), 64-bit `largesize` boxes (`size == 1`), and `uuid` extended-type boxes accurately.
- **Writer payload size policy:** Enforce a **16 MiB writer policy ceiling** (`MAX_WRITER_TSRP_BYTES = 16 * 1024 * 1024`, safely under `tsrp.py`'s `MAX_STRUCTURED_JSON_BYTES = 32 MiB`, while matching `MAX_FALLBACK_BYTES = 16 MiB`; note `tsrp.py` also defines `MAX_JSON_BYTES = 4 MiB` for fallback brace-matching).

### Decision 3: Modern `tsrp` Payload Serialization (`[start_s, end_s]`)
- **Accepted inputs:**
  1. Normalized JSON: `{"locale": "en_US", "words": [{"text": "...", "start_ms": 0, "end_ms": 420}, ...]}`
  2. `.srt` / `.vtt`: validates monotonic non-negative cue ranges `0 <= start_ms <= end_ms`, splits cue words, and distributes `[start_ms, end_ms]` proportionally across words.
- **Output JSON (default modern shape matching `tests/helpers.py:22-37`):**
  - `locale`: `{"current": 0, "identifier": locale_id}` (validated BCP-47/Apple locale identifier).
  - `attributedString`: `{"runs": [tok_0, 0, tok_1, 1, ...], "attributeTable": [{"timeRange": [start_0_s, end_0_s]}, ...]}` where `start_s = start_ms / 1000.0` and `end_s = end_ms / 1000.0` (**absolute start and absolute end**).
  - UTF-8 encoded (`ensure_ascii=False`, compact separators).

### Decision 4: Atomic Publish + Structural, Timing & Playability Verification
1. Stream-copy `mdat` in 1 MiB chunks to a `0600` temp file in the verified destination parent directory (keeping memory bounded for large recordings).
2. Close/flush temp file and run **four mandatory verification checks** before `os.replace()`:
   - **Strict MP4 box walk to exact EOF:** verify every top-level and ancestor container (`moov`, `trak`, `udta`, `mdia`, `minf`, `stbl`) has exact non-overlapping bounds reaching `offset == file_size`.
   - **Single structured `tsrp` proof:** verify `moov/trak/udta/tsrp` is the **sole** `tsrp` box in the container (proving extraction does not rely on `tsrp.py`'s bounded fallback scan!).
   - **Exact timing & language round-trip:** call `parsed = murmurs.tsrp.extract(tmp_path)` and `words, lang = murmurs.tsrp.words_from_payload(parsed)`; assert exact word count, exact text, `abs(got.start_ms - want.start_ms) <= 1`, `abs(got.end_ms - want.end_ms) <= 1` for every word (explicitly tested with late-starting words!), and normalized language match.
   - **Chunk offset preservation:** verify every `stco`/`co64` chunk offset points inside the preserved `mdat` byte range at the exact expected sample byte.
3. Only after all checks pass, atomically `os.replace(tmp_path, dst_path)`. Always unlink `tmp_path` in `finally` on error.
4. **Playability gate:** CI tests on macOS include a generated playable AAC `.m4a` fixture verified with macOS `afinfo` / `AVFoundation` (before claiming QuickTime/AVFoundation compatibility).
