# Troubleshooting

## Permission Denied / Full Disk Access

**Symptom:**

```text
error: Permission denied reading .../CloudRecordings.db. Grant Full Disk Access to the program running this.
```

**Fix:**
1. Open **System Settings → Privacy & Security → Full Disk Access**.
2. Toggle **on** the app that actually spawns `murmurs`:
   - Terminal / iTerm2 / Ghostty / Warp / WezTerm (for CLI, Claude Code, Codex CLI, Antigravity CLI)
   - Claude Desktop / Cursor / VS Code / Antigravity IDE (for desktop MCP hosts)
3. **Quit and reopen** the terminal or app (macOS applies Full Disk Access changes only on restart).
4. Verify with `murmurs status`.

## `murmurs` Command Not Found in MCP Clients

**Symptom:** Claude Desktop, Codex, or Antigravity fails to launch `murmurs mcp` with `ENOENT` or `command not found`.

**Fix:**
1. Ensure `uv tool install ".[mcp]"` completed and `~/.local/bin` is on your `PATH` (`uv tool update-shell`).
2. Find the absolute path with `which murmurs` (usually `/Users/<you>/.local/bin/murmurs`).
3. Register the MCP server using the full path if your GUI client does not inherit your login shell's `PATH`:

   ```sh
   claude mcp add --scope user murmurs -- "$(which murmurs)" mcp
   codex mcp add murmurs -- "$(which murmurs)" mcp
   agy mcp add murmurs -- "$(which murmurs)" mcp
   ```

## Missing `mcp` Optional Dependency

**Symptom:**

```text
error: No module named 'mcp'. Install the MCP extra from a checkout: uv tool install '.[mcp]' or uv tool install --from 'git+https://github.com/thoughtpunch/murmurs' 'murmurs[mcp]'
```

**Fix:** Reinstall with the `[mcp]` extra from your clone (or git URL):

```sh
uv tool install --force ".[mcp]"
```

## A Recording Has `has_transcript: false`

Apple only generates transcripts when:
- The recording is downloaded to this Mac (`audio_on_this_mac: true`). If it shows `audio_on_this_mac: false`, open the **Voice Memos** app and play or download the recording from iCloud.
- The recording was made on a macOS/iOS version supporting on-device Voice Memos transcription and contains recognizable speech (very short clips or ambient audio often have no transcript).

Once Apple finishes transcribing and updates the audio file's size/mtime, `murmurs` automatically detects the new signature and indexes the transcript on the next run.

## `AppleSchemaChanged`

**Symptom:**

```text
error: Apple schema changed: missing {...}
```

`murmurs` intentionally refuses to guess when Apple renames or drops columns in `CloudRecordings.db`. Please open a GitHub issue with your macOS version and the error message (never include personal recording data).
