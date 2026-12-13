#!/usr/bin/env python3
"""
Star Citizen AI — Ship Maintenance Systems Knowledge
Summarizes repair, engineering, component wear, and field maintenance.
"""

def maintenance_overview() -> str:
    return """
**Ship Maintenance Systems (Current Understanding)**

**Engineering Gameplay**
- Engineering terminals let you monitor component health, power distribution, and resource networks.
- First major implementation arrived around Alpha 4.5 with fuses, component damage, fires, and heat.
- Life Support (LS) is currently the main tracked resource.

**Component Damage & Wear**
- Damage transfers from hull impacts to nearby components and their subcomponents.
- Subcomponents (coolant rods, fuses, etc.) are size-class universal — parts can be swapped between ships.
- Wear and tear system is planned/coming: neglected components lose efficiency and eventually fail.
- Overheating or direct damage can start fires.

**Repair Options**
- Field repair: Cambio SRT tool or Multitool with Cambio-Lite attachment + RMC (Recycled Material Composite).
- Single-seaters have limited auto-repair via MFD to reach a station.
- Size 1–2 components can be swapped in flight; Size 3–4 require a hangar.
- Station hangars and certain ships (Idris, Polaris, Carrack, 890 Jump, etc.) offer full repair/refuel/rearm services using RMC, fuel, and ammo.

**Practical Tips**
- Always carry a repair tool and some RMC.
- After combat, check engineering terminal for damaged components.
- Power down a failing component, replace subcomponents if possible, then power it back on.
- Full wear system is still expanding — monitor component health regularly.
"""

def maintenance_for_ship(ship: str = "") -> str:
    base = maintenance_overview()
    if ship:
        base += f"\nFor {ship}: Use the engineering terminal (if equipped) and prioritize shields, power plant, and coolers after engagements."
    return base

def main():
    print(maintenance_overview())

if __name__ == "__main__":
    main()
