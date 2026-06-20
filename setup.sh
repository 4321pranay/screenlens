#!/usr/bin/env bash
set -e

DIR="$(cd "$(dirname "$0")" && pwd)"

echo "╭──────────────────────────────────╮"
echo "│   ScreenLens — Installer         │"
echo "╰──────────────────────────────────╯"
echo

# ── Python check ─────────────────────────────────────────────────────────────
if ! command -v python3 &>/dev/null; then
    echo "✗  python3 not found. Install it first."
    exit 1
fi

PY_VER=$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
echo "  Python $PY_VER"

# ── venv ─────────────────────────────────────────────────────────────────────
VENV="$DIR/.venv"
if [ ! -d "$VENV" ]; then
    echo "  Creating virtual environment…"
    python3 -m venv "$VENV"
fi
source "$VENV/bin/activate"

echo "  Installing dependencies…"
pip install -q --upgrade pip
pip install -q -r "$DIR/requirements.txt"

# ── launcher script ──────────────────────────────────────────────────────────
BIN_DIR="$HOME/.local/bin"
mkdir -p "$BIN_DIR"

cat > "$BIN_DIR/screenlens" << LAUNCHER
#!/usr/bin/env bash
source "$VENV/bin/activate"
export PYTHONPATH="$DIR:\$PYTHONPATH"
exec python3 -m screenlens.main "\$@"
LAUNCHER
chmod +x "$BIN_DIR/screenlens"

# ── desktop file (for app menus) ─────────────────────────────────────────────
DESKTOP_DIR="$HOME/.local/share/applications"
mkdir -p "$DESKTOP_DIR"

cat > "$DESKTOP_DIR/screenlens.desktop" << DESKTOP
[Desktop Entry]
Name=ScreenLens
Comment=Screenshot to AI analysis
Exec=$BIN_DIR/screenlens --tray
Terminal=false
Type=Application
Categories=Utility;Graphics;
StartupNotify=false
DESKTOP

# ── XFCE keyboard shortcut ───────────────────────────────────────────────────
HOTKEY="<Super><Shift>a"

if command -v xfconf-query &>/dev/null; then
    echo
    read -rp "  Register hotkey Super+Shift+A for capture? [Y/n] " answer
    answer="${answer:-Y}"
    if [[ "$answer" =~ ^[Yy] ]]; then
        xfconf-query -c xfce4-keyboard-shortcuts \
            -p "/commands/custom/${HOTKEY}" \
            -n -t string -s "$BIN_DIR/screenlens" 2>/dev/null \
        && echo "  ✓  Hotkey Super+Shift+A registered" \
        || echo "  ⚠  Could not register hotkey (set it manually in Settings → Keyboard)"
    fi
else
    echo "  ⚠  xfconf-query not found — set the hotkey manually:"
    echo "     Settings Manager → Keyboard → Application Shortcuts → Add"
    echo "     Command: $BIN_DIR/screenlens"
fi

# ── autostart (optional) ────────────────────────────────────────────────────
AUTOSTART_DIR="$HOME/.config/autostart"
mkdir -p "$AUTOSTART_DIR"

read -rp "  Start ScreenLens tray on login? [y/N] " auto_answer
auto_answer="${auto_answer:-N}"
if [[ "$auto_answer" =~ ^[Yy] ]]; then
    cp "$DESKTOP_DIR/screenlens.desktop" "$AUTOSTART_DIR/screenlens.desktop"
    echo "  ✓  Added to autostart"
fi

echo
echo "  ╭────────────────────────────────────────╮"
echo "  │  ✓  ScreenLens installed               │"
echo "  ╰────────────────────────────────────────╯"
echo
echo "  Usage:"
echo "    Super+Shift+A             Capture a region (hotkey)"
echo "    screenlens                Capture → Analyze (one-shot)"
echo "    screenlens --tray         Run in system tray"
echo "    screenlens --history      Browse past captures"
echo "    screenlens --set-provider Pick default AI provider"
echo
echo "  Configure API keys:"
echo "    ~/.config/screenlens/config.json"
echo
echo "  Change hotkey later:"
echo "    XFCE Settings → Keyboard → Application Shortcuts"
echo
