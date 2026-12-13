#!/usr/bin/env python3
"""
Star Citizen AI — Master Project
Unified co-pilot prototype + full knowledge base generator.

Covers:
- Hauling / trading suggestions (UEX-ready)
- Combat & ship systems (shields, power, missiles)
- Deep parameters for ships, weapons, armor (vehicle + FPS)
- Comprehensive dumps from Star Citizen Wiki API

One file to rule them all.
"""

from legacy_paths import legacy_path

import json
import requests
from typing import Dict, Any, List, Optional

WIKI = "https://api.star-citizen.wiki/api"

def api(path: str, params: Optional[Dict] = None) -> Optional[Dict]:
    try:
        r = requests.get(f"{WIKI}{path}", params=params or {}, timeout=30)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        print(f"[API] {path} failed: {e}")
        return None

# ---------------------------------------------------------------------------
# Knowledge Extraction
# ---------------------------------------------------------------------------

def extract_ship_summary(ship: Dict) -> str:
    return (
        f"{ship.get('name')} | {ship.get('role','?')} | "
        f"Cargo {ship.get('cargo_capacity','?')} SCU | "
        f"Shield {ship.get('shield',{}).get('hp','?')} | "
        f"Power segments {ship.get('power',{}).get('generation_segments','?')} | "
        f"SCM {ship.get('speed',{}).get('scm','?')} m/s"
    )

def extract_item_summary(item: Dict) -> str:
    name = item.get("name", "?")
    size = item.get("size", "?")
    typ = item.get("type", "?")
    mfr = item.get("manufacturer", {}).get("name", "?")
    extra = []
    if m := item.get("missile"):
        extra.append(f"lock {m.get('lock_time')}s / {m.get('lock_range_max')}m")
    if s := item.get("shield"):
        extra.append(f"HP {s.get('max_health')} regen {s.get('regen_rate')}")
    if w := item.get("vehicle_weapon"):
        extra.append(f"alpha {w.get('damage',{}).get('alpha_total')}")
    return f"{name} (S{size} {typ} / {mfr})" + (f" — {', '.join(extra)}" if extra else "")

def generate_full_knowledge_dump(max_ships: int = 30, items_per_type: int = 6) -> str:
    lines = ["# Star Citizen Master Knowledge Base", "Generated from Star Citizen Wiki API\n"]

    # Ships
    lines.append("## Ships (sample)")
    ships_data = api("/vehicles", {"page[size]": max_ships, "sort": "name"})
    if ships_data and ships_data.get("data"):
        for s in ships_data["data"]:
            lines.append(f"- {extract_ship_summary(s)}")
    else:
        lines.append("(ship list unavailable)")

    # Item categories
    categories = [
        ("Missiles & Torpedoes", "Missile"),
        ("Ship Shields", "Shield"),
        ("Ship Weapons (Guns)", "WeaponGun"),
        ("Power Plants", "PowerPlant"),
        ("Coolers", "Cooler"),
        ("Quantum Drives", "QuantumDrive"),
        ("FPS Weapons", "WeaponPersonal"),
        ("FPS Armor", "Char_Armor_Torso"),  # representative; full armor uses multiple types
        ("Vehicle Armor", "Armor"),
    ]

    for title, typ in categories:
        lines.append(f"\n## {title}")
        data = api("/items", {"filter[type]": typ, "page[size]": items_per_type})
        if data and data.get("data"):
            for it in data["data"]:
                lines.append(f"- {extract_item_summary(it)}")
        else:
            lines.append("(none retrieved)")

    lines.append("\n---\nThis dump is a practical starting knowledge base. "
                 "Extend the extractor to paginate fully or add more types (all Char_Armor_*, mining, salvage, etc.).")
    return "\n".join(lines)

# ---------------------------------------------------------------------------
# Suggestion Engines (Hauling + Combat)
# ---------------------------------------------------------------------------

def suggest_hauling(ctx: Dict) -> str:
    ship = ctx.get("ship", "unknown")
    location = ctx.get("location", "unknown")
    cargo = ctx.get("cargo_scu", 0)
    # Real version: call UEX here
    return (
        f"**Hauling suggestions** for {ship} at {location} ({cargo} SCU)\n"
        "- Example route 1: Agricultural Supplies — short, reliable\n"
        "- Example route 2: Processed Food — higher margin\n"
        "*Plug in UEX token for live prices/routes.*"
    )

def suggest_combat(ctx: Dict) -> str:
    ship = ctx.get("ship", "unknown")
    situation = ctx.get("situation", "combat")
    # Can be extended to pull exact missile/shield stats
    return (
        f"**Combat / ship systems advice** for {ship} ({situation})\n"
        "- Shields: prioritize power for regen; watch face damage.\n"
        "- Power: balance weapons/shields/thrusters or dump to thrusters to disengage.\n"
        "- Missiles: use lock range/time data from knowledge base to decide when to break or flare.\n"
        "*Deep knowledge dump contains the exact metrics.*"
    )

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    print("=== Star Citizen AI Master Project ===\n")

    # 1. Generate knowledge dump
    print("Generating knowledge base...")
    dump = generate_full_knowledge_dump()
    with open(legacy_path('sc_master_knowledge_base.md'), "w") as f:
        f.write(dump)
    print("Saved → sc_master_knowledge_base.md\n")
    print(dump[:1500] + "\n... (truncated for console)\n")

    # 2. Demo suggestions
    print("=== Demo Suggestions ===")
    print(suggest_hauling({"ship": "Freelancer Max", "location": "Port Tressler", "cargo_scu": 120}))
    print()
    print(suggest_combat({"ship": "Sabre", "situation": "under missile lock, shields 40%"}))

    print("\n=== Project Files ===")
    print("- sc_ai_full_knowledge_extractor.py (previous deep extractor)")
    print("- sc_ai_deep_parameters.py")
    print("- sc_ai_prototype.py")
    print("- sc_master_knowledge_base.md (this run)")
    print("- Star_Citizen_AI_Project_Outline.md")
    print("- Star_Citizen_AI_Features_and_Architecture.md")
    print("\nAll combined into one coherent project. Extend the dump functions for full pagination or more types.")

if __name__ == "__main__":
    main()
