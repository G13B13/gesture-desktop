#!/usr/bin/env bash
# Installs an app-grid launcher for Gesture Desktop (toggle on/off).
set -e
DIR="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
chmod +x "$DIR/gesture-toggle.sh"

APPS="$HOME/.local/share/applications"
mkdir -p "$APPS"
cat > "$APPS/gesture-desktop.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Gesture Desktop
Comment=Toggle webcam hand-gesture window control (launch again to stop)
Exec="$DIR/gesture-toggle.sh"
Icon=camera-web
Terminal=false
Categories=Utility;
DESKTOP
update-desktop-database "$APPS" 2>/dev/null || true

echo "Installed. Press Super, type 'Gesture', hit Enter to start. Launch again to stop."
echo
echo "Optional keyboard shortcut: Settings > Keyboard > View and Customize Shortcuts > Custom Shortcuts"
echo "Command to use: $DIR/gesture-toggle.sh"
