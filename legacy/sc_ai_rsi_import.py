#!/usr/bin/env python3
"""
Star Citizen AI — RSI Hangar Import
Imports ships and items from RSI hangar export JSON files
(produced by community browser extensions).
"""

from legacy_paths import legacy_path

import json
import os
from typing import Dict, List

HANGAR_FILE = legacy_path('hangar_inventory.json')

def load_hangar() -> Dict:
    if os.path.exists(HANGAR_FILE):
        with open(HANGAR_FILE) as f:
            return json.load(f)
    return {"ships": [], "components": [], "items": [], "credits": 0, "rsi_imported": False}

def save_hangar(data: Dict):
    with open(HANGAR_FILE, "w") as f:
        json.dump(data, f, indent=2)

def import_rsi_json(filepath: str) -> str:
    """Import a hangar export JSON from common community tools."""
    if not os.path.exists(filepath):
        return f"File not found: {filepath}"
    with open(filepath) as f:
        data = json.load(f)

    h = load_hangar()
    imported_ships = 0
    imported_items = 0

    # Handle different export formats
    ships = data.get("ships") or data.get("pledges") or data.get("hangar") or []
    if isinstance(ships, dict):
        ships = ships.get("ships", []) or list(ships.values())

    for entry in ships:
        if isinstance(entry, str):
            name = entry
        else:
            name = entry.get("name") or entry.get("ship") or entry.get("title") or "Unknown Ship"
        # Avoid duplicates
        if not any(s["name"].lower() == name.lower() for s in h["ships"]):
            h["ships"].append({"name": name, "location": "RSI Hangar", "components": [], "source": "rsi"})
            imported_ships += 1

    # Items / gear
    items = data.get("items") or data.get("gear") or []
    for entry in items:
        name = entry.get("name") if isinstance(entry, dict) else str(entry)
        if name and not any(i["name"].lower() == name.lower() for i in h["items"]):
            h["items"].append({"name": name, "quantity": 1, "category": "rsi", "source": "rsi"})
            imported_items += 1

    h["rsi_imported"] = True
    save_hangar(h)
    return f"Imported {imported_ships} ships and {imported_items} items from RSI export."

def rsi_status() -> str:
    h = load_hangar()
    rsi_ships = [s for s in h.get("ships", []) if s.get("source") == "rsi"]
    return (
        f"**RSI Link Status**\n"
        f"Imported from RSI: {h.get('rsi_imported', False)}\n"
        f"RSI ships in hangar: {len(rsi_ships)}\n"
        "To update: export your hangar with a browser extension (Open Hangar, Hangar Sync, or SC Hangar Exporter) "
        "and run the import on the JSON file."
    )

def main():
    print(rsi_status())
    # Demo with a fake export
    demo = {"ships": [{"name": "Gladius"}, {"name": "Freelancer MAX"}], "items": [{"name": "Medpen"}]}
    with open("/tmp/demo_hangar.json", "w") as f:
        json.dump(demo, f)
    print(import_rsi_json("/tmp/demo_hangar.json"))
    print(rsi_status())

if __name__ == "__main__":
    main()
