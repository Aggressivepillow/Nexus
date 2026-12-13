#!/usr/bin/env python3
"""
Star Citizen AI — Absolute Complete Knowledge Base
Pulls EVERY item type from the Wiki API, including minor and non-gameplay categories.
"""

from legacy_paths import legacy_path

import json
import os
import requests
from typing import Dict, Any, List, Optional

WIKI = "https://api.star-citizen.wiki/api"
KB_PATH = legacy_path('sc_absolute_complete_kb.json')

def api(path: str, params: Optional[Dict] = None) -> Optional[Dict]:
    try:
        r = requests.get(f"{WIKI}{path}", params=params or {}, timeout=50)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        print(f"[API] {path}: {e}")
        return None

def get_all_pages(path: str, params: Dict, max_pages: int = 8) -> List[Dict]:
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

def get_all_item_types() -> List[str]:
    data = api("/items/filters")
    if data and "filters" in data and "type" in data["filters"]:
        return sorted([t.get("value") for t in data["filters"]["type"] if t.get("value")])
    return []

def build_absolute_kb() -> Dict[str, Any]:
    print("Building ABSOLUTE COMPLETE knowledge base (every item type)...")
    types = get_all_item_types()
    print(f"Found {len(types)} item types")

    kb = {}
    # Also pull non-item endpoints
    extra = {
        "ships": ("/vehicles", {"sort": "name"}, 10),
        "locations": ("/locations", {}, 45),
        "commodities": ("/commodities", {}, 4),
        "missions": ("/missions", {}, 40),
        "factions": ("/factions", {}, 3),
        "blueprints": ("/blueprints", {}, 3),
        "galactapedia": ("/galactapedia", {}, 30),
        "comm_links": ("/comm-links", {}, 130),
    }
    for key, (path, params, pages) in extra.items():
        print(f"  Pulling {key}...")
        kb[key] = get_all_pages(path, params, pages)

    # Every item type
    for typ in types:
        print(f"  Pulling items type={typ}...")
        kb[f"items_{typ}"] = get_all_pages("/items", {"filter[type]": typ}, 4)

    with open(KB_PATH, "w") as f:
        json.dump(kb, f)
    size_mb = os.path.getsize(KB_PATH) / 1024 / 1024
    print(f"\nSaved ABSOLUTE KB to {KB_PATH} ({size_mb:.1f} MB)")
    return kb

def summarize(kb: Dict) -> str:
    lines = ["# Absolute Complete Knowledge Base"]
    total = 0
    for key in sorted(kb.keys()):
        count = len(kb[key])
        total += count
        lines.append(f"- {key}: {count}")
    lines.append(f"\nGrand total entries: {total}")
    return "\n".join(lines)

def main():
    kb = build_absolute_kb()
    print("\n" + summarize(kb))

if __name__ == "__main__":
    main()
