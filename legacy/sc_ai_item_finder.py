#!/usr/bin/env python3
"""
Star Citizen AI — Item Finder
Answer questions like:
- Highest per-shot damage weapon
- Stealth combat armor
- Best shield regen
- etc.
"""

from legacy_paths import legacy_path

import json
from typing import Dict, Any, List

KB_PATH = legacy_path('sc_absolute_complete_kb.json')

def load_kb() -> Dict[str, Any]:
    with open(KB_PATH) as f:
        return json.load(f)

def find_highest_alpha_weapon(kb: Dict, limit: int = 5) -> str:
    weapons = kb.get("items_WeaponGun", [])
    scored = []
    for w in weapons:
        vw = w.get("vehicle_weapon") or {}
        alpha = (vw.get("damage") or {}).get("alpha_total") or 0
        if alpha > 0:
            shops = w.get("shops") or []
            shop_names = [s.get("name") for s in shops[:2]] if shops else ["check in-game"]
            scored.append((alpha, w.get("name"), w.get("size"), shop_names))
    scored.sort(reverse=True)
    lines = ["**Highest per-shot (alpha) damage weapons**"]
    for alpha, name, size, shops in scored[:limit]:
        lines.append(f"- {name} (S{size}): alpha {alpha:.0f} — available at {', '.join(shops)}")
    return "\n".join(lines)

def find_stealth_armor(kb: Dict, limit: int = 5) -> str:
    # Look for light armor or names containing stealth/light
    candidates = []
    for key in ["items_Char_Armor_Torso", "items_Char_Armor_Arms", "items_Char_Armor_Legs", "items_Char_Armor_Helmet"]:
        for a in kb.get(key, []):
            name = a.get("name", "").lower()
            classification = (a.get("classification") or "").lower()
            if any(k in name or k in classification for k in ["stealth", "light", "infil", "ghost"]):
                shops = a.get("shops") or []
                shop_names = [s.get("name") for s in shops[:2]] if shops else ["loot / check vendors"]
                candidates.append((a.get("name"), key.split("_")[-1], shop_names))
    lines = ["**Stealth / light combat armor options**"]
    for name, slot, shops in candidates[:limit]:
        lines.append(f"- {name} ({slot}): {', '.join(shops)}")
    if not candidates:
        lines.append("No explicit 'stealth' tagged armor found. Light armor sets are the practical stealth choice.")
    return "\n".join(lines)

def find_best_regen_shield(kb: Dict, limit: int = 5) -> str:
    shields = kb.get("items_Shield", [])
    scored = []
    for s in shields:
        sh = s.get("shield") or {}
        regen = sh.get("regen_rate") or 0
        if regen > 0:
            shops = s.get("shops") or []
            shop_names = [sh.get("name") for sh in shops[:2]] if shops else ["check vendors"]
            scored.append((regen, s.get("name"), s.get("size"), shop_names))
    scored.sort(reverse=True)
    lines = ["**Highest regen shields**"]
    for regen, name, size, shops in scored[:limit]:
        lines.append(f"- {name} (S{size}): {regen}/s regen — {', '.join(shops)}")
    return "\n".join(lines)

def main():
    kb = load_kb()
    print(find_highest_alpha_weapon(kb))
    print("\n" + "="*50 + "\n")
    print(find_stealth_armor(kb))
    print("\n" + "="*50 + "\n")
    print(find_best_regen_shield(kb))

if __name__ == "__main__":
    main()
