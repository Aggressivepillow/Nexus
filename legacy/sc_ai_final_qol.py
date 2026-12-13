#!/usr/bin/env python3
"""
Star Citizen AI — Final QoL Features
1. Automatic Game.log background service notes + starter
2. Local keybind execution stub (pyautogui-ready)
3. Smarter explore mode (grounded in KB)
4. Quick daily briefing
5. Voice wake word notes
"""

from legacy_paths import legacy_path

import json
import os
from typing import Dict

SESSION_FILE = legacy_path('session_memory.json')
HANGAR_FILE = legacy_path('hangar_inventory.json')
CLAIM_FILE = legacy_path('claim_timers.json')
BINDS_FILE = legacy_path('custom_keybinds.json')
KB_PATH = legacy_path('sc_absolute_complete_kb.json')

def load_json(path: str, default=None):
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    return default if default is not None else {}

# 4. Daily briefing
def daily_briefing() -> str:
    session = load_json(SESSION_FILE, {})
    hangar = load_json(HANGAR_FILE, {"ships": [], "credits": 0})
    claims = load_json(CLAIM_FILE, {})
    lines = ["**Daily Briefing**"]
    lines.append(f"Last ship: {session.get('last_ship') or 'unknown'}")
    lines.append(f"Last location: {session.get('last_location') or 'unknown'}")
    lines.append(f"Credits: {hangar.get('credits', 0):,} aUEC")
    lines.append(f"Ships in hangar: {len(hangar.get('ships', []))}")
    if claims:
        lines.append("Active claims:")
        for ship, data in claims.items():
            lines.append(f"  - {ship}: ~{data.get('estimated_minutes', '?')} min")
    events = session.get("recent_events") or []
    if events:
        lines.append(f"Recent: {events[-1]}")
    lines.append("Suggestion: Check 'what now' or mission efficiency for today's focus.")
    return "\n".join(lines)

# 2. Keybind execution
def execute_keybind(action: str) -> str:
    binds = load_json(BINDS_FILE, {})
    key = binds.get(action, "unmapped")
    # Ready for: import pyautogui; pyautogui.press(key)
    return f"Execute '{action}' → press '{key}' (pyautogui stub — enable locally to actually send the key)."

# 3. Smarter explore
def smarter_explore(query: str) -> str:
    try:
        with open(KB_PATH) as f:
            kb = json.load(f)
    except Exception:
        return "Knowledge base unavailable."
    q = query.lower()
    matches = []
    for key in kb:
        if not key.startswith("items_"):
            continue
        for item in kb.get(key, [])[:60]:
            name = (item.get("name") or "").lower()
            if any(w in name for w in q.split() if len(w) > 3):
                man = (item.get("manufacturer") or {}).get("name") or "a manufacturer"
                matches.append((item.get("name"), man))
                if len(matches) >= 3:
                    break
        if len(matches) >= 3:
            break
    if not matches:
        return "Not much reliable word on that. Check major stations."
    name, man = matches[0]
    return (
        f"Pilots in Stanton have been mentioning {man} lately for that kind of gear. "
        f"The {name} keeps coming up. Worth asking a contact or checking station vendors."
    )

# 1. Background service
BACKGROUND_SERVICE = """
**Automatic Game.log Background Service**
Start once and leave running:
  python3 sc_ai_ws_integration.py --tail

It will:
- Tail Game.log (set path in sc_ai_config.json)
- Push live telemetry to the WebSocket overlay
- Trigger voice-style alerts on missile lock / shields critical
- Update session memory

Pair with the overlay browser window for a full hands-off loop.
"""

# 5. Wake word
WAKE_WORD = """
**Voice Wake Word**
Options:
- Web UI already supports push-to-talk via the microphone button.
- For hands-free: use a local tool (e.g. Whisper + hotkey) that types or sends text to the co-pilot.
- Future: integrate a local wake-word listener that triggers the existing voice input path.
"""

def main():
    print(daily_briefing())
    print("\n" + execute_keybind("flashlight"))
    print("\n" + smarter_explore("best high power sniper"))
    print(BACKGROUND_SERVICE)
    print(WAKE_WORD)

if __name__ == "__main__":
    main()
