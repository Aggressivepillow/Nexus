#!/usr/bin/env python3
"""
Star Citizen AI — Windows Launcher
Double-click or run to start overlay + background tailer + interactive co-pilot.
Can be packaged into an EXE with PyInstaller.
"""

import os
import sys
import subprocess
import time
import webbrowser

def main():
    # Assume we are in the project folder
    base = os.path.dirname(os.path.abspath(__file__))
    os.chdir(base)

    print("=== Star Citizen AI Launcher ===")
    print("Starting overlay...")
    subprocess.Popen([sys.executable, "sc_ai_overlay.py"])
    time.sleep(2)

    print("Starting log tailer...")
    subprocess.Popen([sys.executable, "sc_ai_ws_integration.py", "--tail"])

    print("Opening overlay in browser...")
    webbrowser.open("http://localhost:5001")

    print("Starting interactive co-pilot...\n")
    subprocess.call([sys.executable, "sc_ai_interactive.py"])

if __name__ == "__main__":
    main()
