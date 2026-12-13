#!/usr/bin/env python3
"""
Star Citizen AI — One-Click Launcher
Starts overlay (optional) and drops into interactive co-pilot.
"""

from legacy_paths import legacy_path
import subprocess
import sys
import os

def main():
    print("=== Star Citizen AI Launcher ===")
    # Start overlay in background if desired
    overlay = legacy_path('sc_ai_overlay.py')
    if os.path.exists(overlay):
        print("Starting overlay on port 5001...")
        subprocess.Popen([sys.executable, overlay])
    # Run easy-launch health + greeting
    subprocess.run([sys.executable, legacy_path("sc_ai_easy_launch.py")], check=False)
    print("\nLauncher ready. Run interactive with: python3 sc_ai_interactive.py")
    print("Or open http://localhost:5001 for the overlay.")

if __name__ == "__main__":
    main()
