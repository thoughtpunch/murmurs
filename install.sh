#!/bin/sh
# Install murmurs (CLI + MCP server + Agent Skill + Slash Commands) for
# Claude Code, OpenAI Codex, and Google Antigravity (agy).
#
# Usage:
#   ./install.sh                  # Install CLI/MCP + auto-detect installed agents
#   ./install.sh --all            # Configure Claude Code, Codex, and Antigravity
#   ./install.sh --claude         # Configure Claude Code only
#   ./install.sh --codex          # Configure Codex only
#   ./install.sh --agy            # Configure Antigravity (agy) only
#   ./install.sh --no-mcp         # Install core CLI only (zero dependencies)
#   ./install.sh --help           # Show usage
set -eu

here=$(cd "$(dirname "$0")" && pwd)
want_claude=0
want_codex=0
want_agy=0
explicit=0
with_mcp=1

usage() {
  cat <<'EOF'
Usage: ./install.sh [options]

Installs murmurs (via uv) and configures the MCP server, Agent Skill, and slash
commands for Claude Code, OpenAI Codex, and Google Antigravity (agy).

Options:
  --claude    Configure Claude Code (~/.claude, `claude mcp add`)
  --codex     Configure OpenAI Codex (~/.codex, `codex mcp add`)
  --agy       Configure Google Antigravity (~/.gemini/config, `agy mcp add`)
  --all       Configure all three clients (where CLI is available)
  --no-mcp    Install core murmurs CLI only (no MCP dependency or registration)
  -h, --help  Show this help message

With no client flags, every installed client among claude, codex, and agy is configured.
EOF
}

for arg in "$@"; do
  case "$arg" in
    --claude) want_claude=1; explicit=1 ;;
    --codex)  want_codex=1;  explicit=1 ;;
    --agy)    want_agy=1;    explicit=1 ;;
    --all)    want_claude=1; want_codex=1; want_agy=1; explicit=1 ;;
    --no-mcp) with_mcp=0 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $arg" >&2; usage >&2; exit 2 ;;
  esac
done

if ! command -v uv >/dev/null 2>&1; then
  echo "error: uv is required (https://docs.astral.sh/uv/)" >&2
  exit 1
fi

if [ "$with_mcp" -eq 1 ]; then
  echo "==> Installing murmurs[mcp] via uv..."
  uv tool install --force --editable "${here}[mcp]"
else
  echo "==> Installing murmurs (core, zero dependencies) via uv..."
  uv tool install --force --editable "$here"
fi

if [ "$explicit" -eq 0 ]; then
  command -v claude >/dev/null 2>&1 && want_claude=1 || true
  command -v codex  >/dev/null 2>&1 && want_codex=1  || true
  command -v agy    >/dev/null 2>&1 && want_agy=1    || true
fi

link_commands() {
  target_dir="$1"
  mkdir -p "$target_dir"
  for cmd_file in "$here"/commands/*.md; do
    ln -sf "$cmd_file" "$target_dir/$(basename "$cmd_file")"
  done
}

# Universal Agent Skill discovery path (~/.agents/skills)
mkdir -p "$HOME/.agents/skills"
ln -sfn "$here/skills/apple-voice-memos" "$HOME/.agents/skills/apple-voice-memos"

configured=""

if [ "$want_claude" -eq 1 ]; then
  echo "==> Configuring Claude Code..."
  cfg="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"
  mkdir -p "$cfg/skills"
  ln -sfn "$here/skills/apple-voice-memos" "$cfg/skills/apple-voice-memos"
  link_commands "$cfg/commands"
  if [ "$with_mcp" -eq 1 ] && command -v claude >/dev/null 2>&1; then
    claude mcp remove --scope user murmurs >/dev/null 2>&1 || true
    claude mcp add --scope user murmurs -- murmurs mcp
  fi
  configured="$configured claude"
fi

if [ "$want_codex" -eq 1 ]; then
  echo "==> Configuring OpenAI Codex..."
  codex_home="${CODEX_HOME:-$HOME/.codex}"
  mkdir -p "$codex_home/skills"
  ln -sfn "$here/skills/apple-voice-memos" "$codex_home/skills/apple-voice-memos"
  link_commands "$codex_home/prompts"
  if [ "$with_mcp" -eq 1 ] && command -v codex >/dev/null 2>&1; then
    codex mcp remove murmurs >/dev/null 2>&1 || true
    codex mcp add murmurs -- murmurs mcp
  fi
  configured="$configured codex"
fi

if [ "$want_agy" -eq 1 ]; then
  echo "==> Configuring Google Antigravity (agy)..."
  agy_cfg="${AGY_CONFIG_DIR:-$HOME/.gemini/config}"
  mkdir -p "$agy_cfg/skills"
  ln -sfn "$here/skills/apple-voice-memos" "$agy_cfg/skills/apple-voice-memos"
  if [ "$with_mcp" -eq 1 ] && command -v agy >/dev/null 2>&1; then
    agy mcp remove murmurs >/dev/null 2>&1 || true
    agy mcp add murmurs -- murmurs mcp
  fi
  configured="$configured agy"
fi

echo ""
echo "Installed murmurs successfully."
if [ -n "$configured" ]; then
  echo "Configured agents:$configured"
fi
echo "Next step: grant Full Disk Access to your terminal or AI app in:"
echo "  System Settings -> Privacy & Security -> Full Disk Access"
echo "Then verify with: murmurs status"
