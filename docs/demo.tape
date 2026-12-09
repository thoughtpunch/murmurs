# Reproducible 100% synthetic terminal demo tape for VHS (https://github.com/charmbracelet/vhs)
# Never reads real user Voice Memos or local agent config directories.
# Run:
#   DEMO_ROOT=$(mktemp -d)
#   python3 scripts/build_demo_library.py "$DEMO_ROOT"
#   HOME="$DEMO_ROOT/home" CLAUDE_CONFIG_DIR="$DEMO_ROOT/claude" CODEX_HOME="$DEMO_ROOT/codex" AGY_CONFIG_DIR="$DEMO_ROOT/agy" \
#     DEMO_LIB="$DEMO_ROOT/Recordings" DEMO_CACHE="$DEMO_ROOT/cache" vhs docs/demo.tape

Output assets/demo.gif
Set Shell "bash"
Set FontSize 16
Set Width 960
Set Height 540
Set Padding 16
Set Theme "Catppuccin Mocha"

Hide
Type 'export PS1="$ "'
Enter
Type 'mkdir -p "$HOME" "$CLAUDE_CONFIG_DIR" "$CODEX_HOME" "$AGY_CONFIG_DIR"'
Enter
Type 'clear'
Enter
Show

Sleep 500ms
Type 'murmurs --library "$DEMO_LIB" --cache "$DEMO_CACHE" status'
Enter
Sleep 1500ms

Type 'murmurs --library "$DEMO_LIB" --cache "$DEMO_CACHE" search "architecture"'
Enter
Sleep 1800ms

Type 'murmurs --library "$DEMO_LIB" --cache "$DEMO_CACHE" show "Q3 Architecture Notes" --format srt'
Enter
Sleep 2500ms
