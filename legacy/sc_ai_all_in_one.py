#!/usr/bin/env python3
"""
Star Citizen AI — All-in-One Launcher
Starts everything, runs health checks, shows briefing, and drops into the co-pilot.
"""

import os
import sys
import webbrowser

def all_in_one():
    print("=" * 50)
    print("  Star Citizen AI — All-in-One Launcher")
    print("=" * 50)
    print()

    # 1. Health check
    try:
        from sc_ai_easy_launch import health_check
        print(health_check())
    except Exception as e:
        print(f"Health check: {e}")
    print()

    # 2. Start background service (overlay + log tailer)
    try:
        from sc_ai_final_polish import start_background_service
        print(start_background_service())
    except Exception as e:
        print(f"Background service: {e}")
    print()

    # 3. Open overlay in browser
    try:
        webbrowser.open("http://localhost:5001")
        print("Opened overlay in browser: http://localhost:5001")
    except Exception:
        print("Overlay: http://localhost:5001 (open manually)")
    print()

    # 4. Daily briefing
    try:
        from sc_ai_final_qol import daily_briefing
        print(daily_briefing())
    except Exception as e:
        print(f"Briefing: {e}")
    print()

    # 5. Hangar summary
    try:
        from sc_ai_hangar import show_hangar
        print(show_hangar())
    except Exception as e:
        print(f"Hangar: {e}")
    print()

    # 6. Voice presets
    try:
        from sc_ai_voice_tuning import list_distinct
        print(list_distinct())
        print("\nTip: say 'cyberpunk', 'netrunner', 'abathur', or 'military' to switch.")
    except Exception as e:
        print(f"Voice presets: {e}")

    # 7. gRPC telemetry status (5.0)
    try:
        from sc_ai_grpc_telemetry import telemetry_status
        print(telemetry_status())
    except Exception as e:
        print(f"gRPC: {e}")
    print()
    print("  Ready — type a question or command")
    print("  Overlay: http://localhost:5001")
    print("  Say 'what now', 'hangar', 'flashlight', etc.")
    print("=" * 50)
    print()

if __name__ == "__main__":
    all_in_one()
    try:
        import sc_ai_interactive
        sc_ai_interactive.main()
    except Exception as e:
        print(f"\nInteractive mode unavailable: {e}")
        print("Run: python sc_ai_interactive.py")
