#!/usr/bin/env python3
"""
Star Citizen AI — Action / Command System
Maps voice or typed commands to ship actions (landing gear, missile lock, power, etc.).
Provides the mapping and a stub for local key simulation.
"""

from typing import Dict, Optional

# Common Star Citizen default keybinds (users can customize)
ACTION_MAP: Dict[str, Dict] = {
    # === Ship flight & systems ===
    "landing gear": {"keys": "n", "description": "Toggle landing gear"},
    "lower landing gear": {"keys": "n", "description": "Lower landing gear"},
    "raise landing gear": {"keys": "n", "description": "Raise landing gear"},
    "autoland": {"keys": "n", "description": "Request landing"},
    "vtol": {"keys": "k", "description": "Toggle VTOL"},
    "cruise control": {"keys": "c", "description": "Toggle cruise control"},
    "gimbal lock": {"keys": "g", "description": "Toggle gimbal lock"},
    "quantum travel": {"keys": "b", "description": "Spool / engage quantum"},
    "quantum": {"keys": "b", "description": "Quantum drive"},
    "flight ready": {"keys": "r", "description": "Power on / request flight"},
    "power on": {"keys": "r", "description": "Power on ship"},
    "lights off": {"keys": "l", "description": "Turn ship lights off"},
    "lights on": {"keys": "l", "description": "Turn ship lights on"},
    "go dark": {"keys": "stealth macro", "description": "Full stealth / go dark"},
    "going dark": {"keys": "stealth macro", "description": "Full stealth / going dark"},
    "lights out": {"keys": "l", "description": "Lights out (stealth)"},
    "self destruct": {"keys": "self destruct", "description": "Initiate self destruct"},
    "self-destruct": {"keys": "self destruct", "description": "Initiate self destruct"},
    "abort self destruct": {"keys": "self destruct", "description": "Abort self destruct"},
    "scan": {"keys": "tab", "description": "Toggle scan mode"},
    "ping": {"keys": "tab", "description": "Active ping"},

    # === Combat ===
    "lock missile": {"keys": "middle mouse", "description": "Missile / target lock"},
    "missile lock": {"keys": "middle mouse", "description": "Missile lock"},
    "fire missile": {"keys": "right mouse", "description": "Fire missile"},
    "countermeasures": {"keys": "h", "description": "Launch countermeasures"},
    "flares": {"keys": "h", "description": "Launch flares"},
    "chaff": {"keys": "h", "description": "Launch chaff"},
    "target nearest": {"keys": "t", "description": "Target nearest"},
    "cycle target": {"keys": "t", "description": "Cycle targets"},
    "weapons": {"keys": "1", "description": "Weapon group 1"},
    "fire": {"keys": "left mouse", "description": "Fire weapons"},

    # === Power management ===
    "power to shields": {"keys": "power triangle", "description": "Full power to shields"},
    "power to weapons": {"keys": "power triangle", "description": "Full power to weapons"},
    "power to engines": {"keys": "power triangle", "description": "Full power to engines"},
    "power to thrusters": {"keys": "power triangle", "description": "Full power to thrusters"},
    "balance power": {"keys": "power triangle", "description": "Balance power triangle"},
    "reset power": {"keys": "power triangle", "description": "Reset power allocation"},

    # === FPS / on-foot ===
    "flashlight": {"keys": "f", "description": "Toggle flashlight"},
    "turn on flashlight": {"keys": "f", "description": "Flashlight on"},
    "turn off flashlight": {"keys": "f", "description": "Flashlight off"},
    "helmet": {"keys": "h", "description": "Toggle helmet"},
    "visor": {"keys": "v", "description": "Toggle visor"},
    "medpen": {"keys": "5", "description": "Use medpen"},
    "heal": {"keys": "5", "description": "Use healing item"},
    "oxy pen": {"keys": "6", "description": "Use oxygen pen"},
    "crouch": {"keys": "c", "description": "Toggle crouch"},
    "prone": {"keys": "x", "description": "Go prone"},
    "sprint": {"keys": "shift", "description": "Sprint"},
    "walk": {"keys": "alt", "description": "Walk"},
    "reload": {"keys": "r", "description": "Reload"},
    "holster": {"keys": "1", "description": "Holster weapon"},
    "draw weapon": {"keys": "1", "description": "Draw primary weapon"},
    "melee": {"keys": "2", "description": "Melee"},
    "grenade": {"keys": "g", "description": "Throw grenade"},

    # === Interaction & UI ===
    "mobiglas": {"keys": "f1", "description": "Open / close mobiGlas"},
    "open mobiglas": {"keys": "f1", "description": "Open mobiGlas"},
    "close mobiglas": {"keys": "f1", "description": "Close mobiGlas"},
    "interact": {"keys": "f", "description": "Interact"},
    "use": {"keys": "f", "description": "Use / interact"},
    "inventory": {"keys": "i", "description": "Open inventory"},
    "map": {"keys": "m", "description": "Open starmap"},
    "chat": {"keys": "enter", "description": "Open chat"},
    "emote": {"keys": "f4", "description": "Emote wheel"},

    # === Camera / view ===
    "third person": {"keys": "f4", "description": "Toggle third person"},
    "free look": {"keys": "z", "description": "Free look"},
    "zoom": {"keys": "mouse wheel", "description": "Zoom"},
}

def find_action(command: str) -> Optional[Dict]:
    cmd = command.lower().strip()
    for key, action in ACTION_MAP.items():
        if key in cmd:
            return action
    return None

def execute_action(command: str) -> str:
    action = find_action(command)
    if not action:
        return f"No mapped action for '{command}'. Try: landing gear, lock missile, power to shields, quantum, flares..."
    # Stub — in a local environment this would call pyautogui or similar
    return (
        f"**Action**: {action['description']}\n"
        f"Keybind: {action['keys']}\n"
        f"(Local execution stub — run with pyautogui or your preferred input tool to actually press the keys.)"
    )

def list_actions() -> str:
    lines = ["**Available ship actions**"]
    for name, act in ACTION_MAP.items():
        lines.append(f"- {name}: {act['description']} ({act['keys']})")
    return "\n".join(lines)

def main():
    print(list_actions())
    print("\n" + "="*40 + "\n")
    print(execute_action("lower landing gear"))
    print()
    print(execute_action("lock missile"))

if __name__ == "__main__":
    main()
