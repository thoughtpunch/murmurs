# Tasks: `exported-tsrp-writer`

## 1. Pure-Stdlib ISO-BMFF `tsrp` Writer (`src/murmurs/tsrp_write.py`)

- [ ] 1.1 Implement copy-only containment firewall accepting active `library_root` (reusing `export._check_non_overlapping` + full `group.com.apple.VoiceMemos.shared` root refusal, symlink refusal, same-file refusal, explicit `overwrite=False` default, and verified single-directory temp + `os.replace`).
- [ ] 1.2 Implement input parsers/validators for word-timed JSON, `.srt`, and `.vtt` → modern Apple `attributedString: {runs, attributeTable}` with absolute `[start_s, end_s]` timings and 16 MiB writer policy ceiling.
- [ ] 1.3 Implement streaming MP4 box parser/rewriter for the scoped v1 profile (unfragmented single audio track + single `mdat`), placing/replacing `moov/trak/udta/tsrp`, adjusting `stco`/`co64` offsets `>= old_edit_end`, handling `size==0`, `largesize`, and `uuid`, and cleanly rejecting `moof`/`mvex`/`sidx`/`iloc`/`saio`/external `dref`/multi-track/`stco` overflow.
- [ ] 1.4 Implement pre-publish verification asserting exact EOF box walk, exactly one structured `moov/trak/udta/tsrp` atom, chunk-offset mapping into preserved `mdat`, and `murmurs.tsrp.words_from_payload(murmurs.tsrp.extract(tmp))` exact `(text, start_ms, end_ms)` ±1 ms + language match.

## 2. CLI Integration, Playability Smoke Test & Synthetic Suite

- [ ] 2.1 Add `murmurs embed-tsrp <input.m4a> --transcript <file.json|srt|vtt> --output <out.m4a> [--locale en_US] [--overwrite]` passing active `--library` into the containment firewall.
- [ ] 2.2 Add synthetic unit tests (`tests/test_tsrp_write.py`) covering fast-start (`moov→mdat`), trailing-`moov` (`mdat→moov`), late-starting words (`start_ms > 0`), `stco` & `co64` offsets, `stco` overflow refusal, `moof`/`mvex`/`sidx`/`iloc`/`saio`/multi-track refusal, `size==0`, `largesize`, exact 16 MiB boundary, existing `tsrp` replacement, alternate `--library` & Apple container firewall refusal, symlink/overwrite refusal, and temp cleanup.
- [ ] 2.3 Add macOS CI decode smoke test generating a real playable AAC `.m4a` fixture and verifying `afinfo` / `AVFoundation` playability before claiming QuickTime/AVFoundation compatibility, plus 100.00% coverage, zero non-stdlib imports, and clean `ruff` lint.
