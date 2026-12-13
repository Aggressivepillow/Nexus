#!/usr/bin/env python3
"""
Star Citizen AI Co-Pilot Prototype
Demonstrates circumstance-aware suggestions for:
1. Hauling / Trading routes
2. Combat & Ship Systems (shields, power, missiles)

Uses public Star Citizen Wiki API where possible.
UEX requires an API token (see notes).
"""

import json
import requests
from typing import Dict, Any, Optional

WIKI_BASE = "https://api.star-citizen.wiki/api"

def get_ship_data(ship_name: str) -> Optional[Dict[str, Any]]:
    """Fetch basic ship data from Wiki API."""
    try:
        resp = requests.get(
            f"{WIKI_BASE}/vehicles",
            params={"filter[name]": ship_name, "page[size]": 1},
            timeout=15
        )
        resp.raise_for_status()
        data = resp.json()
        if data.get("data"):
            return data["data"][0]
    except Exception as e:
        print(f"Wiki API error: {e}")
    return None

def suggest_hauling(context: Dict[str, Any]) -> str:
    """
    Hauling suggestion flow.
    In a full version this would query UEX /commodities_routes.
    """
    location = context.get("location", "unknown")
    ship = context.get("ship", "unknown")
    cargo = context.get("cargo_scu", 0)
    prefs = context.get("preferences", "profit")

    # Placeholder / example routes (replace with real UEX call)
    example_routes = [
        {
            "commodity": "Agricultural Supplies",
            "buy": "Port Tressler",
            "sell": "Area18",
            "profit_per_scu": 4200,
            "notes": "Short, reliable, good for beginners"
        },
        {
            "commodity": "Processed Food",
            "buy": "New Babbage",
            "sell": "Orison",
            "profit_per_scu": 5100,
            "notes": "Slightly longer, higher margin"
        }
    ]

    ship_info = get_ship_data(ship)
    cargo_note = f"Your {ship} cargo capacity (from Wiki): {ship_info.get('cargo_capacity', cargo)} SCU" if ship_info else f"Using provided cargo: {cargo} SCU"

    lines = [
        f"**Hauling suggestions** (context: at {location}, {ship}, prefer {prefs})",
        cargo_note,
        "",
        "Top example routes (community data — verify in-game):"
    ]
    for i, r in enumerate(example_routes, 1):
        total = r["profit_per_scu"] * min(cargo, 66)  # rough
        lines.append(f"{i}. {r['commodity']}: {r['buy']} → {r['sell']}  |  ~{r['profit_per_scu']:,} aUEC/SCU  |  est. {total:,.0f} aUEC  |  {r['notes']}")

    lines.append("\n*Note: Real implementation pulls live prices/routes from UEX API (token required).*")
    return "\n".join(lines)

def suggest_combat(context: Dict[str, Any]) -> str:
    """
    Combat / ship systems suggestion flow.
    Uses Wiki data for shields, missiles, power where available.
    """
    ship = context.get("ship", "unknown")
    situation = context.get("situation", "general combat")
    goal = context.get("goal", "survive / disengage")

    ship_info = get_ship_data(ship)
    ship_summary = ""
    if ship_info:
        shield_hp = ship_info.get("shield", {}).get("hp", "N/A")
        power_gen = ship_info.get("power", {}).get("generation_segments", "N/A")
        ship_summary = f"Ship data: Shield HP ~{shield_hp}, Power generation segments: {power_gen}"

    # Example advice structure
    lines = [
        f"**Combat & ship control suggestions** (ship: {ship}, situation: {situation}, goal: {goal})",
        ship_summary or "No detailed ship data retrieved.",
        "",
        "Practical advice:",
        "- Shields: If under fire, prioritize power pips to shields for faster regen. Check face damage and rebalance if one side is dropping.",
        "- Power: In SCM mode allocate more to weapons + shields for combat; switch to thrusters if you need to disengage quickly.",
        "- Missiles: Use countermeasures (flares/chaff) when lock tone is solid. Break line-of-sight or go cold if possible. Wiki has per-missile lock range/time data for precise advice.",
        "- Loadout tip: Prefer balanced power draw components so you can keep shields and weapons online simultaneously.",
        "",
        "*Full version would pull exact current missile lock stats, shield absorption numbers, and power segment usage from Wiki + your described loadout, then give numbered recommendations.*"
    ]
    return "\n".join(lines)

def main():
    print("=== Star Citizen AI Co-Pilot Prototype ===\n")

    # Example 1: Hauling
    hauling_ctx = {
        "location": "Port Tressler",
        "ship": "Freelancer Max",
        "cargo_scu": 66,
        "preferences": "profit over speed, Red Wind style"
    }
    print(suggest_hauling(hauling_ctx))
    print("\n" + "="*60 + "\n")

    # Example 2: Combat
    combat_ctx = {
        "ship": "Sabre",
        "situation": "under missile lock, shields at ~40%",
        "goal": "disengage safely"
    }
    print(suggest_combat(combat_ctx))

    print("\n--- Next steps ---")
    print("1. Add your UEX API token and replace the placeholder routes with a real /commodities_routes call.")
    print("2. Expand combat advice with actual component queries (shields, missiles).")
    print("3. Wrap this in a chat loop or FastAPI endpoint.")
    print("4. Test against real in-game sessions.")

if __name__ == "__main__":
    main()
