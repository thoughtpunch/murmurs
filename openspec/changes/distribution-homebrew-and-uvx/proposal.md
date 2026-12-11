# Proposal: `distribution-homebrew-and-uvx` — PyPI `uvx` Protocol Smoke, Homebrew Core Tap & Synthetic Demo Assets

> **Change type:** Release engineering & distribution RFC specification (using the `spec-driven` OpenSpec schema)
> **Status:** Request for Comments (Draft RFC — zero production code changed yet)
> **Owner:** `thoughtpunch/murmurs`

## Why

`murmurs` `v0.2.0` is tagged on GitHub with `.github/workflows/publish.yml` wired for OIDC PyPI Trusted Publishing. Three distribution gaps remain before launching on curated macOS lists (`jaywcjlove/awesome-mac`, `iCHAIT/awesome-macOS`, `awesome-mcp-servers`, Show HN, Automators Talk):

1. **Real Post-Publish PyPI `uvx` + MCP Protocol Smoke Verification:** Simply running `import murmurs.mcp_server` proves nothing because `mcp` is imported lazily inside `build()` (`src/murmurs/mcp_server.py:31`). We need a real post-publish check verifying both core CLI output (`murmurs X.Y.Z`) and `[mcp]` stdio `initialize` + `tools/list` against synthetic paths.
2. **Core-Only Homebrew Tap (`thoughtpunch/homebrew-tap`):** macOS CLI users and awesome-mac maintainers expect `brew install thoughtpunch/tap/murmurs`, with a verified clean-runner `--build-from-source` build, authentic synthetic schema in `brew test`, and artifact SHA-256 verification against the workflow's own built sdist.
3. **Privacy-Safe Synthetic CLI Terminal Demo:** A reproducible ~15-second terminal recording built strictly against a synthetic fixture library with isolated `HOME` and client-config directories so zero personal usernames, paths, or installed tools leak into `README.md`.

## Prior Art & Reuse Evaluation

- **Existing `.github/workflows/publish.yml` & `tests/test_mcp_server.py`:** Reuse the exact `mcp_server.build().name == "murmurs"` check (`publish.yml:51`) and stdio MCP `initialize`/`tools/list` pattern (`tests/test_mcp_server.py:130`), plus `tests/helpers.py`'s synthetic `CloudRecordings.db` schema helper.
- **Homebrew Python Formulae guidance (`Language::Python::Virtualenv`):** Core has zero runtime dependencies (`pyproject.toml` `dependencies = []`), while its PEP 517 build backend is `setuptools>=77`—so the formula explicitly provisions/tests the build backend cleanly under Homebrew's `--no-build-isolation` install mode.

## What Changes

1. **Post-Publish PyPI `uvx` & MCP Protocol Smoke Job (`.github/workflows/publish.yml`, `needs: publish`):**
   - Polls `https://pypi.org/pypi/murmurs/<version>/json` up to 120s with backoff.
   - Verifies exact CLI output `murmurs <version>` via `uvx --refresh --from "murmurs==<version>" murmurs --version`.
   - Verifies `[mcp]` via `uv run --no-project --with "murmurs[mcp]==<version>"` asserting `murmurs.mcp_server.build().name == "murmurs"` AND a real stdio `initialize` + `tools/list` protocol handshake against synthetic `--library` / `--cache` temp dirs.
   - *(Note on GitHub Actions rerun semantics: rerunning a historical `v0.2.0` workflow executes the `v0.2.0` commit; this new smoke job activates on the next release or manual `workflow_dispatch`.)*
2. **Core-Only Homebrew Tap (`thoughtpunch/homebrew-tap`):**
   - `Formula/murmurs.rb` installs core `murmurs` (zero runtime deps; provisions `setuptools>=77` build backend as required by Homebrew `--no-build-isolation`, verified on clean `macos-latest` via `brew install --build-from-source`, `brew audit --strict`, and `brew test`).
   - `test do` creates a valid synthetic `Recordings/CloudRecordings.db` with required `ZCLOUDRECORDING` columns, invokes `murmurs --library <testpath>/Recordings --cache <testpath>/cache status`, and asserts exact expected recording count.
   - Optional `update-homebrew-tap` job (`needs: verify-uvx`, guarded by `vars.HOMEBREW_TAP_ENABLED == 'true'`) verifies that PyPI's published sdist SHA-256 equals the workflow's own uploaded `dist/*.tar.gz` SHA-256 before idempotently creating/updating a single version PR on `thoughtpunch/homebrew-tap`.
3. **100% Synthetic CLI Terminal Demo (`scripts/build_demo_library.py` + `docs/demo.tape`):**
   - Scoped cleanly to CLI commands (`doctor`, `search`, `show "Q3 Architecture Notes" --format srt`) with global `--library` and `--cache` passed **before** every subcommand, exact title lookup, and isolated `HOME`, `CLAUDE_CONFIG_DIR`, `CODEX_HOME`, `AGY_CONFIG_DIR` + sanitized paths so `doctor` leaks zero local machine state.
4. **Post-PyPI Install Hint Cleanup:** Update git-install hints in `src/murmurs/cli.py` and `src/murmurs/mcp_server.py` to PyPI/uvx commands once `murmurs` is live on PyPI.

## Capabilities

### New Capabilities

- `distribution-pipeline`: Post-publish PyPI `uvx` + MCP stdio smoke job, core-only Homebrew tap formula & SHA-verified PR automation, and 100% synthetic leak-free CLI terminal demo pipeline.

### Modified Capabilities

- `.github/workflows/publish.yml` (additive `verify-uvx` + optional `update-homebrew-tap` jobs).
- `README.md`, `src/murmurs/cli.py`, `src/murmurs/mcp_server.py` (Homebrew install one-liner, synthetic CLI demo asset, PyPI/uvx install hints once live).

## Impact

- **Core code:** Zero runtime dependencies added.
- **Privacy guarantee:** Both Homebrew `brew test` and the terminal demo operate strictly on isolated synthetic fixtures with zero personal data or local host path leakage.

## Out of Scope

- Submitting to `homebrew-core` before meeting its organic star/fork threshold.
- Bundling `[mcp]` runtime dependencies inside the Homebrew core formula (MCP users run `uvx --from "murmurs[mcp]" murmurs mcp`).
- Automated bot posting to external communities.
