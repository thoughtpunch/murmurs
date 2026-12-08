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
#   ./install.sh --no-mcp         # Install core CLI only (zero dependencies; skips agent MCP setup)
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

Note: By default this installs an editable link tied to this clone directory
(do not move or delete the clone after installing).

Options:
  --claude    Configure Claude Code (~/.claude, `claude mcp add`)
  --codex     Configure OpenAI Codex (~/.codex, `codex mcp add`)
  --agy       Configure Google Antigravity (~/.gemini/config, `agy mcp add`)
  --all       Configure all three clients (where CLI is available)
  --no-mcp    Install core murmurs CLI only (zero dependencies; exits unless a client flag is given)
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
  if [ "$explicit" -eq 0 ]; then
    echo ""
    echo "Installed murmurs core CLI (zero dependencies)."
    echo "Next step: grant Full Disk Access to your terminal, then try: murmurs status"
    exit 0
  fi
fi

# Resolve absolute binary path so GUI/IDE MCP hosts without ~/.local/bin on PATH still work.
murmurs_bin="murmurs"
if bin_dir=$(uv tool dir --bin 2>/dev/null) && [ -x "$bin_dir/murmurs" ]; then
  murmurs_bin="$bin_dir/murmurs"
elif found=$(command -v murmurs 2>/dev/null); then
  murmurs_bin="$found"
fi

if [ "$explicit" -eq 0 ]; then
  if command -v claude >/dev/null 2>&1; then want_claude=1; fi
  if command -v codex >/dev/null 2>&1; then want_codex=1; fi
  if command -v agy >/dev/null 2>&1; then want_agy=1; fi
fi

# Safely create or update a symlink without silently clobbering user-authored files or directories.
safe_link() {
  src="$1"
  dst="$2"
  if [ -L "$dst" ]; then
    rm -f "$dst"
  elif [ -e "$dst" ]; then
    backup="${dst}.pre-murmurs.bak"
    echo "  note: backing up existing $dst -> $backup"
    mv "$dst" "$backup"
  fi
  ln -s "$src" "$dst"
}

link_commands() {
  target_dir="$1"
  mkdir -p "$target_dir"
  for cmd_file in "$here"/commands/*.md; do
    safe_link "$cmd_file" "$target_dir/$(basename "$cmd_file")"
  done
}

# Universal Agent Skill discovery path (~/.agents/skills)
mkdir -p "$HOME/.agents/skills"
safe_link "$here/skills/apple-voice-memos" "$HOME/.agents/skills/apple-voice-memos"

configured=""

if [ "$want_claude" -eq 1 ]; then
  echo "==> Configuring Claude Code..."
  cfg="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"
  mkdir -p "$cfg/skills"
  safe_link "$here/skills/apple-voice-memos" "$cfg/skills/apple-voice-memos"
  link_commands "$cfg/commands"
  if [ "$with_mcp" -eq 1 ] && command -v claude >/dev/null 2>&1; then
    claude mcp remove --scope user murmurs >/dev/null 2>&1 || true
    claude mcp add --scope user murmurs -- "$murmurs_bin" mcp
  fi
  configured="$configured claude"
fi

if [ "$want_codex" -eq 1 ]; then
  echo "==> Configuring OpenAI Codex..."
  codex_home="${CODEX_HOME:-$HOME/.codex}"
  mkdir -p "$codex_home/skills"
  safe_link "$here/skills/apple-voice-memos" "$codex_home/skills/apple-voice-memos"
  link_commands "$codex_home/prompts"
  if [ "$with_mcp" -eq 1 ] && command -v codex >/dev/null 2>&1; then
    codex mcp remove murmurs >/dev/null 2>&1 || true
    codex mcp add murmurs -- "$murmurs_bin" mcp
  fi
  configured="$configured codex"
fi

if [ "$want_agy" -eq 1 ]; then
  echo "==> Configuring Google Antigravity (agy)..."
  agy_cfg="${AGY_CONFIG_DIR:-$HOME/.gemini/config}"
  mkdir -p "$agy_cfg/skills"
  safe_link "$here/skills/apple-voice-memos" "$agy_cfg/skills/apple-voice-memos"
  if [ "$with_mcp" -eq 1 ] && command -v agy >/dev/null 2>&1; then
    agy mcp remove murmurs >/dev/null 2>&1 || true
    agy mcp add murmurs -- "$murmurs_bin" mcp
  fi
  configured="$configured agy"
fi

echo ""
echo "Installed murmurs successfully ($murmurs_bin)."
if [ -n "$configured" ]; then
  echo "Configured agents:$configured"
fi
echo "Next step: grant Full Disk Access to your terminal or AI app in:"
echo "  System Settings -> Privacy & Security -> Full Disk Access"
echo "Then verify with: murmurs status"
