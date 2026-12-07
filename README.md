# gesture-desktop

Control your GNOME windows with hand gestures from your webcam.
Uses MediaPipe's gesture recognizer to see your hand and `ydotool` to send the keyboard shortcuts, so it works on Wayland.

## How it works

Nothing happens until you **arm** it, so normal hand movement never triggers anything:

1. Hold an **open palm** at the camera for about 0.6 seconds. You get a notification: "Armed".
2. Within 5 seconds, **hold one gesture** for about 0.4 seconds.
3. The action fires and it disarms itself.

| Gesture | Action | Shortcut sent |
|---|---|---|
| Thumbs up | Maximise / restore window | Alt+F10 |
| Thumbs down | Minimise window | Super+H |
| Pointing up | Move window to the monitor on the right | Super+Shift+Right |
| Victory (V) | Move window to the monitor on the left | Super+Shift+Left |
| Closed fist | Bring back the last window (un-minimise) | Alt+Tab |

Actions apply to the currently focused window. Edit the `GESTURES` map at the top of `gesture.py` to remap anything.

While idle it only samples about 10 frames per second to save CPU and battery.

## Requirements

- Linux with GNOME (tested on Fedora, Wayland)
- Python 3.12 (the pinned mediapipe release has no wheels for newer Pythons)
- `ydotool`
- A webcam

## Setup (Fedora)

```bash
sudo dnf install python3.12 python3.12-devel ydotool v4l-utils
```

### 1. ydotool socket

Fedora's `ydotool` service runs as root, so your user can't reach its socket by default. Override the service:

```bash
sudo systemctl edit ydotool
```

Paste this (use your own user id from `id -u` instead of 1000):

```ini
[Service]
ExecStart=
ExecStart=/usr/bin/ydotoold --socket-path=/tmp/.ydotool_socket --socket-own=1000:1000 --socket-perm=0600
```

Then:

```bash
sudo systemctl enable --now ydotool
sudo systemctl restart ydotool
echo 'export YDOTOOL_SOCKET=/tmp/.ydotool_socket' >> ~/.bashrc
export YDOTOOL_SOCKET=/tmp/.ydotool_socket
ydotool key 125:1 35:1 35:0 125:0   # should minimise the focused window
```

### 2. Python environment

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

mediapipe brings its own OpenCV, so don't install `opencv-python` separately.

### 3. Run

```bash
source .venv/bin/activate
export YDOTOOL_SOCKET=/tmp/.ydotool_socket
python gesture.py
```

The gesture model (~8 MB) downloads automatically on first run. Click the window you want to control before arming. Quit with Ctrl+C.

Options:

- `--debug` prints the detected gesture and confidence
- `--preview` shows the camera feed (useful for tuning, but the window can take focus)
- `--camera N` picks a different camera (list them with `v4l2-ctl --list-devices`)

## Launcher (start/stop without a terminal)

```bash
bash install-launcher.sh
```

This adds a "Gesture Desktop" entry to the app grid. Launching it starts the script in the background and shows a notification. Launching it again stops it. You can also bind `gesture-toggle.sh` to a custom keyboard shortcut (Settings > Keyboard > Custom Shortcuts).

Logs go to `~/.cache/gesture-desktop.log`. Extra arguments pass through, e.g. `./gesture-toggle.sh --debug`.

## Troubleshooting

- **"failed to connect socket"**: the ydotool service override above isn't applied, or `YDOTOOL_SOCKET` isn't set in this shell.
- **Notification appears but nothing happens**: the shortcut went to the wrong window. Click your target window first.
- **Shortcuts differ on your setup**: check yours with `gsettings get org.gnome.desktop.wm.keybindings toggle-maximized` (and `minimize`, `move-to-monitor-left`, `move-to-monitor-right`), then edit the keycodes in `ACTIONS`.
- **A gesture misreads**: run with `--debug`, watch the confidence, and lower `MIN_SCORE` or remap the gesture.

## Limitations

- GNOME shortcuts only. KDE and others need different keycodes.
- Moving a window left or right only works if there is a monitor in that direction.
- Un-minimise uses Alt+Tab, so it restores the most recently used window.
