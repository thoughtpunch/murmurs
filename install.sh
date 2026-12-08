#!/bin/sh
# Install murmurs for Claude Code: the command, the MCP server, the skill and the slash command.
# Run from a clone of this repo. Needs uv (https://docs.astral.sh/uv/) and the claude CLI.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
uv tool install --force --editable "$here[mcp]"
cfg="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"
mkdir -p "$cfg/skills" "$cfg/commands"
ln -sfn "$here/skills/apple-voice-memos" "$cfg/skills/apple-voice-memos"
ln -sf "$here/commands/voice-memos.md" "$cfg/commands/voice-memos.md"
claude mcp remove --scope user murmurs >/dev/null 2>&1 || true
claude mcp add --scope user murmurs -- murmurs mcp
echo "Installed. Grant Full Disk Access to your terminal, then try: murmurs status"
