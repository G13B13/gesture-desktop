#!/usr/bin/env python3
"""Gesture Desktop v2: webcam hand gestures -> GNOME window actions via ydotool.

How it works:
  1. Hold an OPEN PALM at the camera for ~0.6s  -> "armed" (you get a notification)
  2. Within 5 seconds, HOLD one gesture for ~0.4s:
       thumbs up    -> maximise / restore focused window
       thumbs down  -> minimise focused window
       pointing up  -> move focused window to the monitor on the RIGHT
       victory (V)  -> move focused window to the monitor on the LEFT
       closed fist  -> bring back (un-minimise) the last window (Alt+Tab)
  3. It disarms itself after each action, so random hand movement does nothing.

Change the GESTURES map below to remap anything.
Quit with Ctrl+C (or q in the preview window).
"""
import argparse
import shutil
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import cv2
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

# ---------------- CONFIG ----------------
MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/gesture_recognizer/"
    "gesture_recognizer/float16/latest/gesture_recognizer.task"
)
MODEL_PATH = Path(__file__).with_name("gesture_recognizer.task")

# Gesture names the model knows: Open_Palm, Closed_Fist, Thumb_Up, Thumb_Down,
# Pointing_Up, Victory, ILoveYou
GESTURES = {
    "Thumb_Up": "maximize",
    "Thumb_Down": "minimize",
    "Pointing_Up": "right",
    "Victory": "left",
    "Closed_Fist": "restore",
}

ARM_HOLD = 0.6         # seconds of open palm needed to arm
ARM_WINDOW = 5.0       # seconds you have to do a gesture once armed
HOLD = 0.4             # seconds to hold the action gesture
HOLD_GRACE = 0.25      # tolerate brief dropouts while holding
LOCKOUT = 1.5          # seconds after an action before you can re-arm
IDLE_INTERVAL = 0.1    # when not armed, only process ~10 frames/sec (saves CPU)
MIN_SCORE = 0.55       # gesture confidence threshold
# ----------------------------------------

# Linux keycodes for ydotool (GNOME default shortcuts)
ACTIONS = {
    "right":    ("Window -> right monitor", ["125:1", "42:1", "106:1", "106:0", "42:0", "125:0"]),  # Super+Shift+Right
    "left":     ("Window -> left monitor",  ["125:1", "42:1", "105:1", "105:0", "42:0", "125:0"]),  # Super+Shift+Left
    "minimize": ("Minimise",                ["125:1", "35:1", "35:0", "125:0"]),                    # Super+H
    "maximize": ("Maximise / restore",      ["56:1", "68:1", "68:0", "56:0"]),                      # Alt+F10
    "restore":  ("Bring window back",       ["56:1", "15:1", "15:0", "56:0"]),                      # Alt+Tab
}


def _stop(signum, frame):
    # Lets the launcher stop us cleanly (camera released) via SIGTERM
    raise KeyboardInterrupt


def notify(msg):
    print(f"[gesture] {msg}")
    try:
        subprocess.Popen(
            ["notify-send", "-a", "Gesture Desktop", "-t", "1500", msg],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    except FileNotFoundError:
        pass


def run_action(name):
    label, keys = ACTIONS[name]
    notify(label)
    try:
        subprocess.run(["ydotool", "key", *keys], check=True, timeout=3)
    except (subprocess.SubprocessError, FileNotFoundError) as e:
        print("[gesture] ydotool error:", e)


def ensure_model():
    if MODEL_PATH.exists():
        return
    print("Downloading gesture model (one time, ~8 MB)...")
    urllib.request.urlretrieve(MODEL_URL, MODEL_PATH)


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--camera", type=int, default=0, help="camera index")
    p.add_argument("--preview", action="store_true", help="show camera window (steals focus, for tuning only)")
    p.add_argument("--debug", action="store_true", help="print detected gestures")
    return p.parse_args()


def main():
    args = parse_args()
    signal.signal(signal.SIGTERM, _stop)

    if not shutil.which("ydotool"):
        sys.exit("ydotool not found. Run: sudo dnf install ydotool")
    ensure_model()

    cap = cv2.VideoCapture(args.camera)
    if not cap.isOpened():
        sys.exit(f"Could not open camera {args.camera}. Check: v4l2-ctl --list-devices")
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

    options = vision.GestureRecognizerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=str(MODEL_PATH)),
        running_mode=vision.RunningMode.VIDEO,
        num_hands=1,
        min_hand_detection_confidence=0.5,
        min_hand_presence_confidence=0.5,
        min_tracking_confidence=0.5,
    )

    armed_until = 0.0
    lockout_until = 0.0
    palm_since = palm_last = None
    held_name = held_since = held_last = None
    last_ts = 0
    last_proc = 0.0
    last_dbg = 0.0

    print("Gesture Desktop running. Open palm to arm. Ctrl+C to quit.")

    with vision.GestureRecognizer.create_from_options(options) as rec:
        try:
            while True:
                if not cap.grab():
                    print("Camera read failed.")
                    break
                now = time.monotonic()
                armed = now < armed_until

                # Idle: skip most frames to save CPU/battery
                if not armed and now - last_proc < IDLE_INTERVAL:
                    continue
                ok, frame = cap.retrieve()
                if not ok:
                    break
                last_proc = now

                frame = cv2.flip(frame, 1)  # mirror so your right = screen right
                h, w = frame.shape[:2]
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                ts = max(int(now * 1000), last_ts + 1)
                last_ts = ts
                res = rec.recognize_for_video(
                    mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), ts
                )

                name, score, lm = None, 0.0, None
                if res.gestures and res.hand_landmarks:
                    top = res.gestures[0][0]
                    name, score = top.category_name, top.score
                    lm = res.hand_landmarks[0]
                    if score < MIN_SCORE:
                        name = None

                if args.debug and now - last_dbg > 0.5:
                    last_dbg = now
                    print(f"gesture={name} score={score:.2f} {'ARMED' if armed else ''}")

                action = None

                if now < lockout_until:
                    palm_since = held_name = None

                elif not armed:
                    held_name = None
                    if name == "Open_Palm":
                        if palm_since is None:
                            palm_since = now
                        palm_last = now
                        if now - palm_since >= ARM_HOLD:
                            armed_until = now + ARM_WINDOW
                            palm_since = None
                            notify("Armed: thumb, point, V or fist")
                    elif palm_since is not None and now - palm_last > 0.3:
                        palm_since = None

                else:  # armed
                    palm_since = None
                    if name in GESTURES:
                        if name == held_name:
                            held_last = now
                            if now - held_since >= HOLD:
                                action = GESTURES[name]
                        else:
                            held_name, held_since, held_last = name, now, now
                    elif held_name is not None and now - held_last > HOLD_GRACE:
                        held_name = None

                    if action:
                        run_action(action)
                        armed_until = 0.0
                        lockout_until = now + LOCKOUT
                        held_name = None

                if args.preview:
                    state = "ARMED" if now < armed_until else "idle"
                    cv2.putText(frame, f"{state} | {name or '-'}", (10, 30),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
                    if lm:
                        cv2.circle(frame, (int(lm[0].x * w), int(lm[0].y * h)), 8, (0, 255, 255), -1)
                    cv2.imshow("Gesture Desktop", frame)
                    if cv2.waitKey(1) & 0xFF == ord("q"):
                        break

        except KeyboardInterrupt:
            print("\nBye.")
        finally:
            cap.release()
            if args.preview:
                cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
