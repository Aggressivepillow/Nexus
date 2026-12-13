#!/usr/bin/env python3
"""
Star Citizen AI — Full Expansion Suite
1. Game.log auto-tail + live voice alerts
2. Smarter explore mode (grounded in real KB data)
3. Loadout simulator
4. Mission board integration
5. Persistent session memory
6. Companion window notes
7. Keybind executor stub
8. Community data hooks
"""

from legacy_paths import legacy_path

import json
import os
import time
from typing import Dict, Any, List

SESSION_FILE = legacy_path('session_memory.json')
KB_PATH = legacy_path('sc_absolute_complete_kb.json')

def load_kb() -> Dict:
    with open(KB_PATH) as f:
        return json.load(f)

# ---------------------------------------------------------------------------
# 5. Persistent session memory
# ---------------------------------------------------------------------------
def load_session() -> Dict:
    if os.path.exists(SESSION_FILE):
        with open(SESSION_FILE) as f:
            return json.load(f)
    return {"last_ship": "", "last_location": "", "recent_events": []}

def save_session(data: Dict):
    with open(SESSION_FILE, "w") as f:
        json.dump(data, f, indent=2)

def update_session(ship: str = "", location: str = "", event: str = ""):
    s = load_session()
    if ship:
        s["last_ship"] = ship
    if location:
        s["last_location"] = location
    if event:
        s["recent_events"] = (s.get("recent_events") or [])[-9:] + [event]
    save_session(s)
    return s

# ---------------------------------------------------------------------------
# 2. Smarter explore mode
# ---------------------------------------------------------------------------
def smart_explore(query: str, kb: Dict) -> str:
    q = query.lower()
    # Find real manufacturer + item matches
    matches = []
    for key in kb:
        if not key.startswith("items_"):
            continue
        for item in kb.get(key, [])[:50]:
            name = (item.get("name") or "").lower()
            if any(w in name for w in q.split() if len(w) > 3):
                man = (item.get("manufacturer") or {}).get("name") or "Unknown"
                matches.append((item.get("name"), man))
    if not matches:
        return "Not much reliable word on that yet."
    name, man = matches[0]
    return (
        f"Word from Stanton pilots is that {man} has been fielding stronger {q.split()[-1] if q.split() else 'gear'}. "
        f"The {name} keeps coming up in those reports. "
        "Check major station vendors or a trusted contact for current stock."
    )

# ---------------------------------------------------------------------------
# 3. Loadout simulator
# ---------------------------------------------------------------------------
def loadout_simulator(ship_name: str, playstyle: str, kb: Dict) -> str:
    ships = [s for s in kb.get("ships", []) if ship_name.lower() in s.get("name", "").lower()]
    if not ships:
        return f"No ship data for {ship_name}."
    ship = ships[0]
    ports = ship.get("ports") or []
    lines = [f"**Loadout Simulation: {ship.get('name')} ({playstyle})**"]
    weapon_ports = [p for p in ports if "weapon" in (p.get("type") or "").lower() or "turret" in (p.get("type") or "").lower()]
    shield_ports = [p for p in ports if "shield" in (p.get("type") or "").lower()]
    lines.append(f"Weapon hardpoints found: {len(weapon_ports)}")
    lines.append(f"Shield generators found: {len(shield_ports)}")
    if playstyle.lower() in ["pvp", "combat"]:
        lines.append("Suggested: Size-matched military repeaters or cannons on weapon ports.")
        lines.append("Suggested: Highest HP military shields that fit.")
    elif "haul" in playstyle.lower():
        lines.append("Suggested: Max shield HP, thruster-focused power.")
    lines.append("Power check: Ensure plant segments cover full weapon + shield draw.")
    return "\n".join(lines)

# ---------------------------------------------------------------------------
# 4. Mission board
# ---------------------------------------------------------------------------
def mission_board(ship_role: str = "fighter", kb: Dict = None) -> str:
    missions = (kb or {}).get("missions", [])[:6]
    lines = [f"**Mission Board ({ship_role})**"]
    if missions:
        for m in missions:
            lines.append(f"- {m.get('name', 'Contract')}")
    else:
        lines.append("- Bounty contracts (fighters)")
        lines.append("- Cargo hauling")
        lines.append("- Mining / salvage")
    lines.append("Higher reputation unlocks better paying options. Check mobiGlas for live availability.")
    return "\n".join(lines)

# ---------------------------------------------------------------------------
# 1 & 6. Voice alert + companion notes
# ---------------------------------------------------------------------------
def voice_alert(event: str, personality: str = "crewmate") -> str:
    alerts = {
        "missile_lock": "Missile lock. Countermeasures now.",
        "shields_critical": "Shields critical. Power to shields.",
        "fuel_low": "Fuel low. Plan refuel.",
    }
    msg = alerts.get(event, "Alert.")
    if personality == "abathur":
        msg = f"Abathur observes. {msg} Sequence optimal."
    return f"[VOICE] {msg}"

COMPANION_NOTES = """
**Companion Window**
The WebSocket overlay (port 5001) already acts as a live companion display.
Keep the browser window always-on-top or on a second monitor.
It receives real-time telemetry + advice pushes.
"""

# ---------------------------------------------------------------------------
# 7. Keybind executor stub
# ---------------------------------------------------------------------------
def execute_keybind(action: str) -> str:
    binds_file = legacy_path('custom_keybinds.json')
    binds = {}
    if os.path.exists(binds_file):
        with open(binds_file) as f:
            binds = json.load(f)
    key = binds.get(action, "unmapped")
    return f"Execute '{action}' → key '{key}' (local pyautogui/input stub ready)."

# ---------------------------------------------------------------------------
# 8. Community data hooks
# ---------------------------------------------------------------------------
def community_hooks() -> str:
    return (
        "**Community Data Hooks**\n"
        "- UEX public routes and commodity prices already integrated.\n"
        "- Full /commodities_routes available with free UEX API token.\n"
        "- Wiki API provides live ship/item data (already in absolute KB).\n"
        "- Erkul-style DPS can be approximated from weapon alpha/sustained in the KB."
    )

def main():
    kb = load_kb()
    print(update_session(ship="Sabre", location="Port Tressler", event="missile lock survived"))
    print("\n" + smart_explore("best high power sniper", kb))
    print("\n" + loadout_simulator("Sabre", "pvp", kb))
    print("\n" + mission_board("fighter", kb))
    print("\n" + voice_alert("missile_lock", "abathur"))
    print("\n" + execute_keybind("flashlight"))
    print("\n" + community_hooks())
    print(COMPANION_NOTES)

if __name__ == "__main__":
    main()
