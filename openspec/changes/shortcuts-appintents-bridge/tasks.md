# Tasks: `shortcuts-appintents-bridge`

> **Hard Gate:** Implementation is BLOCKED until Spike S1 and Spike S1b in `research-write-voicememos/tasks.md` complete on a disposable macOS test account. This package lives in a **separate repository/distribution (`thoughtpunch/murmurs-shortcuts`)** — zero code is added to `thoughtpunch/murmurs`.

## 1. Separate Package Scaffolding & Safe Runner

- [ ] 1.1 Create separate repo/distribution `thoughtpunch/murmurs-shortcuts` depending on `murmurs` (read-only) so `thoughtpunch/murmurs`'s `pyproject.toml`, `ROADMAP.md`, and `AGENTS.md` Rule #3 remain completely untouched.
- [ ] 1.2 Implement safe `/usr/bin/shortcuts` runner (`shell=False`, `0600` temp `--input-path` cleaned in `finally`, `timeout=30`, strict input sanitization, `outcome_unknown` + post-flight polling + zero auto-retry on timeout).
- [ ] 1.3 Implement `murmurs-shortcuts doctor` reading `/usr/bin/shortcuts list --show-identifiers` without executing any shortcut, and publish auditable Shortcut blueprints (including the in-Shortcut `Count == 1` + exact `name` + `creationDate` guard).

## 2. Pre-Flight Guard & Out-of-Band Human Confirmation

- [ ] 2.1 Implement Python pre-flight guard reading `read_recordings(library, include_deleted=True)` (explicit library parameter, eviction-schema check) plus raw `ZCLOUDRECORDING` title projection (`ZENCRYPTEDTITLE -> ZCUSTOMLABEL -> ZCUSTOMLABELFORSORTING -> "Untitled"`), checking case-folded substring overlap across all rows and printing real fields (`id`, `title`, `recorded_at`, `duration_s`, `folder`).
- [ ] 2.2 Implement interactive-TTY-only (`sys.stdin.isatty()`) human confirmation for CLI `delete-recording` (and keep `delete-recording`, `delete-folder`, and `record-start` excluded from autonomous MCP).
- [ ] 2.3 Implement CLI + MCP tools for approved non-destructive actions (`create-folder`, navigation intents) with honest MCP annotations (`open_world_hint=True`, `read_only_hint=False` for UI/state mutations).

## 3. Synthetic Mocked Test Suite & Disposable Account Verification

- [ ] 3.1 Write comprehensive mocked unit tests (explicit synthetic library fixtures, never touching default personal library) covering substring/case/Unicode collisions, already-deleted/skipped rows, non-TTY refusal, autonomous MCP protocol refusal, timeout `outcome_unknown` + no-retry, shell-injection rejection, and MCP wire annotations.
- [ ] 3.2 Run disposable-account end-to-end verification (never touching personal Voice Memos) and confirm 100% test coverage and clean lint.
