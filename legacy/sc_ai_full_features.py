#!/usr/bin/env python3
"""
Star Citizen AI — Full Feature Implementation
1. Live UEX trade data (public endpoints)
2. Voice reply support
3. Deeper hardpoint / loadout matching
4. Nicer interface notes + real-time awareness stubs
"""

from legacy_paths import legacy_path

import json
import os
import requests
from typing import Dict, Any, List, Optional

KB_PATH = legacy_path('sc_absolute_complete_kb.json')
UEX_BASE = "https://api.uexcorp.uk/2.0"

def load_kb() -> Dict[str, Any]:
    with open(KB_PATH) as f:
        return json.load(f)

# ---------------------------------------------------------------------------
# 1. Live UEX Trade Data (public endpoints)
# ---------------------------------------------------------------------------

def get_uex_commodities() -> List[Dict]:
    try:
        r = requests.get(f"{UEX_BASE}/commodities", timeout=20)
        r.raise_for_status()
        return r.json().get("data", [])
    except Exception as e:
        print(f"UEX commodities error: {e}")
        return []

def get_top_routes_text() -> str:
    """Public data_extract endpoint for top routes (no auth required)."""
    try:
        r = requests.get(f"{UEX_BASE}/data_extract", params={"data": "commodities_routes"}, timeout=20)
        r.raise_for_status()
        return r.text[:2000]
    except Exception as e:
        return f"UEX routes unavailable: {e}"

def advise_hauling(location: str = "", cargo: int = 0) -> str:
    commodities = get_uex_commodities()
    top = get_top_routes_text()
    lines = ["**Live Hauling Suggestions** (UEX public data)"]
    if commodities:
        lines.append(f"Tracking {len(commodities)} commodities.")
        # Show a few high-value ones
        high = sorted(commodities, key=lambda c: c.get("price_sell") or 0, reverse=True)[:5]
        for c in high:
            lines.append(f"- {c.get('name')}: buy ~{c.get('price_buy')} / sell ~{c.get('price_sell')} aUEC/SCU")
    lines.append("\nTop routes snapshot:")
    lines.append(top[:800] + "...")
    lines.append("\n*Full routes require a free UEX API token for /commodities_routes. Community prices — verify in-game.*")
    return "\n".join(lines)

# ---------------------------------------------------------------------------
# 2. Voice Reply Support
# ---------------------------------------------------------------------------

def generate_voice_reply(text: str, filename: str = "sc_reply.mp3") -> str:
    """Placeholder that documents how to call the Voice tool.
    In this environment, use the voice_generate_speech connected tool.
    """
    path = legacy_path(filename)
    # Actual generation is done via the Voice connected tool in the main session.
    return f"Voice reply ready for generation. Text length: {len(text)} chars. Target: {path}"

# ---------------------------------------------------------------------------
# 3. Deeper Hardpoint / Loadout Matching
# ---------------------------------------------------------------------------

def get_ship_hardpoints(ship_name: str, kb: Dict) -> str:
    matches = [s for s in kb.get("ships", []) if ship_name.lower() in s.get("name", "").lower()]
    if not matches:
        return f"No ship '{ship_name}'."
    ship = matches[0]
    # Many ships include a ports array when fetched with include=ports
    ports = ship.get("ports") or []
    lines = [f"**Hardpoints for {ship.get('name')}**"]
    if not ports:
        lines.append("Detailed hardpoint tree not embedded in this KB snapshot.")
        lines.append("Tip: Re-fetch individual ships with ?include=ports from the Wiki API for full port data.")
        lines.append(f"Ship has cargo {ship.get('cargo_capacity')} SCU and shield HP {(ship.get('shield') or {}).get('hp')}.")
    else:
        for p in ports[:15]:
            lines.append(f"- {p.get('name')}: {p.get('type')} (size {p.get('sizes', {}).get('max')})")
    lines.append("\nRecommended: Match weapon/shield sizes to these ports. Use power segment data to avoid overdraw.")
    return "\n".join(lines)

# ---------------------------------------------------------------------------
# 4. Nicer Interface + Real-time Awareness Stubs
# ---------------------------------------------------------------------------

INTERFACE_NOTES = """
## Nicer Interface Options
- Current: CLI interactive mode (sc_ai_interactive.py)
- Easy next steps:
  - Wrap in a simple Flask/FastAPI web UI
  - Discord bot using the same advise_* functions
  - Desktop overlay that reads Game.log for real-time context

## Real-time Awareness Stub
- Parse local Game.log for current ship, location, and combat state
- Combine with KB stats for live suggestions ("shields low — reallocate power")
- No official public telemetry API yet; local log parsing is the practical path
"""

def main():
    kb = load_kb()
    print("=== Full Feature Demo ===\n")
    print(advise_hauling())
    print("\n" + "="*60 + "\n")
    print(get_ship_hardpoints("Sabre", kb))
    print("\n" + "="*60 + "\n")
    print(INTERFACE_NOTES)
    print("\nVoice replies: call the Voice connected tool with any advice text.")
    print("Update everything: python3 sc_ai_ship_analysis_and_update.py --update")

if __name__ == "__main__":
    main()
