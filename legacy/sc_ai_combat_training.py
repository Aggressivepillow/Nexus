#!/usr/bin/env python3
"""
Star Citizen AI — Combat Training Mode
Gives tips and tricks for fighting a specific ship.
"""

from legacy_paths import legacy_path

import json
from typing import Dict

KB_PATH = legacy_path('sc_absolute_complete_kb.json')

def load_kb() -> Dict:
    with open(KB_PATH) as f:
        return json.load(f)

def combat_training(target_ship: str, kb: Dict) -> str:
    matches = [s for s in kb.get("ships", []) if target_ship.lower() in s.get("name", "").lower()]
    if not matches:
        return f"No data for '{target_ship}'. Try a known ship name."
    s = matches[0]
    name = s.get("name")
    role = s.get("role") or "unknown"
    shield = (s.get("shield") or {}).get("hp") or 0
    scm = (s.get("speed") or {}).get("scm") or 0
    power = (s.get("power") or {}).get("generation_segments") or 0

    lines = [f"**Combat Training vs {name}** ({role})"]
    lines.append(f"Shield HP: {shield:,.0f} | SCM: {scm} m/s | Power segments: {power}")

    # Tailored tips
    if shield > 500000:
        lines.append("→ Capital-level shields. Focus on sustained pressure, missile volleys, or coordinated fire. Don't try to face-tank.")
    elif shield > 50000:
        lines.append("→ Heavy shields. Use alpha strikes or sustained DPS. Watch for shield face weaknesses.")
    else:
        lines.append("→ Manageable shields. Standard dogfight tactics work.")

    if scm > 250:
        lines.append("→ High SCM. They can dictate range. Use your own speed or force close-range if you have better alpha.")
    elif scm < 180:
        lines.append("→ Slower ship. You can control the engagement distance more easily.")

    if "Fighter" in role or "Interceptor" in role:
        lines.append("→ Fighter: Expect agile maneuvers. Don't get into a turning fight if your ship is heavier.")
    if "Bomber" in role or "Heavy" in role:
        lines.append("→ Heavy/Bomber: Watch for torpedo or large missile launches. Keep moving.")

    lines.append("General tips: Manage your power triangle, rebalance shield faces, and use countermeasures on missile lock.")
    lines.append("Ask for damage assessment or specific loadout advice anytime.")
    return "\n".join(lines)

def main():
    kb = load_kb()
    print(combat_training("Sabre", kb))
    print("\n" + "="*50 + "\n")
    print(combat_training("Idris", kb))

if __name__ == "__main__":
    main()
