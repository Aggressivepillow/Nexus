#!/usr/bin/env python3
"""
Star Citizen AI — Final High-Value Features
1. Background Game.log watcher + voice alerts
2. Keybind executor (stub ready for pyautogui)
3. Companion window notes
4. Reputation / org tracker
5. Buyback / CCU awareness
6. "What should I do right now" mode
"""

from legacy_paths import legacy_path

import json
import os
import time
from typing import Dict, List

SESSION_FILE = legacy_path('session_memory.json')
HANGAR_FILE = legacy_path('hangar_inventory.json')
REP_FILE = legacy_path('reputation.json')
BINDS_FILE = legacy_path('custom_keybinds.json')

# ---------------------------------------------------------------------------
# 4. Reputation / org tracker
# ---------------------------------------------------------------------------
def load_rep() -> Dict:
    if os.path.exists(REP_FILE):
        with open(REP_FILE) as f:
            return json.load(f)
    return {"org": "", "rank": "", "factions": {}}

def set_reputation(org: str = "", rank: str = "", faction: str = "", standing: str = "") -> str:
    r = load_rep()
    if org:
        r["org"] = org
    if rank:
        r["rank"] = rank
    if faction and standing:
        r["factions"][faction] = standing
    with open(REP_FILE, "w") as f:
        json.dump(r, f, indent=2)
    return f"Reputation updated: {r}"

def show_reputation() -> str:
    r = load_rep()
    lines = ["**Reputation / Org**"]
    lines.append(f"Org: {r.get('org') or 'none'}")
    lines.append(f"Rank: {r.get('rank') or 'unknown'}")
    if r.get("factions"):
        lines.append("Factions:")
        for f, s in r["factions"].items():
            lines.append(f"  - {f}: {s}")
    return "\n".join(lines)

# ---------------------------------------------------------------------------
# 5. Buyback / CCU awareness
# ---------------------------------------------------------------------------
def buyback_ccu_summary() -> str:
    if not os.path.exists(HANGAR_FILE):
        return "No hangar data. Import an RSI export first."
    with open(HANGAR_FILE) as f:
        h = json.load(f)
    ships = h.get("ships", [])
    rsi_ships = [s for s in ships if s.get("source") == "rsi"]
    lines = ["**Buyback / CCU Awareness**"]
    lines.append(f"RSI ships tracked: {len(rsi_ships)}")
    lines.append("Common next steps:")
    lines.append("- Check buybacks on the RSI site for melted ships you want back.")
    lines.append("- Look for CCU chains from ships you own to desired targets.")
    lines.append("- Re-export your hangar JSON after major store changes to refresh this list.")
    if rsi_ships:
        lines.append("Your RSI ships:")
        for s in rsi_ships[:8]:
            lines.append(f"  - {s['name']}")
    return "\n".join(lines)

# ---------------------------------------------------------------------------
# 6. What should I do right now
# ---------------------------------------------------------------------------
def what_now() -> str:
    session = {}
    if os.path.exists(SESSION_FILE):
        with open(SESSION_FILE) as f:
            session = json.load(f)
    ship = session.get("last_ship") or "your ship"
    loc = session.get("last_location") or "current location"
    events = session.get("recent_events") or []
    lines = [f"**What now** (last known: {ship} @ {loc})"]
    if any("missile" in e.lower() or "combat" in e.lower() for e in events):
        lines.append("- Post-combat: run systems check, repair if needed, restock countermeasures.")
    if "fuel" in str(events).lower():
        lines.append("- Refuel at the nearest major station.")
    lines.append("- Check hangar inventory or RSI import for available ships.")
    lines.append("- Review mission board or best UEX commodity route for profit.")
    lines.append("- If exploring, consider a bounty or hauling run in your current system.")
    return "\n".join(lines)

# ---------------------------------------------------------------------------
# 1. Background watcher stub
# ---------------------------------------------------------------------------
def background_watcher_notes() -> str:
    return """
**Background Game.log Watcher**
Run in a separate terminal:
  python3 sc_ai_ws_integration.py --tail

It will:
- Tail your Game.log (set path in sc_ai_config.json)
- Push telemetry to the WebSocket overlay
- Generate voice-style alerts on missile lock / shields critical
- Update session memory and multi-crew state

Keep the overlay browser window open for the live display.
"""

# ---------------------------------------------------------------------------
# 2. Keybind executor
# ---------------------------------------------------------------------------
def execute_keybind(action: str) -> str:
    binds = {}
    if os.path.exists(BINDS_FILE):
        with open(BINDS_FILE) as f:
            binds = json.load(f)
    key = binds.get(action, "unmapped")
    # Stub — replace with pyautogui.press(key) when running locally
    return f"Would press '{key}' for action '{action}' (pyautogui stub ready)."

# ---------------------------------------------------------------------------
# 3. Companion window
# ---------------------------------------------------------------------------
COMPANION = """
**Companion Window**
The WebSocket overlay on port 5001 is your live companion.
- Open http://localhost:5001
- Set the browser window always-on-top or move it to a second monitor
- It shows real-time telemetry, alerts, and advice
"""

def main():
    print(set_reputation(org="Test Org", rank="Member", faction="Crusader", standing="Friendly"))
    print("\n" + show_reputation())
    print("\n" + buyback_ccu_summary())
    print("\n" + what_now())
    print("\n" + execute_keybind("flashlight"))
    print(background_watcher_notes())
    print(COMPANION)

if __name__ == "__main__":
    main()
