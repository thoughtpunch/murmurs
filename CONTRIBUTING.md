# Contributing to murmurs

Thank you for your interest in contributing to **murmurs**! We welcome bug reports, documentation improvements, test cases, and pull requests.

## Core Principles

Before making changes, please keep these invariants in mind:

1. **Strictly read-only.** `murmurs` must never write to, lock, rename, or delete anything inside Apple's Voice Memos library (`~/Library/Group Containers/group.com.apple.VoiceMemos.shared/Recordings`).
2. **Zero core runtime dependencies.** Everything in `src/murmurs/` except `mcp_server.py` must rely solely on the Python 3.10+ standard library.
3. **Privacy-first & synthetic-only tests.** Never commit real Voice Memos audio files, real transcripts, personal filenames, or database dumps. All tests must build synthetic `.m4a`/`.qta` files and synthetic SQLite databases in temporary directories.
4. **Honest transcripts.** Never invent speaker labels, owners, or timestamps. Keep `"speakers": "not identified"` intact.
5. **Fail closed on schema drift.** If Apple changes `CloudRecordings.db`, raise `AppleSchemaChanged` rather than silently returning incorrect fields.

## Development Setup

```sh
git clone https://github.com/thoughtpunch/murmurs
cd murmurs
uv venv
uv pip install -e ".[dev]"
```

## Running Tests & Lint

`murmurs` enforces **100% statement and branch coverage** across `src/murmurs/` and clean `ruff` checks:

```sh
# Lint
uv run ruff check src tests

# Full pytest + coverage suite (including MCP stdio integration tests)
uv run pytest --cov=src/murmurs --cov-branch --cov-report=term-missing

# Standard library unittest (verifies zero-dependency core)
python3 -m unittest discover -s tests -v
```

## Submitting a Pull Request

1. Fork the repository and create a topic branch from `main`.
2. Add or update tests for your changes (using synthetic fixtures only).
3. Ensure `ruff check src tests` and `pytest` with 100% coverage pass locally.
4. Update relevant documentation (`README.md`, `docs/`, `CHANGELOG.md`).
5. Open a pull request describing the motivation, changes, and verification steps.

## Code of Conduct

This project follows the [Contributor Covenant Code of Conduct](CODE_OF_CONDUCT.md).
