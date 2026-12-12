# Spec: Safe Exported-Copy `tsrp` Writer (`exported-tsrp-writer`)

## Purpose

Specify a pure-stdlib ISO-BMFF `moov/trak/udta/tsrp` writer strictly restricted to exported `.m4a` copies outside Apple's Voice Memos container and active `--library` root, encoding accurate `[start_s, end_s]` timings with verified chunk-offset and round-trip integrity.

## ADDED Requirements

### Requirement: Protected-Root Copy-Only Firewall
The `tsrp` writer SHALL strictly refuse writes, temp files, or overwrites inside Apple's Voice Memos container (`group.com.apple.VoiceMemos.shared`), the active `--library` root, symlinks, or same-file targets.

#### Scenario: Destination inside Apple container or alternate `--library` root is rejected
- **WHEN** `embed_tsrp(src, dst, ..., library_root=lib)` is called with `dst` resolving inside either `~/Library/Group Containers/group.com.apple.VoiceMemos.shared/` or `lib`
- **THEN** the writer MUST fail before creating any temporary or output file
- **AND** zero bytes inside either protected root SHALL be modified.

#### Scenario: Symlink destination, same-file write, or unconfirmed overwrite is refused
- **WHEN** `dst` is a symlink, resolves to the same file as `src`, or already exists without `overwrite=True`
- **THEN** the writer MUST refuse execution without modifying `src` or `dst`.

### Requirement: Modern `tsrp` Encoding with Absolute `[start_s, end_s]` Timings
The writer SHALL serialize valid word-timed JSON, `.srt`, and `.vtt` inputs into Apple's modern `attributedString: {runs, attributeTable}` layout with absolute `[start_s, end_s]` seconds.

#### Scenario: Late-starting words round-trip with exact start and end timestamps
- **WHEN** the writer encodes a sequence including a late-starting word `(text="world.", start_ms=420, end_ms=970)`
- **THEN** `timeRange` MUST be serialized as `[0.42, 0.97]` (absolute start and end seconds, not duration)
- **AND** `murmurs.tsrp.words_from_payload(murmurs.tsrp.extract(dst))` MUST decode `(text="world.", start_ms=420, end_ms=970)` within `±1 ms`.

#### Scenario: Invalid timing range or payload exceeding 16 MiB writer policy is rejected
- **WHEN** an input word/cue has `start_ms < 0` or `end_ms < start_ms`, or serialized `tsrp` JSON exceeds 16 MiB
- **THEN** the writer MUST raise a validation error without writing an output file.

### Requirement: Scoped v1 ISO-BMFF Box Surgery and Chunk-Offset Integrity
For unfragmented single-audio-track self-contained `.m4a` files, writing or replacing `moov/trak/udta/tsrp` SHALL preserve `mdat` bytes verbatim and adjust every `stco`/`co64` offset `>= old_edit_end` accurately.

#### Scenario: Fast-start `.m4a` (`moov` before `mdat`) shifts `stco` and `co64` offsets accurately
- **WHEN** `moov/trak/udta/tsrp` is inserted or resized inside `moov` before `mdat`
- **THEN** every `stco` and `co64` offset `>= old_edit_end` MUST shift by the exact byte delta of `moov`
- **AND** every ancestor box length MUST match its new byte size and `mdat` bytes MUST remain bit-for-bit identical.

#### Scenario: Unsupported container layouts or `stco` overflow fail cleanly
- **WHEN** an input `.m4a` contains fragmented boxes (`moof`, `mvex`, `sidx`), `iloc`/`saio`, external `dref`, ambiguous multi-audio tracks, invalid table lengths, or an adjusted `stco` entry exceeding `0xFFFFFFFF`
- **THEN** the writer MUST reject the file cleanly without writing partial output.

### Requirement: Atomic Finalization and Strict Structural + Timing Verification
Before atomically replacing `dst`, the writer SHALL verify container bounds to exact EOF, sole structured `moov/trak/udta/tsrp` presence, chunk-offset mapping, and exact timing round-trip.

#### Scenario: Verification runs before atomic publish and cleans up on failure
- **WHEN** the temporary `.m4a` finishes writing in the verified parent directory
- **THEN** the writer MUST assert exact EOF box walk, exactly one structured `tsrp` box under `moov/trak/udta/tsrp` (not a fallback-scan hit), preserved chunk-offset targets, and exact `words_from_payload(extract(tmp))` `(text, start_ms, end_ms)` + language match within `±1 ms` before calling `os.replace()`
- **AND** on any error the temporary file MUST be unlinked with zero leftover files.
