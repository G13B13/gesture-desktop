#!/usr/bin/env bash
# Toggle Gesture Desktop: run once to start, run again to stop.
# Extra arguments are passed to gesture.py (e.g. --debug, --camera 2).
DIR="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
PIDFILE="${XDG_RUNTIME_DIR:-/tmp}/gesture-desktop.pid"
LOGFILE="$HOME/.cache/gesture-desktop.log"
export YDOTOOL_SOCKET="${YDOTOOL_SOCKET:-/tmp/.ydotool_socket}"

say() { notify-send -a "Gesture Desktop" -t 2500 "$1" 2>/dev/null || true; }

running_pid() {
    [ -f "$PIDFILE" ] || return 1
    local pid
    pid="$(cat "$PIDFILE")"
    [ -n "$pid" ] && grep -q gesture.py "/proc/$pid/cmdline" 2>/dev/null && echo "$pid"
}

if pid="$(running_pid)"; then
    kill "$pid"
    rm -f "$PIDFILE"
    say "Gesture Desktop stopped"
else
    if [ ! -x "$DIR/.venv/bin/python" ]; then
        say "Gesture Desktop: .venv not found in $DIR"
        exit 1
    fi
    mkdir -p "$(dirname "$LOGFILE")"
    setsid nohup "$DIR/.venv/bin/python" "$DIR/gesture.py" "$@" >"$LOGFILE" 2>&1 &
    echo $! > "$PIDFILE"
    sleep 2
    if kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
        say "Gesture Desktop started"
    else
        rm -f "$PIDFILE"
        say "Gesture Desktop failed to start (see $LOGFILE)"
        exit 1
    fi
fi
