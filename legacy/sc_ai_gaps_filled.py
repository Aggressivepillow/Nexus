#!/usr/bin/env python3
"""
Star Citizen AI — Remaining Gaps Filled
1. Enhanced live telemetry parser
2. CLI voice input stub + instructions
3. Multi-crew shared session framework
4. Simple overlay implementation notes + starter
5. Full persistent keybind integration
"""

from legacy_paths import legacy_path

import json
import os
import re
from typing import Dict, Any

BINDS_FILE = legacy_path('custom_keybinds.json')
SHARED_STATE = legacy_path('multicrew_state.json')
KB_PATH = legacy_path('sc_absolute_complete_kb.json')

# ---------------------------------------------------------------------------
# 1. Enhanced live telemetry
# ---------------------------------------------------------------------------
def parse_enhanced_telemetry(log_text: str) -> Dict[str, Any]:
    text = log_text.lower()
    state = {
        "shield_status": "nominal",
        "power_focus": None,
        "heat": "normal",
        "fuel_status": "ok",
        "missile_lock": False,
        "quantum": False,
        "events": [],
    }
    if any(k in text for k in ["shield low", "shields critical", "shield down", "shield face"]):
        state["shield_status"] = "low"
        state["events"].append("shields_low")
    if "missile" in text and any(k in text for k in ["lock", "incoming", "tone"]):
        state["missile_lock"] = True
        state["events"].append("missile_lock")
    if any(k in text for k in ["overheat", "heat high", "thermal"]):
        state["heat"] = "high"
        state["events"].append("heat_warning")
    if any(k in text for k in ["fuel low", "bingo", "quantum fuel"]):
        state["fuel_status"] = "low"
        state["events"].append("fuel_low")
    if any(k in text for k in ["quantum", "qt spool", "jump"]):
        state["quantum"] = True
        state["events"].append("quantum")
    if "power to weapons" in text or "weapons power" in text:
        state["power_focus"] = "weapons"
    elif "power to shields" in text:
        state["power_focus"] = "shields"
    return state

def telemetry_report(state: Dict) -> str:
    lines = ["**Live Telemetry Report**"]
    lines.append(f"- Shields: {state['shield_status']}")
    lines.append(f"- Heat: {state['heat']}")
    lines.append(f"- Fuel: {state['fuel_status']}")
    lines.append(f"- Missile lock: {state['missile_lock']}")
    lines.append(f"- Quantum: {state['quantum']}")
    if state["power_focus"]:
        lines.append(f"- Power focus: {state['power_focus']}")
    if state["events"]:
        lines.append("Events: " + ", ".join(state["events"]))
    return "\n".join(lines)

# ---------------------------------------------------------------------------
# 2. CLI voice input
# ---------------------------------------------------------------------------
CLI_VOICE = """
**CLI Voice Input Options**
1. Web UI (recommended): already has browser speech recognition.
2. External STT: use Whisper, Vosk, or Google STT and pipe text into the interactive script.
3. Local stub: run `python3 sc_ai_interactive.py` and type; for voice, use the web UI.
Future: direct Whisper integration can be added if a local model is available.
"""

# ---------------------------------------------------------------------------
# 3. Multi-crew shared session
# ---------------------------------------------------------------------------
def update_shared_state(role: str, message: str, state: Dict = None):
    data = {"role": role, "message": message, "telemetry": state or {}}
    with open(SHARED_STATE, "w") as f:
        json.dump(data, f, indent=2)
    return f"Shared state updated for {role}."

def read_shared_state() -> str:
    if not os.path.exists(SHARED_STATE):
        return "No shared multi-crew state yet."
    with open(SHARED_STATE) as f:
        data = json.load(f)
    return f"**Multi-Crew State**\nRole: {data.get('role')}\nMessage: {data.get('message')}\nTelemetry: {data.get('telemetry')}"

# ---------------------------------------------------------------------------
# 4. Overlay starter
# ---------------------------------------------------------------------------
OVERLAY_STARTER = """
**Simple Overlay**
A minimal overlay can be built with:
- A small always-on-top Tkinter or web window
- Polling the real-time parser or shared state file
- Displaying: missile lock warning, shield status, last advice

Starter concept:
- Read multicrew_state.json or latest telemetry
- Show a dark transparent window with current alert
Run the web UI and keep it on a second monitor as a practical overlay for now.
"""

# ---------------------------------------------------------------------------
# 5. Persistent keybinds (full integration)
# ---------------------------------------------------------------------------
def load_binds() -> Dict:
    if os.path.exists(BINDS_FILE):
        with open(BINDS_FILE) as f:
            return json.load(f)
    return {
        "landing_gear": "n",
        "flashlight": "f",
        "missile_lock": "middle mouse",
        "lights": "l",
        "quantum": "b",
        "countermeasures": "h",
    }

def save_binds(binds: Dict):
    with open(BINDS_FILE, "w") as f:
        json.dump(binds, f, indent=2)

def set_bind(action: str, key: str) -> str:
    binds = load_binds()
    binds[action] = key
    save_binds(binds)
    return f"Persistent bind saved: {action} → {key}"

def get_bind(action: str) -> str:
    return load_binds().get(action, "unmapped")

def list_binds() -> str:
    binds = load_binds()
    return "**Persistent Keybinds**\n" + "\n".join(f"- {k}: {v}" for k, v in binds.items())

def main():
    sample_log = "shields low missile lock heat high fuel low quantum spooling"
    state = parse_enhanced_telemetry(sample_log)
    print(telemetry_report(state))
    print("\n" + "="*50)
    print(CLI_VOICE)
    print("\n" + "="*50)
    print(update_shared_state("pilot", "Shields low, breaking right", state))
    print(read_shared_state())
    print("\n" + "="*50)
    print(OVERLAY_STARTER)
    print("\n" + "="*50)
    print(set_bind("flashlight", "f"))
    print(list_binds())

if __name__ == "__main__":
    main()
