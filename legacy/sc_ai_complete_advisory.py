#!/usr/bin/env python3
"""
Star Citizen AI — Complete Knowledge + Expanded Advisory System
Pulls practical full data, persists KB to disk, and generates richer advice
for ships, weapons, armor, and loadouts. Ready for voice output.
"""

from legacy_paths import legacy_path

import json
import os
import requests
from typing import Dict, Any, List, Optional

WIKI = "https://api.star-citizen.wiki/api"
KB_PATH = legacy_path('sc_full_knowledge_base.json')

def api(path: str, params: Optional[Dict] = None) -> Optional[Dict]:
    try:
        r = requests.get(f"{WIKI}{path}", params=params or {}, timeout=30)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        print(f"[API] {path}: {e}")
        return None

def get_all_pages(path: str, params: Dict, max_pages: int = 4) -> List[Dict]:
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

def build_and_save_kb() -> Dict[str, Any]:
    if os.path.exists(KB_PATH):
        print("Loading existing KB from disk...")
        with open(KB_PATH) as f:
            return json.load(f)

    print("Building new knowledge base (this may take a minute)...")
    kb = {
        "ships": get_all_pages("/vehicles", {"sort": "name"}, 4),
        "weapons_ship": get_all_pages("/items", {"filter[type]": "WeaponGun"}, 3),
        "weapons_fps": get_all_pages("/items", {"filter[type]": "WeaponPersonal"}, 3),
        "shields": get_all_pages("/items", {"filter[type]": "Shield"}, 2),
        "missiles": get_all_pages("/items", {"filter[type]": "Missile"}, 2),
        "armor_fps": get_all_pages("/items", {"filter[type]": "Char_Armor_Torso"}, 2),
    }
    with open(KB_PATH, "w") as f:
        json.dump(kb, f)
    print(f"Saved KB to {KB_PATH} ({os.path.getsize(KB_PATH)/1024/1024:.1f} MB)")
    return kb

# ---------------------------------------------------------------------------
# Expanded Advice Logic
# ---------------------------------------------------------------------------

def advise_weapon(name_query: str, kb: Dict) -> str:
    matches = []
    for cat, label in [("weapons_ship", "Ship"), ("weapons_fps", "FPS")]:
        for w in kb.get(cat, []):
            if name_query.lower() in w.get("name", "").lower():
                matches.append((w, label))
    if not matches:
        return f"No match for '{name_query}'. Try 'Repeater', 'Cannon', 'Pistol', 'Rifle'."

    w, typ = matches[0]
    lines = [f"**{w.get('name')}** — {typ} weapon, Size {w.get('size')}, {w.get('manufacturer',{}).get('name','?')}"]

    if vw := w.get("vehicle_weapon"):
        dmg = vw.get("damage", {})
        alpha = dmg.get("alpha_total") or 0
        sustained = dmg.get("sustained_60s") or 0
        rng = vw.get("range") or 0
        lines.append(f"Damage: alpha {alpha:.0f}, sustained 60s {sustained:.0f}")
        lines.append(f"Range ~{rng} m")
        if rng > 2500:
            lines.append("→ Strong long-range candidate. Pair with high-velocity ammo or optics if available.")
        elif rng > 1200:
            lines.append("→ Solid medium-range weapon. Good balance for most combat.")
        else:
            lines.append("→ Best at close/medium range. High alpha favors burst trades.")
        if alpha > sustained * 0.4:
            lines.append("Tip: Favors alpha strikes / peek shots over continuous fire.")
        else:
            lines.append("Tip: Better for sustained pressure.")

    if w.get("type") == "WeaponPersonal":
        lines.append("FPS tip: Check for silencer, optic, and underbarrel attachment points for stealth or long-range builds.")
        lines.append("Many personal weapons support range-extending optics or suppressed barrels.")

    lines.append("Use this data when planning loadouts or comparing against other weapons in the knowledge base.")
    return "\n".join(lines)

def advise_ship(name_query: str, kb: Dict) -> str:
    matches = [s for s in kb.get("ships", []) if name_query.lower() in s.get("name", "").lower()]
    if not matches:
        return f"No ship matching '{name_query}'."
    s = matches[0]
    cargo = s.get("cargo_capacity") or 0
    shield = s.get("shield", {}).get("hp") or 0
    power = s.get("power", {}).get("generation_segments") or 0
    scm = s.get("speed", {}).get("scm") or 0
    role = s.get("role") or "unknown"

    lines = [
        f"**{s.get('name')}** — {role}",
        f"Cargo: {cargo} SCU | Shield HP: {shield} | Power segments: {power} | SCM speed: {scm} m/s",
    ]
    if cargo > 50:
        lines.append("Hauling tip: Prioritize shields and thrusters. Consider defensive components over pure weapons.")
    if "Fighter" in role or "Interceptor" in role:
        lines.append("Combat tip: Balance power between weapons and shields. Higher SCM helps in dogfights.")
    if shield > 50000:
        lines.append("Tanky profile: Can absorb a lot before needing to disengage. Watch power draw on shields.")
    lines.append("Full metrics (power usage, hardpoints, etc.) are in the knowledge base for deeper loadout planning.")
    return "\n".join(lines)

def main():
    kb = build_and_save_kb()
    print("\n=== Expanded Advice Examples ===")
    print(advise_ship("Sabre", kb))
    print()
    print(advise_weapon("Repeater", kb))
    print()
    print(advise_weapon("Sniper", kb))

if __name__ == "__main__":
    main()
