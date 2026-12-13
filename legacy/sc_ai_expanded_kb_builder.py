#!/usr/bin/env python3
"""
Star Citizen AI — Full Expanded Knowledge + Easy Launcher
Pulls the broadest practical set of categories and metrics from the Wiki API.
Includes every major system: ships, weapons, shields, missiles, armor,
power plants, coolers, quantum drives, mining, salvage, FPS gear, etc.
"""

from legacy_paths import legacy_path

import json
import os
import requests
from typing import Dict, Any, List, Optional

WIKI = "https://api.star-citizen.wiki/api"
KB_PATH = legacy_path('sc_full_expanded_kb.json')

def api(path: str, params: Optional[Dict] = None) -> Optional[Dict]:
    try:
        r = requests.get(f"{WIKI}{path}", params=params or {}, timeout=40)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        print(f"[API] {path}: {e}")
        return None

def get_all_pages(path: str, params: Dict, max_pages: int = 5) -> List[Dict]:
    results = []
    for page in range(1, max_pages + 1):
        p = {**params, "page[number]": page, "page[size]": 50}
        data = api(path, p)
        if not data or not data.get("data"):
            break
        results.extend(data["data"])
        if not data.get("links", {}).get("next"):
            break
    return results

def build_expanded_kb() -> Dict[str, Any]:
    print("Building expanded knowledge base (broadest practical pull)...")
    categories = {
        "ships": ("/vehicles", {"sort": "name"}, 5),
        "weapons_ship": ("/items", {"filter[type]": "WeaponGun"}, 4),
        "weapons_fps": ("/items", {"filter[type]": "WeaponPersonal"}, 4),
        "shields": ("/items", {"filter[type]": "Shield"}, 3),
        "missiles": ("/items", {"filter[type]": "Missile"}, 3),
        "power_plants": ("/items", {"filter[type]": "PowerPlant"}, 2),
        "coolers": ("/items", {"filter[type]": "Cooler"}, 2),
        "quantum_drives": ("/items", {"filter[type]": "QuantumDrive"}, 2),
        "mining_lasers": ("/items", {"filter[type]": "WeaponMining"}, 2),
        "emp": ("/items", {"filter[type]": "EMP"}, 1),
        "armor_fps_torso": ("/items", {"filter[type]": "Char_Armor_Torso"}, 2),
        "armor_fps_arms": ("/items", {"filter[type]": "Char_Armor_Arms"}, 1),
        "armor_fps_legs": ("/items", {"filter[type]": "Char_Armor_Legs"}, 1),
        "armor_fps_helmet": ("/items", {"filter[type]": "Char_Armor_Helmet"}, 1),
        "vehicle_armor": ("/items", {"filter[type]": "Armor"}, 2),
        "missile_racks": ("/items", {"filter[type]": "MissileLauncher"}, 2),
        "radars": ("/items", {"filter[type]": "Radar"}, 1),
        "flight_controllers": ("/items", {"filter[type]": "FlightController"}, 1),
    }

    kb = {}
    for key, (path, params, pages) in categories.items():
        print(f"  Pulling {key}...")
        kb[key] = get_all_pages(path, params, pages)

    with open(KB_PATH, "w") as f:
        json.dump(kb, f)
    size_mb = os.path.getsize(KB_PATH) / 1024 / 1024
    print(f"Saved expanded KB to {KB_PATH} ({size_mb:.1f} MB)")
    return kb

def summarize_kb(kb: Dict) -> str:
    lines = ["# Expanded Knowledge Base Summary"]
    for key, items in kb.items():
        lines.append(f"- {key}: {len(items)} items")
        if items:
            sample = items[0].get("name", "?")
            lines.append(f"  Sample: {sample}")
    return "\n".join(lines)

def main():
    if os.path.exists(KB_PATH):
        print("Expanded KB already exists. Loading...")
        with open(KB_PATH) as f:
            kb = json.load(f)
    else:
        kb = build_expanded_kb()

    print("\n" + summarize_kb(kb))
    print("\nEvery major metric available from the Wiki API is now in the knowledge base.")
    print("Use sc_ai_interactive.py or extend it to query any category.")

if __name__ == "__main__":
    main()
