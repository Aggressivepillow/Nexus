#!/usr/bin/env python3
"""
Star Citizen AI — Advanced Telemetry Parsing
Extracts detailed ship state from Game.log-style text:
shield faces, power pips, heat/IR, fuel %, hull damage, missile type, etc.
"""

import re
from typing import Dict, Any

def parse_advanced_telemetry(log_text: str) -> Dict[str, Any]:
    text = log_text
    lower = text.lower()
    state: Dict[str, Any] = {
        "shields": {"status": "nominal", "faces": {}, "percent": None},
        "power": {"weapons": None, "shields": None, "engines": None},
        "heat": {"status": "normal", "ir": None, "em": None},
        "fuel": {"quantum_percent": None, "status": "ok"},
        "hull": {"damage_percent": None, "location": None},
        "missiles": {"lock": False, "type": None},
        "weapons": {"overheat": False, "hardpoint": None},
        "quantum": False,
        "events": [],
    }

    # Shield percent / faces
    m = re.search(r"shield.*?(\d+)\s*%", lower)
    if m:
        pct = int(m.group(1))
        state["shields"]["percent"] = pct
        state["shields"]["status"] = "critical" if pct < 20 else "low" if pct < 50 else "nominal"
        state["events"].append("shield_update")
    face = re.search(r"shield face\s+(\w+)", lower)
    if face:
        state["shields"]["faces"][face.group(1)] = state["shields"]["percent"]

    # Power pips
    pm = re.search(r"weapons?\s*(\d+).*shields?\s*(\d+).*engines?\s*(\d+)", lower)
    if pm:
        state["power"]["weapons"] = int(pm.group(1))
        state["power"]["shields"] = int(pm.group(2))
        state["power"]["engines"] = int(pm.group(3))
        state["events"].append("power_pips")

    # Heat / IR / EM
    ir = re.search(r"ir\s*(\d+)", lower)
    if ir:
        state["heat"]["ir"] = int(ir.group(1))
        if int(ir.group(1)) > 300:
            state["heat"]["status"] = "high"
            state["events"].append("high_ir")
    if any(k in lower for k in ["overheat", "heat high", "thermal"]):
        state["heat"]["status"] = "high"
        state["weapons"]["overheat"] = True
        state["events"].append("overheat")

    # Fuel
    fuel = re.search(r"(?:quantum )?fuel\s*(\d+)\s*%", lower)
    if fuel:
        pct = int(fuel.group(1))
        state["fuel"]["quantum_percent"] = pct
        state["fuel"]["status"] = "bingo" if pct < 25 else "low" if pct < 40 else "ok"
        state["events"].append("fuel_update")
    if "bingo" in lower:
        state["fuel"]["status"] = "bingo"

    # Hull
    hull = re.search(r"hull.*?(\d+)\s*%\s*(?:on\s+)?(\w+)", lower)
    if hull:
        state["hull"]["damage_percent"] = int(hull.group(1))
        state["hull"]["location"] = hull.group(2)
        state["events"].append("hull_damage")

    # Missiles
    if any(k in lower for k in ["missile lock", "lock tone", "incoming"]):
        state["missiles"]["lock"] = True
        state["events"].append("missile_lock")
        if "cs" in lower or "cross section" in lower:
            state["missiles"]["type"] = "CS"
        elif "ir" in lower or "infrared" in lower:
            state["missiles"]["type"] = "IR"
        elif "em" in lower:
            state["missiles"]["type"] = "EM"

    # Quantum
    if any(k in lower for k in ["quantum", "qt spool", "jump drive"]):
        state["quantum"] = True
        state["events"].append("quantum")

    # Weapon hardpoint
    hp = re.search(r"hardpoint\s*(\d+)", lower)
    if hp and state["weapons"]["overheat"]:
        state["weapons"]["hardpoint"] = int(hp.group(1))

    return state

def format_advanced_report(state: Dict) -> str:
    lines = ["**Advanced Telemetry**"]
    sh = state["shields"]
    lines.append(f"Shields: {sh['status']}" + (f" ({sh['percent']}%)" if sh["percent"] is not None else ""))
    if sh["faces"]:
        lines.append(f"  Faces: {sh['faces']}")
    pw = state["power"]
    if any(pw.values()):
        lines.append(f"Power pips — W:{pw['weapons']} S:{pw['shields']} E:{pw['engines']}")
    ht = state["heat"]
    lines.append(f"Heat: {ht['status']}" + (f" (IR {ht['ir']})" if ht["ir"] else ""))
    fl = state["fuel"]
    lines.append(f"Fuel: {fl['status']}" + (f" ({fl['quantum_percent']}%)" if fl["quantum_percent"] is not None else ""))
    if state["hull"]["damage_percent"]:
        lines.append(f"Hull: {state['hull']['damage_percent']}% damage on {state['hull']['location']}")
    if state["missiles"]["lock"]:
        lines.append(f"Missile lock: YES" + (f" ({state['missiles']['type']})" if state["missiles"]["type"] else ""))
    if state["weapons"]["overheat"]:
        lines.append(f"Weapon overheat" + (f" on hardpoint {state['weapons']['hardpoint']}" if state["weapons"]["hardpoint"] else ""))
    if state["quantum"]:
        lines.append("Quantum: active")
    if state["events"]:
        lines.append("Events: " + ", ".join(state["events"]))
    return "\n".join(lines)

def main():
    samples = [
        "Shield face port at 12% - shields critical",
        "Missile lock tone - incoming CS missile",
        "Weapon overheat on hardpoint 2",
        "Quantum fuel 18% - bingo",
        "Power pips: weapons 4 shields 2 engines 0",
        "Heat signature spiking - IR 450",
        "Hull damage 23% on nose",
    ]
    for s in samples:
        print("LOG:", s)
        print(format_advanced_report(parse_advanced_telemetry(s)))
        print("---")

if __name__ == "__main__":
    main()
