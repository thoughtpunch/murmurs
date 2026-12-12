# Proposal: `exported-tsrp-writer` — Pure-Stdlib `tsrp` Embedding Strictly on Exported `.m4a` Copies

> **Change type:** Feature RFC specification (Exported-copy `tsrp` utility from `research-write-voicememos`, using the `spec-driven` OpenSpec schema)
> **Status:** Request for Comments (Draft RFC — zero production code changed yet)
> **Owner:** `thoughtpunch/murmurs`

## Why

Some Voice Memos have `has_transcript: false` (older recordings, unsupported languages, or noisy audio), and users often run local external ASR (`whisper.cpp`, `whisper-mcp`, Parakeet) or manually edit a transcript. Today `murmurs` reads Apple's `tsrp` atom in `.m4a` files (`src/murmurs/tsrp.py`) and exports `.md`/`.srt`/`.vtt`/`.json`, but has no zero-dependency way to package a word-timed transcript into an **exported `.m4a` copy** for self-contained archival portability.

Mutating `.m4a` files **in place** inside `~/Library/Group Containers/group.com.apple.VoiceMemos.shared/` (or any active read-only `--library` directory) is unsafe and permanently forbidden. Writing a valid `moov/trak/udta/tsrp` atom into an **explicit exported `.m4a` copy** strictly outside protected library roots is safe, deterministic, and pure stdlib.

## Prior Art & Reuse Evaluation

- **Existing `murmurs` modules (`src/murmurs/tsrp.py`, `src/murmurs/export.py`, `tests/helpers.py`, `docs/architecture.md`):** Reuse `murmurs.tsrp.extract()`, `murmurs.tsrp.words_from_payload()`, and `export._check_non_overlapping()` (extended to guard the entire `group.com.apple.VoiceMemos.shared` container root plus the active `--library` root), and match the modern Apple `runs`/`attributeTable` `[start_s, end_s]` format already verified in `tests/helpers.py:22-37`.
- **External prior art (`mattt/TSRP`, `ffmpeg`/MP4Box):** Avoid requiring external binary muxers (`ffmpeg`) by scoping v1 cleanly to single-track unfragmented self-contained `.m4a` files in pure Python stdlib.

## What Changes

Specify a pure-stdlib ISO-BMFF box-aware `tsrp` writer (`src/murmurs/tsrp_write.py` + `murmurs embed-tsrp` CLI subcommand):

1. **Strict Protected-Root Containment Firewall (Copy-Only, No `--in-place`):** Refuses any output path, temp file, or symlink target inside either `~/Library/Group Containers/group.com.apple.VoiceMemos.shared` OR the active `--library` root, refuses same-file writes (`src == dst`), refuses existing symlinks, and requires explicit `--overwrite` when an ordinary destination already exists.
2. **Exact Modern Apple `tsrp` Format (`[start_s, end_s]`):** Accepts normalized word-timed JSON, `.srt`, or `.vtt`, and serializes the modern `attributedString: {"runs": [...], "attributeTable": [{"timeRange": [start_s, end_s]}, ...]}` + `locale` layout (where `timeRange` is **absolute start seconds and absolute end seconds**, matching `src/murmurs/tsrp.py:_ms`).
3. **Scoped, Proven-Correct v1 ISO-BMFF Box Surgery:**
   - Supports single unfragmented self-contained audio track + single `mdat` `.m4a` files, placing/replacing `tsrp` at **`moov/trak/udta/tsrp`** (replacing an existing `tsrp` in its original track; refusing fragmented `moof`/`mvex`/`sidx`, `iloc`/`saio`, external `dref`, ambiguous multi-track audio, malformed table lengths, or 32-bit `stco` overflow cleanly rather than writing corrupt media).
   - Adjusts every `stco`/`co64` chunk offset `>= old_end_of_edited_box` by exact byte delta, updates every ancestor box length cleanly, and handles `size == 0` EOF boxes, 64-bit `largesize`, and `uuid` boxes.
4. **Atomic Publish + Strict Structural & Timing Round-Trip Verification:** Writes to a `0600` temp file in the verified destination directory, independently verifies strict MP4 parent bounds to EOF, **exactly one structured `tsrp` box** (not a fallback-scan hit), chunk-offset mapping into preserved `mdat`, and exact `words_from_payload(extract(tmp))` match on every `(text, start_ms, end_ms)` within `±1 ms` plus normalized language before `os.replace()`.

## Capabilities

### New Capabilities

- `exported-tsrp-writer`: Zero-dependency ISO-BMFF `moov/trak/udta/tsrp` writer strictly constrained to exported `.m4a` copies outside protected roots, with exact `[start_s, end_s]` serialization, `stco`/`co64` offset adjustment, and structural + timing verification.

### Modified Capabilities

- None to Apple's library or existing read-only `murmurs.tsrp` extraction behavior.

## Impact

- **Apple container writes:** Permanently prohibited and enforced at runtime.
- **Core dependencies:** Zero (Python 3.10+ stdlib only).
- **Audio integrity:** `mdat` bitstream streamed verbatim; verified against playable audio decode smoke test on macOS before claiming QuickTime/AVFoundation compatibility.

## Out of Scope

- In-place editing (`--in-place`) or writing anywhere inside `~/Library/Group Containers/group.com.apple.VoiceMemos.shared/` or `--library`.
- Writing QuickTime `.qta` (`meta → keys + ilst → data`, 1-based key index + 8 indicator bytes) in v1.
- Fragmented MP4 (`moof`/`mvex`/`sidx`), multi-`mdat`, `iloc`/`saio`, external `dref`, or `stco → co64` promotion in v1 (cleanly rejected with explicit diagnostic errors).
- Audio re-encoding or invoking `ffmpeg`.
