#!/usr/bin/env python3
"""
Star Citizen AI — Additional Gameplay Systems
Racing, medical depth, data running, fuel management, boarding,
base building, mission-giver reputation, insurance, group play, events.
"""

def racing_advice() -> str:
    return """
**Racing / Time Trials**
- Lightweight fighters and dedicated racers (Razor, M50, Herald) excel.
- Prioritize low mass, high SCM/NAV speed, and strong coolers.
- Learn the circuit: quantum to the start, then stay in NAV or high SCM.
- Practice power management — engines over weapons.
- Check event schedule for official time trials and rewards.
"""

def medical_depth() -> str:
    return """
**Medical Gameplay Depth**
- Injury tiers: minor (medpen), moderate (medical bed), severe (hospital / Apollo / Carrack).
- Ships with medical beds: Cutlass Red, Apollo, Carrack, 890 Jump, etc.
- Respond to medical beacons for reputation and pay.
- Carry trauma kits and extra medpens.
- Some injuries require a proper medical facility — plan your route.
"""

def data_running() -> str:
    return """
**Data Running / Hacking**
- Stay mobile while the hack or transfer runs.
- Smaller, faster ships reduce exposure time.
- Higher-tier data pays more but increases detection risk.
- Have an escape route planned before you start.
- Check mobiGlas for current data contracts.
"""

def fuel_management() -> str:
    return """
**Fuel Management**
- Quantum fuel is for jumps; hydrogen is for normal flight.
- Long trips need planned refuel stops at major stations or rest stops.
- Some ships can scoop hydrogen in atmosphere or near stars/gas giants.
- Keep a reserve — don’t arrive at a destination on empty.
- Stations: Port Tressler, Everus Harbor, Baijini Point, Seraphim, etc.
"""

def boarding_advice() -> str:
    return """
**Boarding & FPS Ship Combat**
- Disable engines or shields first if possible.
- Use FPS weapons that can threaten ship components (railguns, explosives).
- Defend key rooms: bridge, engineering, life support.
- Boarding is high risk — have an exit plan and medical support.
- Coordinate with crew if multi-crew.
"""

def base_building() -> str:
    return """
**Base Building / Outposts** (expanding)
- Early construction needs materials hauled by cargo ships.
- Larger ships (Hull series, Caterpillar, C2) help move building supplies.
- Watch for future outpost mechanics and required resources.
- Location security matters — build in safer systems first.
"""

def mission_giver_rep() -> str:
    return """
**Mission Giver Reputation**
- Individual NPCs and factions track standing separately from general rank.
- Higher standing unlocks better contracts from that giver.
- Completing chains of missions for the same giver improves rewards.
- Check the mission description for the giver name and focus on favorites.
"""

def insurance_economy() -> str:
    return """
**Insurance & Claim Economy**
- Standard claims have a timer; expedited claims cost extra.
- Loadout insurance (when available) protects upgraded components.
- Permanent loss is rare but possible in some edge cases.
- After a claim, re-equip preferred components from your hangar inventory.
- Note claim times in the co-pilot for planning.
"""

def group_gameplay() -> str:
    return """
**Group / Org Gameplay**
- Share roles: pilot, gunner, engineer, medic.
- Use the multi-crew state file or voice to coordinate.
- Org missions and shared objectives pay better with coordination.
- Wing tactics: one ship draws fire while others focus damage or support.
"""

def event_content() -> str:
    return """
**Seasonal / Event Content**
- Invictus Launch Week: military ships and demos.
- IAE (Intergalactic Aerospace Expo): major ship sale and free flights.
- Luminalia: holiday events and cosmetics.
- Check RSI site or in-game news for current event schedules and rewards.
- Free-fly periods are good for testing ships before purchase.
"""

def all_systems() -> str:
    return "\n".join([
        racing_advice(),
        medical_depth(),
        data_running(),
        fuel_management(),
        boarding_advice(),
        base_building(),
        mission_giver_rep(),
        insurance_economy(),
        group_gameplay(),
        event_content(),
    ])

def main():
    print(all_systems())

if __name__ == "__main__":
    main()
