#!/usr/bin/env python3
"""
Star Citizen AI — Ship Analysis + Live Update Function
- Analyzes all ships' stats and capabilities
- Provides an update function that re-pulls the entire absolute KB
  on every public live release (Wiki API is version-scoped to current live)
"""

from legacy_paths import legacy_path

import json
import os
import subprocess
import sys
from collections import Counter
from typing import Dict, Any, List

KB_PATH = legacy_path('sc_absolute_complete_kb.json')
BUILDER = legacy_path('sc_ai_absolute_complete_builder.py')

def load_kb() -> Dict[str, Any]:
    if not os.path.exists(KB_PATH):
        print("KB not found. Run the absolute builder first.")
        return {}
    with open(KB_PATH) as f:
        return json.load(f)

def analyze_ships(kb: Dict) -> str:
    ships = kb.get("ships", [])
    if not ships:
        return "No ships in knowledge base."

    lines = [f"# Ship Analysis ({len(ships)} ships)\n"]

    # Roles
    roles = Counter(s.get("role") or "Unknown" for s in ships)
    lines.append("## Roles")
    for role, count in roles.most_common(12):
        lines.append(f"- {role}: {count}")

    # Size classes
    sizes = Counter(str(s.get("size_class") or "Unknown") for s in ships)
    lines.append("\n## Size Classes")
    for sz, count in sizes.most_common():
        lines.append(f"- Size {sz}: {count}")

    # Extremes
    def top(key_func, n=5, label=""):
        sorted_s = sorted(ships, key=key_func, reverse=True)[:n]
        lines.append(f"\n## {label}")
        for s in sorted_s:
            val = key_func(s)
            lines.append(f"- {s.get('name')}: {val}")

    top(lambda s: s.get("cargo_capacity") or 0, label="Highest Cargo (SCU)")
    top(lambda s: (s.get("shield") or {}).get("hp") or 0, label="Highest Shield HP")
    top(lambda s: s.get("speed", {}).get("scm") or 0, label="Highest SCM Speed (m/s)")
    top(lambda s: s.get("power", {}).get("generation_segments") or 0, label="Highest Power Segments")

    lines.append("\n## Capability Notes")
    lines.append("- Fighters dominate the roster (Light/Medium/Heavy).")
    lines.append("- Freight and Expedition ships provide the bulk of cargo capacity.")
    lines.append("- Capital ships (Idris, Javelin) have extreme shield and cargo numbers.")
    lines.append("- Power segments and shield HP are key for combat loadout planning.")
    lines.append("- Use the interactive co-pilot for per-ship advice.")

    return "\n".join(lines)

def update_kb() -> str:
    """Re-pull the entire absolute knowledge base from the live Wiki API.
    This captures every public live release update for ships, items, and lore.
    """
    if not os.path.exists(BUILDER):
        return "Builder script not found."
    print("Updating absolute knowledge base from live Wiki API...")
    result = subprocess.run([sys.executable, BUILDER], capture_output=True, text=True)
    if result.returncode == 0:
        size = os.path.getsize(KB_PATH) / 1024 / 1024
        return f"Update complete. KB refreshed ({size:.1f} MB). All ships, items, and lore now reflect the current live version."
    else:
        return f"Update failed:\n{result.stderr[-500:]}"

def main():
    kb = load_kb()
    print(analyze_ships(kb))
    print("\n" + "="*60)
    print("To update on a live release, run: python3 sc_ai_ship_analysis_and_update.py --update")
    if "--update" in sys.argv:
        print(update_kb())

if __name__ == "__main__":
    main()
