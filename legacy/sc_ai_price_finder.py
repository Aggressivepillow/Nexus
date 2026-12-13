#!/usr/bin/env python3
"""
Star Citizen AI — Price & Best Deal Finder
Uses UEX public data for commodity prices and notes ship/item deal sources.
"""

import requests
from typing import List, Dict

UEX = "https://api.uexcorp.uk/2.0"

def get_commodity_prices() -> List[Dict]:
    try:
        r = requests.get(f"{UEX}/commodities", timeout=20)
        r.raise_for_status()
        return r.json().get("data", [])
    except Exception as e:
        print(f"UEX error: {e}")
        return []

def best_deal_commodity(name_query: str) -> str:
    commodities = get_commodity_prices()
    matches = [c for c in commodities if name_query.lower() in c.get("name", "").lower()]
    if not matches:
        return f"No commodity matching '{name_query}'."
    c = matches[0]
    return (
        f"**{c.get('name')}**\n"
        f"Buy avg: {c.get('price_buy')} aUEC/SCU\n"
        f"Sell avg: {c.get('price_sell')} aUEC/SCU\n"
        f"Available live: {bool(c.get('is_available_live'))}\n"
        "Best deals change with location — check UEX or in-game terminals for current lowest buy / highest sell."
    )

def best_deal_ship(name_query: str) -> str:
    # Ships are mostly pledge or in-game aUEC; UEX tracks some
    return (
        f"**{name_query}**\n"
        "Ship prices:\n"
        "- Pledge store: check robertsspaceindustries.com\n"
        "- In-game aUEC: varies by location and patch; use UEX vehicle sales or ask in-game.\n"
        "Tip: Many ships have loaners or are available for rent at certain stations."
    )

def main():
    print(best_deal_commodity("gold"))
    print("\n" + "="*40 + "\n")
    print(best_deal_ship("Gladius"))

if __name__ == "__main__":
    main()
