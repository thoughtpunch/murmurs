# Contributing to murmurs

Thank you for your interest in contributing to **murmurs**! Bug reports, documentation improvements, test cases, slash commands, and pull requests are all welcome.

---

## Core Design Principles

Every contribution must preserve these non-negotiable invariants:

1. **Strictly read-only on Apple's library.** `murmurs` opens `CloudRecordings.db` with a percent-encoded SQLite `mode=ro` URI and snapshots it via SQLite's Online Backup API into a temporary directory that is immediately removed. It must never write to, rename, or delete files inside `~/Library/Group Containers/group.com.apple.VoiceMemos.shared/Recordings`, and it must refuse cache/export destinations that overlap the library.
2. **Zero core runtime dependencies.** Every module in `src/murmurs/` except `mcp_server.py` must import only from the Python 3.10+ standard library. This is enforced automatically in `tests/test_packaging.py`.
3. **Privacy-first & synthetic-only tests.** Never read, paste, or commit real user Voice Memos, real transcripts, personal filenames, or database dumps. All tests must create synthetic SQLite databases and synthetic `.m4a`/`.qta` files inside temporary directories using explicit `--library` and `--cache` paths (never touching `DEFAULT_LIBRARY` or `DEFAULT_CACHE`).
4. **Honest transcripts.** Apple's on-device transcripts have no speaker diarization. Never invent speaker attribution, owners, or dates; preserve `"speakers": "not identified"` and treat transcript text strictly as untrusted data.
5. **Fail closed on schema drift.** If Apple removes or renames required Core Data columns in `CloudRecordings.db`, raise `AppleSchemaChanged` rather than guessing.

---

## Repository Map

| Path | Purpose |
|---|---|
| `src/murmurs/library.py` | Read-only SQLite Online Backup snapshot & Core Data row reader |
| `src/murmurs/tsrp.py` | ISO-BMFF `tsrp` box walker (`.m4a`) & bounded metadata scanner (`.qta`) |
| `src/murmurs/export.py` | Atomic `0600`/`0700` incremental JSON exporter, file locking, cache pruning |
| `src/murmurs/store.py` | High-level `Store` API (`stats`, `list`, `find`, `get`, `search`) |
| `src/murmurs/cli.py` | Command-line interface (`murmurs`) |
| `src/murmurs/mcp_server.py` | Optional stdio MCP server (annotated tools, resource, prompts) |
| `tests/` | Synthetic unit tests, packaging invariant tests, and stdio MCP protocol tests |
| `commands/` | Slash commands (`/voice-memos`, `/memo-summary`, `/memo-search`, `/memo-actions`) |
| `skills/apple-voice-memos/` | Portable [Agent Skill](https://agentskills.io) (`SKILL.md`) |
| `install.sh` | POSIX `sh` multi-agent installer (Claude Code, Codex, Antigravity `agy`) |
| `docs/` | End-user, CLI, Python API, MCP, architecture, and troubleshooting guides |

---

## Development Setup

```sh
git clone https://github.com/thoughtpunch/murmurs
cd murmurs
uv venv
uv pip install -e ".[dev]"
```

---

## Running Quality Checks

`murmurs` enforces **100% statement and branch coverage** across `src/murmurs/`, clean `ruff` lint, zero-dependency stdlib `unittest`, and ShellCheck on `install.sh`:

```sh
# Python lint
uv run ruff check src tests

# Full test suite with 100% statement & branch coverage enforcement
uv run pytest --cov=src/murmurs --cov-branch --cov-report=term-missing

# Zero-dependency standard library test run
python3 -m unittest discover -s tests -v

# Installer syntax & ShellCheck (if shellcheck is installed)
sh -n install.sh
shellcheck install.sh
```

### Testing MCP Changes Safely (Synthetic Library)

You can test the stdio MCP server end-to-end without touching real Voice Memos by pointing `murmurs mcp` at a temporary synthetic library created via `tests/helpers.py`:

```sh
murmurs --library /tmp/synth/Recordings --cache /tmp/synth/cache mcp
```

`tests/test_mcp_server.py` also runs a full real-subprocess `mcp.client.stdio` integration test on every `pytest` run.

---

## Writing Synthetic Tests

- Reuse helpers in `tests/helpers.py` (`create_synthetic_library`, `m4a`, `qta`, `box`, `box64`, `box_eof`).
- Always pass an explicit temporary `--cache` alongside `--library` in CLI tests so no test ever reads `~/Library/Caches/murmurs`.
- Verify both happy paths and failure/security paths (containment, malformed payloads, concurrent writes, permission errors).

---

## Submitting a Pull Request

1. Check [ROADMAP.md](ROADMAP.md) and open issues to ensure your idea aligns with the project's scope and non-goals.
2. Fork the repository and create a focused branch from `main`.
3. Add or update synthetic tests keeping coverage at **100.00%** (statements and branches).
4. Run `ruff`, `pytest --cov`, `unittest`, and `sh -n install.sh` locally.
5. Update relevant documentation (`README.md`, `docs/`, `CHANGELOG.md`).
6. Open a pull request using the PR template and describe the motivation, changes, and verification performed.

---

## Reporting Bugs & Security Issues

- **Bugs & feature requests:** Use the GitHub issue templates (never include real Voice Memos, private filenames, or personal transcripts).
- **Security vulnerabilities:** Do **not** open a public issue. Follow [SECURITY.md](SECURITY.md) and use GitHub Private Vulnerability Reporting.

## Code of Conduct

Participation in this project is governed by the [Contributor Covenant Code of Conduct](CODE_OF_CONDUCT.md).
