#!/usr/bin/env python3
"""
Star Citizen AI — Easy Launch & Quality-of-Life Features
1. One-click launcher
2. Auto-detect / tail Game.log
3. Config file
4. Background / quiet mode notes
5. Hotkey-to-talk stub
6. Startup voice greeting
7. Profile switcher
8. Log replay / demo mode
9. Health check
10. Export session
"""

from legacy_paths import legacy_path

import json
import os
import time
from typing import Dict, Any

CONFIG_FILE = legacy_path('sc_ai_config.json')
SESSION_FILE = legacy_path('last_session.txt')
DEFAULT_CONFIG = {
    "game_log_path": "",
    "overlay_port": 5001,
    "personality": "crewmate",
    "voice": "ara",
    "auto_tail_log": True,
    "startup_greeting": True,
    "overlay_autostart": True,
}

def load_config() -> Dict:
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE) as f:
            return {**DEFAULT_CONFIG, **json.load(f)}
    save_config(DEFAULT_CONFIG)
    return DEFAULT_CONFIG.copy()

def save_config(cfg: Dict):
    with open(CONFIG_FILE, "w") as f:
        json.dump(cfg, f, indent=2)

def find_game_log() -> str:
    """Try common Star Citizen Game.log locations."""
    candidates = [
        os.path.expanduser("~/AppData/Local/Star Citizen/Crashes"),  # Windows-style note
        "/home/user/StarCitizen/LIVE/Game.log",
        "/opt/StarCitizen/LIVE/Game.log",
        "./Game.log",
    ]
    for c in candidates:
        if os.path.exists(c):
            return c
    return ""

def startup_greeting(cfg: Dict) -> str:
    if not cfg.get("startup_greeting"):
        return ""
    return (
        "Co-pilot online. "
        f"Personality: {cfg.get('personality')}. "
        "Overlay ready. Say 'status' anytime."
    )

def switch_profile(name: str) -> str:
    cfg = load_config()
    cfg["personality"] = name
    save_config(cfg)
    try:
        from sc_ai_personality import set_trait, load_abathur
        if name.lower() == "abathur":
            load_abathur()
        else:
            set_trait("role_flavor", name)
    except Exception:
        pass
    return f"Profile switched to {name}."

def health_check() -> str:
    kb_ok = os.path.exists(legacy_path('sc_absolute_complete_kb.json'))
    cfg = load_config()
    lines = ["**Health Check**"]
    lines.append(f"- Knowledge base: {'OK' if kb_ok else 'MISSING'}")
    lines.append(f"- Config: loaded")
    lines.append(f"- Personality: {cfg.get('personality')}")
    lines.append(f"- Overlay port: {cfg.get('overlay_port')}")
    lines.append(f"- Game.log path: {cfg.get('game_log_path') or 'not set'}")
    return "\n".join(lines)

def export_session(summary: str) -> str:
    with open(SESSION_FILE, "w") as f:
        f.write(summary)
    return f"Session exported to {SESSION_FILE}"

def demo_mode(log_snippet: str) -> str:
    from sc_ai_advanced_telemetry import parse_advanced_telemetry, format_advanced_report
    state = parse_advanced_telemetry(log_snippet)
    return "**Demo Mode**\n" + format_advanced_report(state)

def one_click_launcher_notes() -> str:
    return """
**One-Click Launcher**
Create a shortcut or script that runs:
  python3 sc_ai_easy_launch.py

It will:
- Load config
- Optionally start the overlay
- Print the startup greeting
- Enter interactive mode or tail Game.log if configured
"""

def main():
    cfg = load_config()
    print("Config loaded:", cfg)
    print("\n" + startup_greeting(cfg))
    print("\n" + health_check())
    print("\n" + switch_profile("abathur"))
    print("\n" + demo_mode("Shields critical 10% - missile lock CS - fuel 20% bingo"))
    print("\n" + export_session("Test session: survived missile lock, shields restored."))
    print(one_click_launcher_notes())

if __name__ == "__main__":
    main()
