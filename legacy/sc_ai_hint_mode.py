#!/usr/bin/env python3
"""
Star Citizen AI — Explore Mode
Immersive partial-knowledge / rumor-style answers.
Toggle with 'explore on' / 'explore off'.
"""

from legacy_paths import legacy_path

import json
import random
import os
from typing import Dict

KB_PATH = legacy_path('sc_absolute_complete_kb.json')
EXPLORE_FLAG = legacy_path('explore_mode.flag')

def is_explore_mode() -> bool:
    return os.path.exists(EXPLORE_FLAG)

def set_explore_mode(enabled: bool) -> str:
    if enabled:
        open(EXPLORE_FLAG, "w").close()
        return "Explore mode enabled. Answers will be rumor-style hints."
    else:
        if os.path.exists(EXPLORE_FLAG):
            os.remove(EXPLORE_FLAG)
        return "Explore mode disabled. Full knowledge answers restored."

def load_kb() -> Dict:
    with open(KB_PATH) as f:
        return json.load(f)

RUMOR_TEMPLATES = [
    "I heard rumors on the {location} that engineers from {manufacturer} in the {system} system have been working on {item_type}.",
    "Word around {location} is that {manufacturer} makes some of the better {item_type} these days.",
    "A contact in {system} mentioned {manufacturer} has been pushing high-end {item_type} lately.",
    "Last I checked, pilots were talking about {manufacturer} gear showing up near {location}.",
    "There's chatter that the best {item_type} right now come out of {manufacturer} facilities in {system}.",
]

SYSTEMS = ["Stanton", "Pyro", "Nyx", "Magnus", "Terra"]
LOCATIONS = ["Area18", "Lorville", "New Babbage", "Orison", "Grim Hex", "Port Tressler", "Everus Harbor"]

def explore_response(query: str, kb: Dict) -> str:
    if not is_explore_mode():
        return ""  # caller should fall back to normal answer
    q = query.lower()
    candidates = []
    for key in kb:
        if not key.startswith("items_"):
            continue
        for item in kb.get(key, [])[:40]:
            name = item.get("name", "").lower()
            if any(word in name or word in q for word in q.split() if len(word) > 3):
                man = (item.get("manufacturer") or {}).get("name") or item.get("company_name") or "a known manufacturer"
                candidates.append((item.get("name"), man))
    if not candidates:
        return "Not much solid word on that. Try asking around the major stations."
    random.shuffle(candidates)
    name, manufacturer = candidates[0]
    location = random.choice(LOCATIONS)
    system = random.choice(SYSTEMS)
    item_type = "rifles" if any(k in q for k in ["sniper", "rifle"]) else "weapons" if any(k in q for k in ["weapon", "gun"]) else "gear"
    rumor = random.choice(RUMOR_TEMPLATES).format(
        location=location, manufacturer=manufacturer, system=system, item_type=item_type
    )
    return f"{rumor} The {name} keeps getting mentioned. Worth checking vendors or a contact."

def main():
    print(set_explore_mode(True))
    kb = load_kb()
    print(explore_response("best high power sniper", kb))
    print(set_explore_mode(False))

if __name__ == "__main__":
    main()
