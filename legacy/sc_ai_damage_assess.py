#!/usr/bin/env python3
"""
Star Citizen AI — Damage Assessment
Tells you if your guns are too small to meaningfully damage a target ship.
"""

from legacy_paths import legacy_path

import json
from typing import Dict, Any, List

KB_PATH = legacy_path('sc_absolute_complete_kb.json')

def load_kb() -> Dict:
    with open(KB_PATH) as f:
        return json.load(f)

def get_weapon_alpha(weapon_name: str, kb: Dict) -> float:
    for w in kb.get("items_WeaponGun", []):
        if weapon_name.lower() in w.get("name", "").lower():
            return (w.get("vehicle_weapon") or {}).get("damage", {}).get("alpha_total") or 0
    return 0

def get_ship_shield_hp(ship_name: str, kb: Dict) -> float:
    for s in kb.get("ships", []):
        if ship_name.lower() in s.get("name", "").lower():
            return (s.get("shield") or {}).get("hp") or 0
    return 0

def assess_damage(my_weapons: List[str], target_ship: str, kb: Dict) -> str:
    total_alpha = sum(get_weapon_alpha(w, kb) for w in my_weapons)
    shield_hp = get_ship_shield_hp(target_ship, kb)

    if shield_hp == 0:
        return f"Couldn't find shield data for '{target_ship}'."
    if total_alpha == 0:
        return "Couldn't find damage data for your weapons."

    shots_to_drop_shield = shield_hp / total_alpha if total_alpha else float("inf")
    lines = [
        f"**Damage assessment vs {target_ship}**",
        f"Your combined alpha: ~{total_alpha:.0f}",
        f"Target shield HP: {shield_hp:,.0f}",
        f"Approx shots to drop shields: {shots_to_drop_shield:.1f}",
    ]
    if shots_to_drop_shield > 30:
        lines.append("→ Your guns are too small to do meaningful damage. Consider disengaging or bringing bigger weapons.")
    elif shots_to_drop_shield > 15:
        lines.append("→ Low damage. You'll need sustained fire and good positioning to break shields.")
    else:
        lines.append("→ Solid damage. You can pressure this target effectively.")
    return "\n".join(lines)

def main():
    kb = load_kb()
    print(assess_damage(["Repeater", "Cannon"], "Idris", kb))
    print()
    print(assess_damage(["Repeater"], "Gladius", kb))

if __name__ == "__main__":
    main()
