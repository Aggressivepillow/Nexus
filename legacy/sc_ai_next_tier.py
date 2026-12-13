#!/usr/bin/env python3
"""
Star Citizen AI — Next-Tier Features
1. Reputation-aware mission filtering
2. Commodity + mission combo planner
3. Ship availability checker
4. Threat / security by location
5. Component wear / repair reminder
6. Claim / insurance timer helper
"""

from legacy_paths import legacy_path

import json
import os
from typing import Dict

HANGAR_FILE = legacy_path('hangar_inventory.json')
REP_FILE = legacy_path('reputation.json')
SESSION_FILE = legacy_path('session_memory.json')
CLAIM_FILE = legacy_path('claim_timers.json')

def load_json(path: str, default: Dict) -> Dict:
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    return default

# 1. Reputation-aware missions
def reputation_missions(role: str = "general") -> str:
    rep = load_json(REP_FILE, {})
    rank = rep.get("rank", "unknown")
    lines = [f"**Reputation-Aware Missions** (rank: {rank})"]
    if rank.lower() in ["trainee", "junior", "unknown"]:
        lines.append("- Focus on legal starter contracts and low-risk deliveries.")
        lines.append("- Build standing before taking higher-tier bounties or illegal work.")
    else:
        lines.append("- You can access higher-paying bounties and specialized contracts.")
        lines.append("- Chain 2–3 medium missions in the same system for efficiency.")
    lines.append("- Always verify exact requirements on the mobiGlas.")
    return "\n".join(lines)

# 2. Commodity + mission combo
def combo_planner(ship: str = "Freelancer", location: str = "Port Tressler") -> str:
    return (
        f"**Combo Planner** ({ship} @ {location})\n"
        "- Check UEX for high-margin commodities that buy near your location.\n"
        "- Look for delivery or hauling missions that share the same route.\n"
        "- Doing one commodity run + 1–2 missions in the same loop maximizes profit per quantum.\n"
        "- Verify cargo capacity and current prices before loading."
    )

# 3. Ship availability
def ship_availability() -> str:
    hangar = load_json(HANGAR_FILE, {"ships": []})
    ships = [s.get("name") for s in hangar.get("ships", [])]
    if not ships:
        return "No ships in hangar. Add ships or import RSI export."
    return "**Ships you can use**\n" + "\n".join(f"- {s}" for s in ships)

# 4. Threat / security by location
THREAT_LEVELS = {
    "stanton": "Medium — piracy possible on common trade routes",
    "pyro": "High — lawless, expect player threats",
    "grim hex": "High — criminal hub",
    "area18": "Low — secure landing zones",
    "lorville": "Low-Medium",
    "port tressler": "Low",
}

def threat_level(location: str) -> str:
    loc = location.lower()
    for key, desc in THREAT_LEVELS.items():
        if key in loc:
            return f"**Threat level for {location}**: {desc}"
    return f"No specific threat data for {location}. Assume normal caution."

# 5. Component wear reminder
def repair_reminder(ship: str = "") -> str:
    session = load_json(SESSION_FILE, {})
    events = session.get("recent_events", [])
    lines = ["**Component Wear / Repair Reminder**"]
    if any("combat" in e.lower() or "missile" in e.lower() for e in events):
        lines.append(f"- Recent combat detected. Check shields, weapons, and coolers on {ship or 'your ship'}.")
        lines.append("- Repair at a station or use a repair tool if hull or components are damaged.")
    else:
        lines.append("- No recent combat flagged. Routine inspection still recommended after long sessions.")
    return "\n".join(lines)

# 6. Claim timer
def set_claim(ship: str, minutes: int = 0) -> str:
    claims = load_json(CLAIM_FILE, {})
    claims[ship] = {"claimed_at": "manual", "estimated_minutes": minutes}
    with open(CLAIM_FILE, "w") as f:
        json.dump(claims, f, indent=2)
    return f"Claim timer noted for {ship}: ~{minutes} minutes."

def show_claims() -> str:
    claims = load_json(CLAIM_FILE, {})
    if not claims:
        return "No active claim timers."
    lines = ["**Claim Timers**"]
    for ship, data in claims.items():
        lines.append(f"- {ship}: ~{data.get('estimated_minutes', '?')} min")
    return "\n".join(lines)

def main():
    print(reputation_missions("bounty"))
    print("\n" + combo_planner())
    print("\n" + ship_availability())
    print("\n" + threat_level("Pyro"))
    print("\n" + repair_reminder("Sabre"))
    print("\n" + set_claim("Sabre", 15))
    print(show_claims())

if __name__ == "__main__":
    main()
