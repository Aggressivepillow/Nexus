#!/usr/bin/env python3
"""
Star Citizen AI — Comprehensive Game Knowledge Extractor
Pulls the deepest available parameters from the public Star Citizen Wiki API
across ships, components, weapons, missiles, shields, power systems, commodities,
locations, and more. Designed so an AI co-pilot has the full metric set.
"""

from legacy_paths import legacy_path

import json
import requests
from typing import Dict, Any, List, Optional

WIKI = "https://api.star-citizen.wiki/api"

def get(path: str, params: Optional[Dict] = None) -> Optional[Dict]:
    try:
        r = requests.get(f"{WIKI}{path}", params=params or {}, timeout=25)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        print(f"Error {path}: {e}")
        return None

def summarize_item(item: Dict) -> str:
    name = item.get("name", "?")
    size = item.get("size", "?")
    typ = item.get("type", "?")
    mfr = item.get("manufacturer", {}).get("name", "?")
    lines = [f"- {name} (S{size} {typ} by {mfr})"]

    # Missile deep fields
    if "missile" in item:
        m = item["missile"]
        lines.append(f"  Missile: signal={m.get('signal_type')} lock_time={m.get('lock_time')}s "
                     f"range={m.get('lock_range_min')}–{m.get('lock_range_max')}m angle={m.get('lock_angle')}° "
                     f"dmg={m.get('damage_total')} speed={m.get('flight',{}).get('speed')}m/s")

    # Shield deep fields
    if "shield" in item:
        s = item["shield"]
        lines.append(f"  Shield: hp={s.get('max_health')} regen={s.get('regen_rate')}/s "
                     f"delay_dmg={s.get('regen_delay',{}).get('damage')}s "
                     f"abs_phys={s.get('absorption',{}).get('physical',{}).get('max')}%")

    # Weapon deep fields
    if "vehicle_weapon" in item:
        w = item["vehicle_weapon"]
        dmg = w.get("damage", {})
        lines.append(f"  Weapon: alpha={dmg.get('alpha_total')} sustained60={dmg.get('sustained_60s')} "
                     f"speed={w.get('speed')} range={w.get('range')}")

    # Power plant
    if "power_plant" in item:
        p = item["power_plant"]
        lines.append(f"  PowerPlant: output={p.get('power_output')} distortion_resist={p.get('distortion_resistance')}")

    # Cooler
    if "cooler" in item:
        c = item["cooler"]
        lines.append(f"  Cooler: cooling_rate={c.get('cooling_rate')} power_draw={c.get('power_draw')}")

    # Quantum drive
    if "quantum_drive" in item:
        q = item["quantum_drive"]
        lines.append(f"  QD: speed={q.get('speed')} fuel_rate={q.get('fuel_rate')}")

    return "\n".join(lines)

def dump_category(title: str, item_type: str, limit: int = 4, size: Optional[int] = None) -> str:
    params = {"filter[type]": item_type, "page[size]": limit}
    if size is not None:
        params["filter[size]"] = size
    data = get("/items", params)
    if not data or not data.get("data"):
        return f"## {title}\n(no data)\n"
    lines = [f"## {title} (sample of {len(data['data'])})"]
    for it in data["data"]:
        lines.append(summarize_item(it))
    return "\n".join(lines) + "\n"

def dump_ship_full(name: str) -> str:
    data = get("/vehicles", {"filter[name]": name, "page[size]": 1, "include": "ports"})
    if not data or not data.get("data"):
        return f"## Ship: {name}\n(not found)\n"
    ship = data["data"][0]
    lines = [
        f"## Ship: {ship.get('name')}",
        f"Class: {ship.get('classification')} | Role: {ship.get('role')} | Size: {ship.get('size_class')}",
        f"Cargo: {ship.get('cargo_capacity')} SCU | Mass: {ship.get('mass_total')} kg | Crew: {ship.get('crew',{}).get('min')}",
        f"Speed SCM/NAV: {ship.get('speed',{}).get('scm')} / {ship.get('speed',{}).get('max')} m/s",
        f"Shield HP: {ship.get('shield',{}).get('hp')} | Face type: {ship.get('shield',{}).get('face_type')}",
        f"Power gen segments: {ship.get('power',{}).get('generation_segments')} | used_shields: {ship.get('power',{}).get('used_segments_shields')}",
        f"Cooling gen segments: {ship.get('cooling',{}).get('generation_segments')}",
        f"Health: {ship.get('health')} | Armor: {ship.get('armor',{}).get('health')}",
    ]
    return "\n".join(lines) + "\n"

def main():
    out = ["# Star Citizen Deep Game Knowledge Dump", "Source: Star Citizen Wiki API (game-file derived)\n"]

    # Ships
    out.append(dump_ship_full("Sabre"))
    out.append(dump_ship_full("Freelancer Max"))
    out.append(dump_ship_full("Gladius"))

    # Components & weapons
    out.append(dump_category("Missiles & Torpedoes", "Missile", 5))
    out.append(dump_category("Shields (S2)", "Shield", 4, size=2))
    out.append(dump_category("Shields (S3)", "Shield", 3, size=3))
    out.append(dump_category("Ship Weapons (Guns)", "WeaponGun", 4))
    out.append(dump_category("Power Plants", "PowerPlant", 3))
    out.append(dump_category("Coolers", "Cooler", 3))
    out.append(dump_category("Quantum Drives", "QuantumDrive", 3))

    # Other useful
    out.append(dump_category("Mining Lasers", "WeaponMining", 2))
    out.append(dump_category("EMP", "EMP", 2))

    report = "\n".join(out)
    print(report)

    # Also save to file
    with open(legacy_path('sc_deep_knowledge_dump.md'), "w") as f:
        f.write(report)
    print("\n\n=== Saved full dump to sc_deep_knowledge_dump.md ===")

if __name__ == "__main__":
    main()
