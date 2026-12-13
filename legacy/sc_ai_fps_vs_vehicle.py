#!/usr/bin/env python3
"""
Star Citizen AI — FPS vs Ship / Vehicle Advice
Notes which FPS weapons can threaten ships or ground vehicles,
and what's best against a given target.
"""

from legacy_paths import legacy_path

import json
from typing import Dict, List

KB_PATH = legacy_path('sc_absolute_complete_kb.json')

def load_kb() -> Dict:
    with open(KB_PATH) as f:
        return json.load(f)

def fps_anti_vehicle_advice(target: str, kb: Dict) -> str:
    # FPS weapons with vehicle damage potential (railguns, rocket launchers, etc.)
    fps_weapons = kb.get("items_WeaponPersonal", [])
    heavy = []
    for w in fps_weapons:
        name = w.get("name", "").lower()
        if any(k in name for k in ["railgun", "rocket", "missile", "launcher", "sniper", "anti"]):
            heavy.append(w.get("name"))

    lines = [f"**FPS options vs {target}**"]
    if heavy:
        lines.append("FPS weapons that can threaten vehicles/ships:")
        for name in heavy[:8]:
            lines.append(f"- {name}")
    else:
        lines.append("Most standard FPS weapons do minimal damage to ships.")
        lines.append("Look for railguns, rocket launchers, or specialized anti-vehicle tools.")

    lines.append("\nTips:")
    lines.append("- Railguns and rocket launchers are the practical FPS anti-ship / anti-vehicle choices.")
    lines.append("- Standard rifles and pistols are ineffective against ship shields.")
    lines.append("- For ground vehicles, explosives and heavy weapons work better than small arms.")
    lines.append("- Combine with ship weapons when possible for real pressure.")
    return "\n".join(lines)

def main():
    kb = load_kb()
    print(fps_anti_vehicle_advice("Idris", kb))
    print("\n" + "="*40 + "\n")
    print(fps_anti_vehicle_advice("tank", kb))

if __name__ == "__main__":
    main()
