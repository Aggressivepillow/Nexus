#!/usr/bin/env python3
"""
Real-time Awareness Demo
Shows how Game.log parsing + KB data produces live advice.
"""

import json
from sc_ai_web_ui import parse_game_log_snippet, realtime_advice, get_ship_hardpoints

SAMPLE_LOG = """
[12:34:56] Vehicle: Aegis Dynamics Sabre
[12:34:57] Location: Port Tressler
[12:35:10] Missile lock tone detected
[12:35:12] Shield face port taking damage - shields low
"""

def main():
    print("=== Real-time Awareness Demo ===\n")
    ctx = parse_game_log_snippet(SAMPLE_LOG)
    print("Parsed context:", json.dumps(ctx, indent=2))
    print("\n" + realtime_advice(ctx))
    print("\n--- Expanded Hardpoints (Sabre) ---")
    print(json.dumps(get_ship_hardpoints("Sabre"), indent=2)[:800])

if __name__ == "__main__":
    main()
