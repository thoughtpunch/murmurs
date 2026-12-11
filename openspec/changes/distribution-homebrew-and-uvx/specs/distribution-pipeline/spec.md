# Spec: Distribution Pipeline (`distribution-pipeline`)

## Purpose

Specify end-to-end post-publish PyPI `uvx` + MCP stdio verification, a clean-runner-verified core-only Homebrew tap formula with SHA-256 artifact continuity, and a 100% synthetic leak-free CLI terminal demo pipeline.

## ADDED Requirements

### Requirement: Post-Publish PyPI `uvx` and MCP Protocol Verification
After `.github/workflows/publish.yml` publishes a release `vX.Y.Z` to PyPI, a `verify-uvx` job (`needs: publish`) SHALL verify both the published core CLI and a live `[mcp]` stdio protocol handshake against synthetic paths.

#### Scenario: Published release passes CLI version and MCP stdio protocol checks
- **WHEN** `verify-uvx` runs after PyPI publish for release `vX.Y.Z`
- **THEN** it MUST wait for `https://pypi.org/pypi/murmurs/X.Y.Z/json` availability (up to 120s backoff)
- **AND** it MUST assert `uvx --refresh --from "murmurs==X.Y.Z" murmurs --version` outputs `murmurs X.Y.Z`
- **AND** it MUST run `uv run --no-project --with "murmurs[mcp]==X.Y.Z"` asserting `murmurs.mcp_server.build().name == "murmurs"` and completing a stdio MCP `initialize` + `tools/list` handshake against synthetic `--library` and `--cache` temp directories.

### Requirement: Core-Only Homebrew Tap Formula with Artifact Continuity
`Formula/murmurs.rb` in `thoughtpunch/homebrew-tap` SHALL install core `murmurs` from source cleanly on macOS, pass `brew audit --strict` and synthetic `brew test`, and update only from verified matching sdist digests.

#### Scenario: Homebrew formula builds from source and passes realistic synthetic test
- **WHEN** CI runs `brew install --build-from-source`, `brew audit --strict`, and `brew test thoughtpunch/tap/murmurs` on a clean `macos-latest` runner
- **THEN** the formula MUST build with zero runtime dependency failures (properly provisioning its PEP 517 `setuptools>=77` build backend)
- **AND** `test do` MUST create a valid synthetic `Recordings/CloudRecordings.db` with required `ZCLOUDRECORDING` columns + synthetic `.m4a`, invoke `murmurs --library <testpath>/Recordings --cache <testpath>/cache status`, and assert expected recording counts without reading `~/Library/Group Containers/`.

#### Scenario: Automated tap PR verifies sdist SHA-256 continuity and updates idempotently
- **WHEN** `update-homebrew-tap` runs after `verify-uvx` passes
- **THEN** it MUST assert that the PyPI sdist SHA-256 equals the workflow's own built `dist/*.tar.gz` SHA-256 before opening or updating branch `bump/murmurs-X.Y.Z`.

### Requirement: Leak-Free 100% Synthetic CLI Terminal Demo
Any terminal demo committed for documentation SHALL run strictly against synthetic temporary fixtures with isolated environment directories and exact CLI syntax.

#### Scenario: Demo recording leaks zero personal paths, usernames, or client configs
- **WHEN** the CLI demo pipeline executes `doctor`, `search`, and `show "Q3 Architecture Notes" --format srt`
- **THEN** it MUST pass global `--library` and `--cache` before every subcommand, isolate `HOME`, `CLAUDE_CONFIG_DIR`, `CODEX_HOME`, and `AGY_CONFIG_DIR` to temp directories, use the exact synthetic title `"Q3 Architecture Notes"` (or ID), and output an asset under 1.5 MiB containing zero local usernames or real Voice Memos data.
