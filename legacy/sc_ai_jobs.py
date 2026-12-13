#!/usr/bin/env python3
"""
Star Citizen AI — Jobs & Professions Advisor
Covers major careers: mining, salvage, bounty hunting, hacking,
medical/EMS, towing, hauling, and more.
"""

from legacy_paths import legacy_path

import json
from typing import Dict

KB_PATH = legacy_path('sc_absolute_complete_kb.json')

def load_kb() -> Dict:
    with open(KB_PATH) as f:
        return json.load(f)

JOBS = {
    "mining": {
        "ships": ["Prospector", "Mole", "Orion"],
        "tips": [
            "Use the correct laser size for the rock.",
            "Quantanium is high value but unstable — extract carefully.",
            "Watch for instability and have an escape plan.",
            "Refinery decks or stations for selling refined ore."
        ]
    },
    "salvage": {
        "ships": ["Vulture", "Reclaimer"],
        "tips": [
            "Match salvage head to wreck size.",
            "Structural salvage vs hull stripping have different yields.",
            "Watch for armed wrecks or player threats.",
            "Sell at appropriate terminals."
        ]
    },
    "bounty": {
        "ships": ["Gladius", "Sabre", "Vanguard", "Eclipse"],
        "tips": [
            "Higher reputation unlocks better paying bounties.",
            "Check target ship size before engaging.",
            "Use missiles for larger targets.",
            "Group bounties can be more efficient."
        ]
    },
    "hacking": {
        "ships": ["Any with data running capability"],
        "tips": [
            "Data running and hacking missions require specific tools.",
            "Stay mobile — you are vulnerable while hacking.",
            "Higher tier data pays more but increases risk.",
            "Check mobiGlas for available hacking contracts."
        ]
    },
    "medical": {
        "ships": ["Cutlass Red", "Apollo", "Carrack"],
        "tips": [
            "Medical beacons and rescue missions.",
            "Carry medpens and trauma kits.",
            "Some ships have medical beds for tier 1-3 injuries.",
            "Reputation with medical orgs improves payouts."
        ]
    },
    "towing": {
        "ships": ["SRV", "Hull series with tractor"],
        "tips": [
            "Use tractor beams for moving disabled ships or cargo.",
            "Towing missions pay for recovering abandoned vessels.",
            "Watch mass limits on your tractor.",
            "Coordinate with the owner if it's a player ship."
        ]
    },
    "hauling": {
        "ships": ["Freelancer", "Caterpillar", "Hull C", "C2"],
        "tips": [
            "Check UEX for best commodity routes.",
            "Higher cargo capacity = higher potential profit.",
            "Watch for pirates on high-value runs.",
            "Verify buy/sell prices at terminals before loading."
        ]
    },
    "exploration": {
        "ships": ["Carrack", "Corsair", "400i"],
        "tips": [
            "Scanning and discovery missions.",
            "Long-range quantum drives help.",
            "Carry supplies for extended trips.",
            "Some systems have rare resources or points of interest."
        ]
    }
}

def job_advisor(job: str, kb: Dict = None) -> str:
    job = job.lower()
    for key, data in JOBS.items():
        if key in job or job in key:
            lines = [f"**{key.title()} Advisor**"]
            lines.append(f"Recommended ships: {', '.join(data['ships'])}")
            lines.append("Tips:")
            for tip in data["tips"]:
                lines.append(f"- {tip}")
            return "\n".join(lines)
    return f"No specific advisor for '{job}'. Try: mining, salvage, bounty, hacking, medical, towing, hauling, exploration."

def list_jobs() -> str:
    return "**Available Job Advisors**\n" + "\n".join(f"- {k.title()}" for k in JOBS.keys())

def main():
    kb = load_kb()
    print(list_jobs())
    print("\n" + "="*40)
    print(job_advisor("mining", kb))
    print("\n" + "="*40)
    print(job_advisor("bounty", kb))
    print("\n" + "="*40)
    print(job_advisor("medical", kb))

if __name__ == "__main__":
    main()
