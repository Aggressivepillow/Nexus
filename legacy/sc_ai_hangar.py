#!/usr/bin/env python3
"""
Star Citizen AI — Persistent Hangar & Inventory
Store and query your ships, components, and items outside the game.
"""

from legacy_paths import legacy_path

import json
import os
from typing import Dict, List, Any

HANGAR_FILE = legacy_path('hangar_inventory.json')

def load_hangar() -> Dict:
    if os.path.exists(HANGAR_FILE):
        with open(HANGAR_FILE) as f:
            return json.load(f)
    return {"ships": [], "components": [], "items": [], "credits": 0}

def save_hangar(data: Dict):
    with open(HANGAR_FILE, "w") as f:
        json.dump(data, f, indent=2)

def add_ship(name: str, location: str = "Unknown") -> str:
    h = load_hangar()
    h["ships"].append({"name": name, "location": location, "components": []})
    save_hangar(h)
    return f"Added ship: {name} at {location}."

def add_component(ship_name: str, component: str, slot: str = "") -> str:
    h = load_hangar()
    for s in h["ships"]:
        if ship_name.lower() in s["name"].lower():
            s["components"].append({"name": component, "slot": slot})
            save_hangar(h)
            return f"Added {component} to {s['name']}."
    return f"Ship '{ship_name}' not found in hangar."

def add_item(name: str, quantity: int = 1, category: str = "misc") -> str:
    h = load_hangar()
    h["items"].append({"name": name, "quantity": quantity, "category": category})
    save_hangar(h)
    return f"Added {quantity}x {name}."

def set_credits(amount: int) -> str:
    h = load_hangar()
    h["credits"] = amount
    save_hangar(h)
    return f"Credits set to {amount:,} aUEC."

def show_hangar() -> str:
    h = load_hangar()
    lines = ["**Hangar & Inventory**"]
    lines.append(f"Credits: {h.get('credits', 0):,} aUEC")
    lines.append("\nShips:")
    if not h["ships"]:
        lines.append("  (none)")
    for s in h["ships"]:
        lines.append(f"  - {s['name']} @ {s.get('location', '?')}")
        for c in s.get("components", []):
            lines.append(f"      {c.get('slot', 'slot')}: {c['name']}")
    lines.append("\nItems:")
    if not h["items"]:
        lines.append("  (none)")
    for i in h["items"]:
        lines.append(f"  - {i['quantity']}x {i['name']} ({i.get('category', '')})")
    return "\n".join(lines)

def search_inventory(query: str) -> str:
    h = load_hangar()
    q = query.lower()
    results = []
    for s in h["ships"]:
        if q in s["name"].lower():
            results.append(f"Ship: {s['name']}")
        for c in s.get("components", []):
            if q in c["name"].lower():
                results.append(f"Component on {s['name']}: {c['name']}")
    for i in h["items"]:
        if q in i["name"].lower():
            results.append(f"Item: {i['quantity']}x {i['name']}")
    if not results:
        return f"Nothing matching '{query}' in hangar."
    return "**Search results**\n" + "\n".join(results)

def main():
    print(add_ship("Sabre", "Port Tressler"))
    print(add_component("Sabre", "FR-66 Shield", "Shield A"))
    print(add_component("Sabre", "VariPuck S3", "Nose Left"))
    print(add_item("Medpen", 5, "medical"))
    print(add_item("Arclight Pistol", 1, "fps"))
    print(set_credits(1250000))
    print("\n" + show_hangar())
    print("\n" + search_inventory("shield"))

if __name__ == "__main__":
    main()
