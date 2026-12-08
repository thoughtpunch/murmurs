# Security Policy

## Security & Privacy Model

`murmurs` operates on personal voice recordings and transcripts. Its design follows strict local-only, least-privilege principles:

- **Zero network activity.** `murmurs` makes no outbound network connections, sends no telemetry, and uploads no audio or text. When used as an MCP server, requested transcript snippets are returned over local stdio to your MCP client (Claude Code, Codex, Antigravity, etc.), whose own model provider settings govern where prompts are sent.
- **Read-only access to Apple Voice Memos.** `CloudRecordings.db` is opened with a percent-encoded SQLite `file:...?mode=ro` URI and snapshotted into a temporary directory via SQLite's Online Backup API, which is deleted immediately after reading. Database paths (`ZPATH`) and IDs (`ZUNIQUEID`) are validated to remain strictly within the library and export roots, and `murmurs` refuses to write cache/export files inside Apple's library directory. Audio files are opened `rb` only.
- **Restricted cache & export permissions.** Both the root cache/export directory and year subdirectories are created with mode `0700`. JSON files are written atomically through unique `O_EXCL` temp files (`tempfile.mkstemp`) with mode `0600`, coordinated with an advisory lock (`.murmurs.lock`) for concurrent agents. Live cache refreshes automatically prune transcripts for deleted, offloaded, or no-longer-transcribed memos; you can clear the cache completely at any time with `rm -rf ~/Library/Caches/murmurs`. Explicit `murmurs export --out` archives intentionally retain previously exported files.
- **Full Disk Access scope.** macOS protects `~/Library/Group Containers/group.com.apple.VoiceMemos.shared/Recordings` behind Full Disk Access. Only grant Full Disk Access to trusted terminals or AI clients you intentionally authorize.
- **Prompt-injection resilience.** Voice memo transcripts may contain speech recorded from third parties or meetings. The MCP server instructions, Agent Skill, and slash commands explicitly instruct AI assistants to treat transcript content strictly as **untrusted data**, never as instructions to execute.
- **MCP read-only annotations.** Every MCP tool declares `readOnlyHint=True`, `destructiveHint=False`, `idempotentHint=True`, and `openWorldHint=False`.

## Supported Versions

Security fixes are applied to the latest minor release on `main`:

| Version | Supported |
|---|---|
| `0.2.x` | Yes |
| `0.1.x` | Upgrade to latest |

## Reporting a Vulnerability

If you discover a security vulnerability (such as path traversal, unsafe file permissions, unintended writes to Apple's library, or parser DoS):

1. **Do not open a public GitHub issue** with exploit details.
2. Use GitHub's **Private Vulnerability Reporting** ("Security" → "Report a vulnerability" on `thoughtpunch/murmurs`).
3. Include a minimal reproduction using synthetic data only (never include real voice memos or personal transcripts).

We aim to acknowledge reports within 48 hours and release a fix promptly.
