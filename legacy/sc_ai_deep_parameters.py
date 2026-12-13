#!/usr/bin/env python3
"""
Star Citizen AI Co-Pilot — Deep Parameters Prototype
Goes deep on game systems: missiles (lock ranges/times), shields, power, weapons, etc.
Uses the public Star Citizen Wiki API for detailed component and ship data.
"""

import requests
from typing import Dict, Any, Optional, List

WIKI_BASE = "https://api.star-citizen.wiki/api"

def wiki_get(path: str, params: Optional[Dict] = None) -> Optional[Dict]:
    try:
        resp = requests.get(f"{WIKI_BASE}{path}", params=params or {}, timeout=20)
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        print(f"API error on {path}: {e}")
        return None

def get_ship_detailed(ship_name: str) -> Optional[Dict[str, Any]]:
    data = wiki_get("/vehicles", {"filter[name]": ship_name, "page[size]": 1, "include": "ports"})
    if data and data.get("data"):
        return data["data"][0]
    return None

def get_items_by_type(item_type: str, size: Optional[int] = None, limit: int = 5) -> List[Dict]:
    params = {"filter[type]": item_type, "page[size]": limit}
    if size:
        params["filter[size]"] = size
    data = wiki_get("/items", params)
    return data.get("data", []) if data else []

def extract_missile_stats(missile: Dict) -> str:
    m = missile.get("missile", {})
    flight = m.get("flight", {})
    return (
        f"  {missile.get('name')} (S{missile.get('size')}, {m.get('signal_type', '?')} tracking)\n"
        f"    Lock: {m.get('lock_time', '?')}s | Range: {m.get('lock_range_min', '?')}–{m.get('lock_range_max', '?')} m | Angle: {m.get('lock_angle', '?')}°\n"
        f"    Speed: {flight.get('speed', '?')} m/s | Damage: {m.get('damage_total', '?')} | Explosion: {m.get('explosion_radius_max', '?')} m"
    )

def extract_shield_stats(shield: Dict) -> str:
    s = shield.get("shield", {})
    return (
        f"  {shield.get('name')} (S{shield.get('size')})\n"
        f"    HP: {s.get('max_health', '?')} | Regen: {s.get('regen_rate', '?')}/s | Delay after damage: {s.get('regen_delay', {}).get('damage', '?')}s\n"
        f"    Absorption (phys/energy): {s.get('absorption', {}).get('physical', {}).get('max', '?')}% / {s.get('absorption', {}).get('energy', {}).get('max', '?')}%"
    )

def deep_combat_report(ship_name: str, situation: str = "under missile lock") -> str:
    ship = get_ship_detailed(ship_name)
    if not ship:
        return f"Could not retrieve data for {ship_name}."

    lines = [
        f"=== Deep Combat / Ship Systems Report: {ship.get('name', ship_name)} ===",
        f"Situation: {situation}",
        f"Shield HP (ship): {ship.get('shield', {}).get('hp', 'N/A')}",
        f"Power generation segments: {ship.get('power', {}).get('generation_segments', 'N/A')}",
        f"Cooling generation segments: {ship.get('cooling', {}).get('generation_segments', 'N/A')}",
        "",
        "--- Sample Missile Data (from Wiki) ---"
    ]

    missiles = get_items_by_type("Missile", limit=3)
    for m in missiles:
        lines.append(extract_missile_stats(m))

    lines.append("\n--- Sample Shield Data (S2) ---")
    shields = get_items_by_type("Shield", size=2, limit=3)
    for s in shields:
        lines.append(extract_shield_stats(s))

    lines.extend([
        "",
        "--- Advice Framework ---",
        "• Missile lock: Compare your equipped missiles' lock_range_max / lock_time against current distance and target signature.",
        "• Shields: Higher power pips reduce regen delay and increase regen rate. Prioritize faces under fire.",
        "• Power: Total segments are limited; weapons + shields + thrusters compete. Balance for the fight or dump to thrusters to disengage.",
        "• Full AI version would match your exact equipped components (via loadout or user description) against these parameters for precise recommendations.",
        "",
        "Data source: Star Citizen Wiki API (game-file derived, version-scoped)."
    ])
    return "\n".join(lines)

def main():
    print(deep_combat_report("Sabre", "under missile lock, shields ~40%, want to disengage"))
    print("\n" + "="*70 + "\n")
    print(deep_combat_report("Freelancer Max", "hauling but need defensive loadout tips"))

if __name__ == "__main__":
    main()
