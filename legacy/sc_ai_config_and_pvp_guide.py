#!/usr/bin/env python3
"""
Star Citizen AI — Configuration Analysis + PvP Combat Guide / Training
- Analyzes possible ship configurations (roles, power, shields, weapons)
- Provides a PvP combat enhancer / guide / training section
"""

from legacy_paths import legacy_path

import json
import os
from collections import defaultdict, Counter
from typing import Dict, Any, List

KB_PATH = legacy_path('sc_absolute_complete_kb.json')

def load_kb() -> Dict[str, Any]:
    with open(KB_PATH) as f:
        return json.load(f)

def analyze_configurations(kb: Dict) -> str:
    ships = kb.get("ships", [])
    weapons = kb.get("items_WeaponGun", [])
    shields = kb.get("items_Shield", [])

    lines = ["# Configuration Analysis\n"]

    # Role-based config recommendations
    role_groups = defaultdict(list)
    for s in ships:
        role = s.get("role") or "Unknown"
        role_groups[role].append(s)

    lines.append("## Role-Based Configuration Themes")
    for role, group in sorted(role_groups.items(), key=lambda x: -len(x[1]))[:8]:
        avg_shield = sum((s.get("shield") or {}).get("hp") or 0 for s in group) / len(group)
        avg_power = sum(s.get("power", {}).get("generation_segments") or 0 for s in group) / len(group)
        lines.append(f"- **{role}** ({len(group)} ships): avg shield ~{avg_shield:,.0f} HP, avg power segments ~{avg_power:.0f}")
        if "Fighter" in role:
            lines.append("  → Prioritize weapon alpha/sustained + shield regen. Balance power pips.")
        elif "Freight" in role or "Expedition" in role:
            lines.append("  → Prioritize shield HP and thruster power. Defensive components over pure DPS.")
        elif "Racing" in role:
            lines.append("  → Minimize mass, maximize SCM/NAV speed. Light shields acceptable.")

    lines.append("\n## Weapon Configuration Notes")
    lines.append(f"- {len(weapons)} ship weapons available for loadout mixing.")
    lines.append("- High-alpha weapons favor burst / peek play.")
    lines.append("- High-sustained weapons favor tracking and pressure.")
    lines.append("- Match weapon size to ship hardpoints (check ship data for port sizes).")

    lines.append("\n## Shield Configuration Notes")
    lines.append(f"- {len(shields)} shield generators available.")
    lines.append("- Higher size = more HP but higher power draw.")
    lines.append("- Military-grade often trades regen for raw HP.")
    lines.append("- Allocate power pips to reduce regen delay in combat.")

    lines.append("\n## Possible Configurations (examples)")
    lines.append("- Light Fighter: high-SCM + medium shields + high-alpha weapons")
    lines.append("- Heavy Fighter: high shield HP + sustained weapons + balanced power")
    lines.append("- Hauler: max shield + thruster priority + minimal weapons")
    lines.append("- Stealth: low signature components + power management to stay cold")

    return "\n".join(lines)

def pvp_combat_guide() -> str:
    return """# PvP Combat Enhancer / Guide / Training

## Core Principles
1. **Power Management** — The single biggest skill gap.  
   - Combat: more pips to weapons + shields.  
   - Disengage: dump to thrusters.  
   - Shields need minimum pips to stay online; extra pips improve regen speed and reduce delay.

2. **Shield Faces** — Watch which face is taking damage and rebalance.  
   Capital ships and multi-generator setups can lose individual generators.

3. **Missile Defense**  
   - IR missiles: manage heat / use flares.  
   - CS missiles: harder to spoof; break line-of-sight or go cold.  
   - Know your missile’s lock time and max range (data is in the KB).

4. **Weapon Choice by Range**  
   - Close (<1200 m): high-alpha cannons / scatterguns.  
   - Medium (1200–2500 m): repeaters and balanced guns.  
   - Long (>2500 m): high-velocity or sniper-style weapons.

## Expanded Training Drills
- **Power Triangle Speed Drill**: Switch full-weapons → full-shields → full-thrusters in under 1.5 seconds. Do 20 reps.
- **Shield Face Callout Drill**: Verbally identify the damaged face and rebalance within 2 seconds.
- **Missile Break Sequence**: On lock tone — flares + hard vector change + consider going cold. Make it automatic.
- **Range Band Discipline**: Only engage inside your weapon’s effective range. Reset position if you drift out.
- **Disengage Drill**: Dump all power to thrusters and boost away while managing remaining shields.

## Ship-Specific Recommended Loadouts
- **Light/Medium Fighters** (Gladius, Sabre, Arrow): Balanced or military shields + high-alpha or sustained weapons matching hardpoint sizes. High SCM for dictating range.
- **Heavy Fighters** (Vanguard, Hurricane): Max practical shield HP + sustained pressure weapons. Careful power pip management.
- **Capitals** (Idris, Javelin): Absorb and return fire. Prioritize shield faces and power so weapons stay online.
- **Haulers** (Freelancer, Hull series): Largest shields available + thruster priority. Weapons only for deterrence.
- **Racing/Stealth**: Lightest low-signature components. Speed or cold running over raw durability.

## Ship-Specific Tips (from data)
- High-SCM fighters (Fury, M50, Razor): use speed to dictate range.
- High-shield capitals (Idris, Javelin): absorb and return fire; don’t overcommit power to weapons.
- Haulers: pre-plan escape routes and keep thruster power ready.

## Using the Co-Pilot
Ask the interactive mode:
- “Sabre combat”
- “best weapons for medium range”
- “shield advice for heavy fighter”
- “missile lock ranges”

All metrics (damage, range, shield HP, power segments, lock times) are in the absolute knowledge base.
"""

def main():
    kb = load_kb()
    print(analyze_configurations(kb))
    print("\n" + "="*70 + "\n")
    print(pvp_combat_guide())

if __name__ == "__main__":
    main()
