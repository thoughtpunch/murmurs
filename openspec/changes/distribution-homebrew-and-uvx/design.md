# Design: `distribution-homebrew-and-uvx`

## Context

`thoughtpunch/murmurs` uses `pyproject.toml` with `dependencies = []` (zero runtime deps in core) and `[build-system] requires = ["setuptools>=77"]`, with `.github/workflows/publish.yml` publishing via OIDC Trusted Publishing (`environment: pypi`).

## Goals / Non-Goals

### Goals
- Verify published PyPI core AND `[mcp]` packages end-to-end (including lazy `mcp` SDK import and real stdio MCP protocol handshake) after every release.
- Ship a clean, auditable, core-only Homebrew formula in `thoughtpunch/homebrew-tap` verified with `--build-from-source`, `brew audit --strict`, and a realistic synthetic `CloudRecordings.db` `brew test`.
- Guarantee SHA-256 continuity between the workflow's built sdist artifact and the PyPI sdist before opening/updating a Homebrew tap PR.
- Guarantee zero personal machine leakage (`$HOME`, username, installed agent configs) in any terminal demo asset.

### Non-Goals
- Storing long-lived PyPI API tokens in GitHub Secrets (OIDC Trusted Publishing only).
- Bundling `[mcp]` transitive dependencies inside `Formula/murmurs.rb`.

## Decisions

### Decision 1: Post-Publish PyPI `uvx` + Stdio MCP Smoke Job (`needs: publish`)
- Derives `VERSION` directly from the validated release tag (`${GITHUB_REF_NAME#v}` or `workflow_dispatch` input).
- Polls `https://pypi.org/pypi/murmurs/${VERSION}/json` up to 120s with exponential backoff until the new version's wheel and sdist appear.
- **Core CLI check:** runs `uvx --refresh --from "murmurs==${VERSION}" murmurs --version` and asserts exact stdout `murmurs ${VERSION}`.
- **MCP extra check (fixes lazy-import blind spot):** runs `uv run --no-project --with "murmurs[mcp]==${VERSION}" python -` to:
  1. Assert `murmurs.mcp_server.build().name == "murmurs"` (which actually imports `mcp` and `pydantic` inside `build()`).
  2. Spawn `murmurs --library <tmp_lib> --cache <tmp_cache> mcp` over stdio against a synthetic fixture library and verify a real `initialize` + `tools/list` protocol handshake returns all 5 read-only tools.
- *(Operational note: GitHub Actions re-runs of an already-released tag execute that tag's commit; this job applies to subsequent releases or `workflow_dispatch` runs.)*

### Decision 2: Core-Only Homebrew Formula & Artifact-Verified Tap PR
- **Formula (`Formula/murmurs.rb` in `thoughtpunch/homebrew-tap`):**
  - Core-only (`depends_on "python@3.12"`, `depends_on :macos`, zero runtime dependency `resource` stanzas).
  - Explicitly accounts for Homebrew's `--no-build-isolation` pip install against `setuptools>=77` (either provisioning the verified `setuptools` build-backend resource or installing via Homebrew's supported Python virtualenv build path—validated empirically on clean `macos-latest` with `brew install --build-from-source` before merging!).
  - **`test do` block:** creates `<testpath>/Recordings/CloudRecordings.db` with the real required `ZCLOUDRECORDING` schema (`ZUNIQUEID`, `ZPATH`, `ZDATE`, `ZDURATION`, `ZCUSTOMLABEL`, `ZEVICTIONDATE`) + synthetic `.m4a`, passes `--library <testpath>/Recordings --cache <testpath>/cache status`, and asserts valid JSON with `recordings == 1`. Never touches `~/Library/Group Containers/...`.
- **Tap PR automation (`update-homebrew-tap` job in `publish.yml`):**
  - Runs `needs: [verify-and-build, verify-uvx]`, guarded by `if: vars.HOMEBREW_TAP_ENABLED == 'true'`.
  - Downloads the `dist` artifact from `verify-and-build`, computes local sdist SHA-256, fetches PyPI's published sdist digest from `https://pypi.org/pypi/murmurs/${VERSION}/json`, and **asserts exact SHA-256 equality** before proceeding.
  - Uses a fine-grained PAT (`HOMEBREW_TAP_PR_TOKEN`) scoped strictly to `thoughtpunch/homebrew-tap` (`contents: write`, `pull_requests: write`) to idempotently create or update branch `bump/murmurs-${VERSION}` and its single PR.

### Decision 3: 100% Synthetic, Leak-Free CLI Terminal Demo
- `scripts/build_demo_library.py` builds a deterministic synthetic library in a temp directory (`Recordings/CloudRecordings.db` + 3 synthetic `.m4a`/`.qta` memos including exact title `"Q3 Architecture Notes"`).
- `docs/demo.tape` (CLI-only scope — `doctor`, `search`, `show --format srt`):
  - Sets isolated temp `HOME`, `CLAUDE_CONFIG_DIR`, `CODEX_HOME`, `AGY_CONFIG_DIR`, clean `PS1="$ "`, and passes global `--library "$DEMO_LIB" --cache "$DEMO_CACHE"` **before** every subcommand (`murmurs --library "$DEMO_LIB" --cache "$DEMO_CACHE" doctor`, `... search "architecture"`, `... show "Q3 Architecture Notes" --format srt`).
  - Sanitizes/checks rendered output so zero real local usernames, hostnames, real `/Users/<name>` paths, or real installed client configs appear anywhere in the recording.
  - Output asset constrained to `< 1.5 MiB`.

### Decision 4: Post-PyPI Install Hint Cleanup
- Once `murmurs` is published on PyPI, update `src/murmurs/cli.py` (`ImportError` install hint) and `src/murmurs/mcp_server.py` (module docstring) from `git+https://...` to `pip install 'murmurs[mcp]'` / `uvx --from 'murmurs[mcp]' murmurs mcp`.
