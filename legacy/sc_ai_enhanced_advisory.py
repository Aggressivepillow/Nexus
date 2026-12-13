#!/usr/bin/env python3
"""
Star Citizen AI — Enhanced Advisory + Voice-Ready
Loads the persisted knowledge base and provides richer advice on ships/weapons.
Designed so advice text can be spoken via the Voice tool.
"""

from legacy_paths import legacy_path

import json
from typing import Dict, Any, Optional

KB_PATH = legacy_path('sc_full_knowledge_base.json')

def load_kb() -> Dict:
    with open(KB_PATH) as f:
        return json.load(f)

def advise_weapon(query: str, kb: Dict) -> str:
    q = query.lower()
    matches = [w for w in kb.get("weapons_ship", []) + kb.get("weapons_fps", []) if q in w.get("name", "").lower()]
    if not matches:
        return f"I couldn't find a weapon matching '{query}'. Try something like Repeater, Pistol, or Sniper."

    w = matches[0]
    name = w.get("name")
    size = w.get("size")
    alpha = w.get("alpha")
    rng = w.get("range")

    lines = [f"{name} is a size {size} weapon."]

    if alpha is not None and rng is not None:
        if rng > 2000:
            range_style = "long range"
        elif rng > 1000:
            range_style = "medium to long range"
        else:
            range_style = "closer to medium range"
        lines.append(f"It has an alpha strike around {alpha} and an effective range of about {rng} meters, so it leans toward {range_style} engagements.")
        if alpha and alpha > 100:
            lines.append("The high alpha makes it strong for burst damage. You can often pair it with optics for more precise long-range work.")
        else:
            lines.append("The lower alpha with decent sustained potential makes it better for continuous fire. Check for silencer or underbarrel attachments if you want a stealthier build.")
    else:
        lines.append("This looks like an FPS weapon. Many of them support optics for range, silencers for stealth, and other attachments so you can tune it for long-range or quiet play.")

    lines.append("Would you like me to compare it to similar weapons or suggest a ship that fits it well?")
    return " ".join(lines)

def advise_ship(query: str, kb: Dict) -> str:
    q = query.lower()
    matches = [s for s in kb.get("ships", []) if q in s.get("name", "").lower()]
    if not matches:
        return f"I couldn't find a ship matching '{query}'."

    s = matches[0]
    name = s.get("name")
    role = s.get("role", "unknown role")
    cargo = s.get("cargo_capacity", 0)
    shield = s.get("shield_hp", "unknown")
    power = s.get("power_segments", "unknown")
    scm = s.get("scm", "unknown")

    lines = [f"The {name} is a {role}."]
    lines.append(f"It has {cargo} SCU of cargo, about {shield} shield hit points, and {power} power generation segments.")
    lines.append(f"Its SCM speed is around {scm} meters per second.")

    if cargo and cargo > 50:
        lines.append("Because of the cargo capacity, a more defensive loadout with extra shield power is usually safer when hauling.")
    elif "fighter" in role.lower() or "interceptor" in role.lower():
        lines.append("As a fighter, balance power between weapons and shields. You can dump more to thrusters if you need to disengage quickly.")
    else:
        lines.append("Check the power segments to make sure your preferred weapons and shields can all stay online.")

    lines.append("Want me to suggest a specific loadout or compare it to another ship?")
    return " ".join(lines)

def demo():
    kb = load_kb()
    print("=== Enhanced Advice Demos ===\n")
    print("WEAPON:", advise_weapon("Repeater", kb))
    print("\nWEAPON:", advise_weapon("Sniper", kb))
    print("\nSHIP:", advise_ship("Gladius", kb))
    print("\nSHIP:", advise_ship("Freelancer", kb))
    print("\nKnowledge base loaded from sc_full_knowledge_base.json")
    print("These advice strings are ready to be spoken by the Voice tool.")

if __name__ == "__main__":
    demo()
