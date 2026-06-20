# ScreenLens

Screenshot-to-AI for Linux desktops. Draw a rectangle on your screen, send it to any AI provider, and see the response in a translucent overlay. Every query and response is stored locally.

```
Hotkey → Draw rectangle → Pick provider → AI analyzes → Overlay shows result → Esc to close
```

## Demo

![ScreenLens demo](docs/demo.gif)

## Note
Only tested on arch-linux/xfce with local models

## Quick start

1. **Install** — clone the repo and run the installer:
   ```bash
   git clone <repo-url> screenlens
   cd screenlens
   bash setup.sh
   ```
   This creates a virtualenv, installs dependencies, and adds a `screenlens` launcher to `~/.local/bin/`. When prompted, accept the `Super+Shift+A` hotkey.

2. **Add an API key** — run `screenlens --config` to print the config path, then edit `~/.config/screenlens/config.json` and fill in the `api_key` (and `model`) for at least one provider. For a fully local setup, point `ollama` at a running [Ollama](https://ollama.com) instance instead.

3. **Pick a default provider** (optional) — `screenlens --set-provider` to skip the picker dialog on every capture.

4. **Capture** — press `Super+Shift+A` (or run `screenlens`), draw a rectangle, and the result appears in a translucent overlay. Press `Esc` to dismiss.

5. **Review** — `screenlens --history` to browse past captures, responses, and copy/delete entries.

## Features

- **Multiple AI providers** — OpenAI, Anthropic, Google Gemini, Ollama (local)
- **Local history** — every capture, prompt, and response stored in SQLite
- **History browser** — thumbnails, responses, copy/delete
- **System tray mode** — persistent background app with click-to-capture
- **Privacy-first** — nothing leaves your machine unless you choose a cloud provider

## Install

```bash
git clone <repo-url> screenlens
cd screenlens
bash setup.sh
```

This creates a virtual environment, installs PyQt5, and puts a `screenlens` launcher in `~/.local/bin/`.

### Desktop environment

ScreenLens runs on **any X11 desktop** — GNOME, KDE, XFCE, Cinnamon, MATE, i3, and others. Capture, the selector, the overlay, and the tray are all pure PyQt5 with no desktop-specific dependencies.

The only XFCE-specific piece is the installer's optional hotkey auto-registration via `xfconf-query`. On other desktops you bind the hotkey manually (see [Bind a hotkey](#bind-a-hotkey)), and the `xfconf` package below is not needed.

On Wayland, `grabWindow` may return a black image regardless of desktop — see [X11 / Wayland](#x11--wayland) for a fallback.

### System dependencies

On Debian/Ubuntu:

```bash
sudo apt install python3-venv python3-dev libxcb-xinerama0
# XFCE only, for hotkey auto-registration:
sudo apt install xfconf
```

On Fedora:

```bash
sudo dnf install python3-devel
# XFCE only, for hotkey auto-registration:
sudo dnf install xfconf
```

On Arch:

```bash
sudo pacman -S python
# XFCE only, for hotkey auto-registration:
sudo pacman -S xfconf
```

## Configure

Edit `~/.config/screenlens/config.json` (created on first run):

```json
{
  "default_provider": null,
  "prompt": "What is shown in this screenshot? Explain clearly and concisely.",
  "providers": {
    "openai": {
      "api_key": "sk-...",
      "model": "gpt-4o",
      "base_url": "https://api.openai.com/v1"
    },
    "anthropic": {
      "api_key": "sk-ant-...",
      "model": "claude-sonnet-4-20250514"
    },
    "gemini": {
      "api_key": "AI...",
      "model": "gemini-2.0-flash"
    },
    "ollama": {
      "base_url": "http://localhost:11434",
      "model": "llava"
    }
  }
}
```

Set `default_provider` to skip the picker dialog (e.g. `"ollama"`).

## Usage

### One-shot capture

```bash
screenlens
```

Draws the selector immediately. After analysis, shows the result and exits.

### System tray

```bash
screenlens --tray
```

Sits in your system tray. Left-click to capture, right-click for menu.

### History

```bash
screenlens --history
```

Browse all past captures with thumbnails, AI responses, and copy/delete.

### Print config path

```bash
screenlens --config
```

Prints the location of `config.json` so you can open it to edit API keys.

### Bind a hotkey

The installer offers to register `Super+Shift+A` automatically via `xfconf-query`. To change it later:

**XFCE:**
Settings Manager → Keyboard → Application Shortcuts → Add
- Command: `screenlens`
- Then press your desired key combination

**i3:**
```
bindsym $mod+Shift+a exec screenlens
```

**GNOME:**
Settings → Keyboard → Custom Shortcuts → Add

**KDE:**
System Settings → Shortcuts → Custom Shortcuts


## Data locations

| What | Where |
|---|---|
| Config | `~/.config/screenlens/config.json` |
| Database | `~/.local/share/screenlens/history.db` |
| Screenshots | `~/.local/share/screenlens/captures/` |

## X11 / Wayland

On X11 (the default for XFCE, and available on GNOME/KDE/most desktops), the rectangle selector works without issues. If you're on a Wayland session and screen capture returns a black image, you can use `grim` + `slurp` as a fallback:

```bash
grim -g "$(slurp)" /tmp/screenlens_capture.png
```

## License

MIT
