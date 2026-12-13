#!/usr/bin/env python3
"""
Star Citizen AI — Full WebSocket Overlay Integration
- Auto-tails Game.log and pushes updates
- Triggers voice-style alerts on critical events
- Sends personality-styled advice
- Supports multi-crew subscribers on the same stream
"""

from legacy_paths import legacy_path

import json
import os
import time
import requests
from typing import Dict, Any

OVERLAY_URL = "http://127.0.0.1:5001/update"
CONFIG_FILE = legacy_path('sc_ai_config.json')
SHARED_STATE = legacy_path('multicrew_state.json')

def load_config() -> Dict:
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE) as f:
            return json.load(f)
    return {"game_log_path": "", "personality": "crewmate"}

def push_to_overlay(log_line: str) -> Dict:
    try:
        r = requests.post(OVERLAY_URL, json={"log": log_line}, timeout=2)
        return r.json()
    except Exception as e:
        return {"error": str(e)}

def generate_advice(state: Dict, personality: str = "crewmate") -> str:
    events = state.get("events", [])
    advice = []
    if "missile_lock" in events:
        advice.append("Missile lock. Countermeasures and break line of sight.")
    if state.get("shields", {}).get("status") in ("low", "critical"):
        advice.append("Shields critical. Reallocate power to shields.")
    if state.get("fuel", {}).get("status") in ("low", "bingo"):
        advice.append("Fuel low. Plan a refuel stop.")
    if state.get("heat", {}).get("status") == "high":
        advice.append("Heat high. Ease weapons or check coolers.")
    if not advice:
        advice.append("Systems nominal.")
    text = " ".join(advice)
    # Light personality flavor
    if personality == "abathur":
        text = f"Abathur observes. {text} Sequence optimal."
    elif personality == "military":
        text = "Advise: " + text
    return text

def update_multicrew(role: str, advice: str, state: Dict):
    data = {"role": role, "advice": advice, "telemetry": state, "ts": time.time()}
    with open(SHARED_STATE, "w") as f:
        json.dump(data, f, indent=2)

def process_line(line: str, cfg: Dict):
    from sc_ai_advanced_telemetry import parse_advanced_telemetry
    state = parse_advanced_telemetry(line)
    result = push_to_overlay(line)
    advice = generate_advice(state, cfg.get("personality", "crewmate"))
    update_multicrew("pilot", advice, state)
    # Voice alert trigger (stub — actual TTS can be called here)
    critical = any(e in state.get("events", []) for e in ["missile_lock", "shields_low"]) or \
               state.get("shields", {}).get("status") == "critical"
    alert = ""
    if critical:
        alert = f"[VOICE ALERT] {advice}"
    return {"pushed": result, "advice": advice, "alert": alert, "state": state}

def tail_log(path: str, cfg: Dict):
    print(f"Tailing {path} ...")
    with open(path) as f:
        f.seek(0, 2)  # end of file
        while True:
            line = f.readline()
            if line:
                line = line.strip()
                if line:
                    info = process_line(line, cfg)
                    print(info["advice"])
                    if info["alert"]:
                        print(info["alert"])
            else:
                time.sleep(0.2)

def demo():
    cfg = load_config()
    samples = [
        "Shield face port at 12% - shields critical",
        "Missile lock tone - incoming CS missile",
        "Quantum fuel 18% - bingo",
        "Heat signature spiking - IR 450",
    ]
    print("=== Demo: processing lines into overlay + advice + multi-crew ===\n")
    for s in samples:
        info = process_line(s, cfg)
        print(f"LOG: {s}")
        print(f"ADVICE: {info['advice']}")
        if info["alert"]:
            print(info["alert"])
        print("---")
    print("\nMulti-crew state written to", SHARED_STATE)

if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "--tail":
        cfg = load_config()
        path = cfg.get("game_log_path") or "Game.log"
        if os.path.exists(path):
            tail_log(path, cfg)
        else:
            print(f"Game.log not found at {path}. Run demo instead.")
            demo()
    else:
        demo()
