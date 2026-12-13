#!/usr/bin/env python3
"""
Star Citizen AI — Final Polish
1. One-click automatic background service
2. Local keybind execution (pyautogui-ready)
3. Wake-word listener stub
"""

from legacy_paths import legacy_path

import json
import os
import subprocess
import sys
import time
from typing import Dict

CONFIG_FILE = legacy_path('sc_ai_config.json')
BINDS_FILE = legacy_path('custom_keybinds.json')
PID_FILE = legacy_path('background.pid')

def load_config() -> Dict:
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE) as f:
            return json.load(f)
    return {"game_log_path": "", "overlay_port": 5001}

# ---------------------------------------------------------------------------
# 1. One-click background service
# ---------------------------------------------------------------------------
def start_background_service() -> str:
    """One-click start of overlay + log tailer. Leaves them running."""
    cfg = load_config()
    overlay_cmd = [sys.executable, os.path.join(os.path.dirname(__file__), "sc_ai_overlay.py")]
    tail_cmd = [sys.executable, os.path.join(os.path.dirname(__file__), "sc_ai_ws_integration.py"), "--tail"]
    try:
        overlay_proc = subprocess.Popen(overlay_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1.5)
        tail_proc = subprocess.Popen(tail_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with open(PID_FILE, "w") as f:
            json.dump({"overlay": overlay_proc.pid, "tail": tail_proc.pid}, f)
        return (
            "Background service started and left running.\n"
            f"- Overlay: http://localhost:{cfg.get('overlay_port', 5001)} (PID {overlay_proc.pid})\n"
            f"- Log tailer PID: {tail_proc.pid}\n"
            "Open the overlay in a browser. It will keep updating from Game.log."
        )
    except Exception as e:
        return f"Could not start background service: {e}\nMake sure you are in the project folder."

def stop_background_service() -> str:
    if not os.path.exists(PID_FILE):
        return "No background service PID file found."
    with open(PID_FILE) as f:
        pids = json.load(f)
    for name, pid in pids.items():
        try:
            os.kill(pid, 15)
        except Exception:
            pass
    os.remove(PID_FILE)
    return "Background service stopped."

# ---------------------------------------------------------------------------
# 2. Local keybind execution (real keypresses)
# ---------------------------------------------------------------------------
def execute_keybind_local(action: str) -> str:
    """Press the mapped key for an action using pyautogui."""
    binds = {}
    if os.path.exists(BINDS_FILE):
        with open(BINDS_FILE) as f:
            binds = json.load(f)
    # Also check the main action map
    try:
        from sc_ai_actions import ACTION_MAP
        if action.lower() in ACTION_MAP:
            key = ACTION_MAP[action.lower()].get("keys", binds.get(action))
        else:
            key = binds.get(action)
    except Exception:
        key = binds.get(action)

    if not key:
        return f"No keybind mapped for '{action}'."

    # Normalize common key names for pyautogui
    key_map = {
        "middle mouse": "middle",
        "right mouse": "right",
        "left mouse": "left",
        "mouse wheel": "scroll",
    }
    py_key = key_map.get(key.lower(), key.lower())

    try:
        import pyautogui
        pyautogui.FAILSAFE = True
        pyautogui.PAUSE = 0.05
        if py_key in ("middle", "right", "left"):
            pyautogui.click(button=py_key)
        else:
            pyautogui.press(py_key)
        return f"Pressed '{key}' for '{action}'."
    except ImportError:
        return (
            f"Ready to press '{key}' for '{action}'.\n"
            "Install pyautogui: pip install pyautogui\n"
            "Then this will send real keypresses."
        )
    except Exception as e:
        return f"Key press failed: {e}"

def execute_action(command: str) -> str:
    """High-level: map a spoken/typed command to a keypress and fire it."""
    cmd = command.lower().strip()
    # Direct match first
    result = execute_keybind_local(cmd)
    if "No keybind" not in result:
        return result
    # Try partial matches from action map
    try:
        from sc_ai_actions import ACTION_MAP
        for name in ACTION_MAP:
            if name in cmd or cmd in name:
                return execute_keybind_local(name)
    except Exception:
        pass
    return f"No matching action for '{command}'."

# ---------------------------------------------------------------------------
# 3. Wake-word listener stub
# ---------------------------------------------------------------------------
WAKE_WORD_STUB = """
**Wake-Word Listener (Optional)**
Current options:
1. Web UI microphone button (already works for push-to-talk).
2. Local stub: run a small listener that watches for a hotkey or wake phrase
   and then sends the following speech-to-text result to the co-pilot.

Example local approach (requires additional packages):
- Use a wake-word library or simple hotkey (e.g. pynput)
- On trigger, record audio → Whisper or browser STT → send text to interactive co-pilot

The co-pilot already accepts typed or transcribed text, so any STT frontend can feed it.
"""

def main():
    print("=== Final Polish ===")
    print(start_background_service())
    print("\n" + execute_keybind_local("flashlight"))
    print(WAKE_WORD_STUB)
    # Clean up demo
    print(stop_background_service())

if __name__ == "__main__":
    main()
