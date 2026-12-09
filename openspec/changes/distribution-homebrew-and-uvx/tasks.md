# Tasks: `distribution-homebrew-and-uvx`

## 1. PyPI Release & Real `uvx` + MCP Stdio Verification

- [ ] 1.1 Register Pending Trusted Publisher on PyPI (`murmurs`, `thoughtpunch/murmurs`, `publish.yml`, `pypi`) and re-run `v0.2.0` publish workflow.
- [x] 1.2 Add `verify-uvx` job (`needs: publish`) to `.github/workflows/publish.yml` with 120s backoff verifying exact `murmurs X.Y.Z` CLI output via `uvx` AND `mcp_server.build().name == "murmurs"` + stdio `initialize`/`tools/list` protocol check via `uv run --no-project --with "murmurs[mcp]==X.Y.Z"` against synthetic paths.
- [x] 1.3 Once PyPI is live, update git-install hints in `src/murmurs/cli.py` and `src/murmurs/mcp_server.py` to PyPI/`uvx` commands (keeping 100% coverage and passing tests).

## 2. Core-Only Homebrew Tap (`thoughtpunch/homebrew-tap`)

- [ ] 2.1 Create `thoughtpunch/homebrew-tap` with `Formula/murmurs.rb` (core-only, zero runtime deps, verified `setuptools>=77` build-backend provisioning, realistic synthetic `Recordings/CloudRecordings.db` + `--library` + `--cache` `test do` block) and `macos-latest` CI running `brew install --build-from-source`, `brew audit --strict`, and `brew test`.
- [x] 2.2 Add `update-homebrew-tap` job (`needs: [verify-and-build, verify-uvx]`, `if: vars.HOMEBREW_TAP_ENABLED == 'true'`) verifying PyPI sdist SHA-256 equals the run's built `dist/*.tar.gz` SHA-256 and idempotently creating/updating PR `bump/murmurs-X.Y.Z`.
- [x] 2.3 Add `brew install thoughtpunch/tap/murmurs` to `README.md` once the tap is live.

## 3. Leak-Free 100% Synthetic CLI Terminal Demo

- [x] 3.1 Add `scripts/build_demo_library.py` + `docs/demo.tape` running `doctor`, `search`, and `show "Q3 Architecture Notes" --format srt` with global `--library`/`--cache` before subcommands and isolated `HOME`/`CLAUDE_CONFIG_DIR`/`CODEX_HOME`/`AGY_CONFIG_DIR`.
- [ ] 3.2 Generate the `< 1.5 MiB` demo asset, audit it for zero local username/path/client-config leakage, and embed it in `README.md`.
