# Security Policy

## Security & Privacy Model

`murmurs` operates on personal voice recordings and transcripts. Its design follows strict local-only, least-privilege principles:

- **Zero network activity.** `murmurs` makes no outbound network connections, sends no telemetry, and uploads no audio or text.
- **Read-only access to Apple Voice Memos.** `CloudRecordings.db` is opened with SQLite `mode=ro` and snapshotted into a temporary directory via SQLite's Online Backup API, which is deleted immediately after reading. Audio files are opened `rb` only.
- **Restricted cache & export permissions.** Exported JSON files are created atomically with mode `0600` (owner read/write only) inside directories created with mode `0700`.
- **Full Disk Access scope.** macOS protects `~/Library/Group Containers/group.com.apple.VoiceMemos.shared/Recordings` behind Full Disk Access. Only grant Full Disk Access to trusted terminals or AI clients you intentionally authorize.
- **Prompt-injection resilience.** Voice memo transcripts may contain speech recorded from third parties or meetings. The MCP server instructions, Agent Skill, and slash commands explicitly instruct AI assistants to treat transcript content strictly as **untrusted data**, never as instructions to execute.
- **MCP read-only annotations.** Every MCP tool declares `readOnlyHint=True`, `destructiveHint=False`, `idempotentHint=True`, and `openWorldHint=False`.

## Supported Versions

Security fixes are applied to the latest minor release on `main`:

| Version | Supported |
|---|---|
| `0.1.x` | Yes |

## Reporting a Vulnerability

If you discover a security vulnerability (such as path traversal, unsafe file permissions, unintended writes to Apple's library, or parser DoS):

1. **Do not open a public GitHub issue** with exploit details.
2. Use GitHub's **Private Vulnerability Reporting** ("Security" → "Report a vulnerability" on `thoughtpunch/murmurs`).
3. Include a minimal reproduction using synthetic data only (never include real voice memos or personal transcripts).

We aim to acknowledge reports within 48 hours and release a fix promptly.
