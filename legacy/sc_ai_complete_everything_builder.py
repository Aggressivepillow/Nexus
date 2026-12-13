#!/usr/bin/env python3
"""
Star Citizen AI — Complete Everything Knowledge Base Builder
Pulls every major category available from the Star Citizen Wiki API.
"""

from legacy_paths import legacy_path

import json
import os
import requests
from typing import Dict, Any, List, Optional

WIKI = "https://api.star-citizen.wiki/api"
KB_PATH = legacy_path('sc_complete_everything_kb.json')

def api(path: str, params: Optional[Dict] = None) -> Optional[Dict]:
    try:
        r = requests.get(f"{WIKI}{path}", params=params or {}, timeout=45)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        print(f"[API] {path}: {e}")
        return None

def get_all_pages(path: str, params: Dict, max_pages: int = 6) -> List[Dict]:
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

def build_complete_kb() -> Dict[str, Any]:
    print("Building COMPLETE knowledge base (all categories)...")

    categories = {
        # Core ships & components (already had, refreshed)
        "ships": ("/vehicles", {"sort": "name"}, 6),
        "weapons_ship": ("/items", {"filter[type]": "WeaponGun"}, 5),
        "weapons_fps": ("/items", {"filter[type]": "WeaponPersonal"}, 5),
        "shields": ("/items", {"filter[type]": "Shield"}, 3),
        "missiles": ("/items", {"filter[type]": "Missile"}, 3),
        "power_plants": ("/items", {"filter[type]": "PowerPlant"}, 3),
        "coolers": ("/items", {"filter[type]": "Cooler"}, 3),
        "quantum_drives": ("/items", {"filter[type]": "QuantumDrive"}, 3),

        # Previously missing ship systems
        "turrets": ("/items", {"filter[type]": "Turret"}, 3),
        "tractor_beams": ("/items", {"filter[type]": "TractorBeam"}, 2),
        "towing_beams": ("/items", {"filter[type]": "TowingBeam"}, 1),
        "salvage_heads": ("/items", {"filter[type]": "SalvageHead"}, 2),
        "salvage_modifiers": ("/items", {"filter[type]": "SalvageModifier"}, 2),
        "mining_modifiers": ("/items", {"filter[type]": "MiningModifier"}, 2),
        "jump_drives": ("/items", {"filter[type]": "JumpDrive"}, 2),
        "quantum_interdiction": ("/items", {"filter[type]": "QuantumInterdictionGenerator"}, 1),
        "self_destruct": ("/items", {"filter[type]": "SelfDestruct"}, 1),
        "ship_modules": ("/items", {"filter[type]": "Module"}, 3),
        "missile_racks": ("/items", {"filter[type]": "MissileLauncher"}, 3),
        "radars": ("/items", {"filter[type]": "Radar"}, 2),
        "flight_controllers": ("/items", {"filter[type]": "FlightController"}, 2),
        "emp": ("/items", {"filter[type]": "EMP"}, 1),
        "mining_lasers": ("/items", {"filter[type]": "WeaponMining"}, 2),

        # FPS gear
        "weapon_attachments": ("/items", {"filter[type]": "WeaponAttachment"}, 4),
        "fps_consumables": ("/items", {"filter[type]": "FPS_Consumable"}, 2),
        "armor_fps_torso": ("/items", {"filter[type]": "Char_Armor_Torso"}, 3),
        "armor_fps_arms": ("/items", {"filter[type]": "Char_Armor_Arms"}, 2),
        "armor_fps_legs": ("/items", {"filter[type]": "Char_Armor_Legs"}, 2),
        "armor_fps_helmet": ("/items", {"filter[type]": "Char_Armor_Helmet"}, 2),
        "clothing": ("/items", {"filter[type]": "Char_Clothing_Torso_1"}, 2),

        # World & other
        "locations": ("/locations", {}, 4),
        "commodities": ("/commodities", {}, 3),
        "missions": ("/missions", {}, 3),
        "factions": ("/factions", {}, 2),
        "blueprints": ("/blueprints", {}, 2),
        "vehicle_armor": ("/items", {"filter[type]": "Armor"}, 3),
    }

    kb = {}
    for key, (path, params, pages) in categories.items():
        print(f"  Pulling {key}...")
        kb[key] = get_all_pages(path, params, pages)

    with open(KB_PATH, "w") as f:
        json.dump(kb, f)
    size_mb = os.path.getsize(KB_PATH) / 1024 / 1024
    print(f"\nSaved COMPLETE KB to {KB_PATH} ({size_mb:.1f} MB)")
    return kb

def summarize(kb: Dict) -> str:
    lines = ["# Complete Knowledge Base Summary"]
    total = 0
    for key, items in sorted(kb.items()):
        count = len(items)
        total += count
        sample = items[0].get("name", "?") if items else "—"
        lines.append(f"- {key}: {count}  (sample: {sample})")
    lines.append(f"\nTotal items across all categories: {total}")
    return "\n".join(lines)

def main():
    kb = build_complete_kb()
    print("\n" + summarize(kb))
    print("\nAll major Wiki API categories are now included.")

if __name__ == "__main__":
    main()
