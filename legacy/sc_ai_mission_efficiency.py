#!/usr/bin/env python3
"""
Star Citizen AI — Mission Understanding & Efficiency Advisor
Recommends missions, suggests chaining for efficiency, and optimizes for fewer trips.
"""

from legacy_paths import legacy_path

import json
from typing import Dict, List

KB_PATH = legacy_path('sc_absolute_complete_kb.json')

def load_kb() -> Dict:
    with open(KB_PATH) as f:
        return json.load(f)

def mission_efficiency_advice(role: str = "general", location: str = "Stanton") -> str:
    kb = load_kb()
    missions = kb.get("missions", [])
    # Simple categorization from titles/descriptions
    bounty = [m for m in missions if any(k in (m.get("title") or "").lower() for k in ["bounty", "hunt", "assassin"])]
    delivery = [m for m in missions if any(k in (m.get("title") or "").lower() for k in ["deliver", "haul", "cargo", "transport"])]
    combat = [m for m in missions if m.get("has_combat")]

    lines = ["**Mission Efficiency Advisor**"]
    lines.append(f"Context: {role} in {location}")
    lines.append("")
    lines.append("Recommendations:")
    if role.lower() in ["fighter", "bounty", "combat"]:
        lines.append("- Bounty missions are high value. Do 2–3 medium bounties in the same system before returning.")
        lines.append("- Group them by location to minimize quantum jumps.")
        lines.append(f"- Sample available: {bounty[0].get('title') if bounty else 'Check mobiGlas'}")
    elif role.lower() in ["haul", "cargo", "trader"]:
        lines.append("- Chain delivery or cargo missions that share pickup/drop-off zones.")
        lines.append("- Doing 3 medium hauls in one loop is usually more efficient than single runs.")
        lines.append(f"- Sample: {delivery[0].get('title') if delivery else 'Check trade terminals'}")
    else:
        lines.append("- Look for missions that share the same system or nearby stations.")
        lines.append("- Completing 2–3 related contracts before heading back saves time and fuel.")
        lines.append("- Prioritize higher-paying legal missions for your current reputation.")

    lines.append("")
    lines.append("Efficiency tips:")
    lines.append("- Stack missions with overlapping locations.")
    lines.append("- Finish a set in one area before quantum traveling elsewhere.")
    lines.append("- Higher reputation unlocks better multi-mission opportunities.")
    lines.append("- Always check the mobiGlas for current availability and exact payouts.")
    return "\n".join(lines)

def best_missions_for(role: str = "general") -> str:
    return mission_efficiency_advice(role)

def main():
    print(mission_efficiency_advice("bounty", "Stanton"))
    print("\n" + "="*50 + "\n")
    print(mission_efficiency_advice("haul", "Stanton"))

if __name__ == "__main__":
    main()
