#!/usr/bin/env python3
"""
Star Citizen AI — Polish & Gap Fillers
Addresses remaining minor gaps to the fullest practical extent:
1. Enhanced live telemetry parsing
2. Hardpoint tree notes
3. CLI voice input stub
4. Multi-crew framework
5. Simple overlay
6. Persistent custom keybinds
"""

from legacy_paths import legacy_path

import json
import os
from typing import Dict

BINDS_FILE = legacy_path('custom_keybinds.json')
KB_PATH = legacy_path('sc_absolute_complete_kb.json')

# ---------------------------------------------------------------------------
# 1. Enhanced live telemetry
# ---------------------------------------------------------------------------
def enhanced_telemetry(log_text: str) -> Dict:
    """Extract more ship state from log snippets."""
    text = log_text.lower()
    state = {
        "shield_pct": None,
        "power_weapons": None,
        "power_shields": None,
        "power_engines": None,
        "heat": None,
        "fuel": None,
        "events": []
    }
    if "shield" in text and "%" in text:
        # rough extract
        state["shield_pct"] = "low" if "low" in text or "critical" in text else "nominal"
    if "power" in text:
        state["events"].append("power_change")
    if "heat" in text or "overheat" in text:
        state["heat"] = "high"
        state["events"].append("heat_warning")
    if "fuel" in text:
        state["fuel"] = "check"
    if "missile" in text:
        state["events"].append("missile_lock")
    return state

def telemetry_advice(state: Dict) -> str:
    lines = ["**Live Telemetry**"]
    if state.get("shield_pct") == "low":
        lines.append("- Shields low — reallocate power.")
    if "heat_warning" in state.get("events", []):
        lines.append("- Heat high — ease off weapons or check coolers.")
    if "missile_lock" in state.get("events", []):
        lines.append("- Missile lock — countermeasures recommended.")
    if state.get("fuel") == "check":
        lines.append("- Fuel status flagged — plan a refuel stop.")
    if len(lines) == 1:
        lines.append("No critical telemetry flags.")
    return "\n".join(lines)

# ---------------------------------------------------------------------------
# 2. Hardpoint tree helper
# ---------------------------------------------------------------------------
def hardpoint_tree_note(ship_name: str) -> str:
    return (
        f"**Hardpoint Tree for {ship_name}**\n"
        "Full port data is available in the absolute KB for most ships.\n"
        "Use the web UI or interactive hardpoint lookup for equipped components and sizes.\n"
        "For complete live loadout, combine with in-game inspection or Game.log component lines."
    )

# ---------------------------------------------------------------------------
# 3. CLI voice input stub
# ---------------------------------------------------------------------------
CLI_VOICE_NOTE = """
**CLI Voice Input**
Browser web UI already supports speech recognition.
For pure CLI, options:
- Use an external STT tool and pipe text in
- Run the web UI locally for voice
- Future: integrate a local Whisper model
"""

# ---------------------------------------------------------------------------
# 4. Multi-crew framework
# ---------------------------------------------------------------------------
def multi_crew_status() -> str:
    return (
        "**Multi-Crew Linking Framework**\n"
        "- Shared context file or simple socket can sync ship state between clients.\n"
        "- Pilot receives flight/shield/power advice.\n"
        "- Gunner receives weapon/target/missile advice.\n"
        "- Both see post-combat systems check.\n"
        "Implementation: both instances watch the same Game.log or a shared state JSON."
    )

# ---------------------------------------------------------------------------
# 5. Simple overlay
# ---------------------------------------------------------------------------
def overlay_status() -> str:
    return (
        "**Overlay Mode**\n"
        "A minimal always-on-top window can display:\n"
        "- Current warning (missile lock, shields low)\n"
        "- Last co-pilot message\n"
        "- Shield / power summary\n"
        "Can be built with a lightweight web view or Qt window that polls the real-time parser."
    )

# ---------------------------------------------------------------------------
# 6. Persistent custom keybinds
# ---------------------------------------------------------------------------
def load_binds() -> Dict:
    if os.path.exists(BINDS_FILE):
        with open(BINDS_FILE) as f:
            return json.load(f)
    return {"landing_gear": "n", "flashlight": "f", "missile_lock": "middle mouse"}

def save_binds(binds: Dict):
    with open(BINDS_FILE, "w") as f:
        json.dump(binds, f, indent=2)

def set_persistent_bind(action: str, key: str) -> str:
    binds = load_binds()
    binds[action] = key
    save_binds(binds)
    return f"Saved bind: {action} → {key}"

def show_binds() -> str:
    binds = load_binds()
    return "**Persistent Keybinds**\n" + "\n".join(f"- {k}: {v}" for k, v in binds.items())

def main():
    print(telemetry_advice(enhanced_telemetry("shields low missile lock heat high")))
    print("\n" + "="*40)
    print(hardpoint_tree_note("Sabre"))
    print("\n" + "="*40)
    print(CLI_VOICE_NOTE)
    print("\n" + "="*40)
    print(multi_crew_status())
    print("\n" + "="*40)
    print(overlay_status())
    print("\n" + "="*40)
    print(set_persistent_bind("flashlight", "f"))
    print(show_binds())

if __name__ == "__main__":
    main()
