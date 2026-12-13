#!/usr/bin/env python3
"""
Star Citizen AI — Easy Launcher
One command to access the full project:
- Interactive advisory mode
- Knowledge base status
- Voice sample generation (optional)
"""

from legacy_paths import legacy_path

import os
import subprocess
import sys

ARTIFACTS = legacy_path()

def run(script: str):
    path = os.path.join(ARTIFACTS, script)
    if not os.path.exists(path):
        print(f"Missing: {script}")
        return
    print(f"\n=== Running {script} ===")
    subprocess.run([sys.executable, path])

def main():
    print("=== Star Citizen AI Co-Pilot Launcher ===")
    print("1. Interactive advisory (ships, weapons, shields, missiles, armor, etc.)")
    print("2. Build / refresh expanded knowledge base")
    print("3. Show project files")
    print("4. Exit")
    choice = input("\nChoose (1-4): ").strip()

    if choice == "1":
        run("sc_ai_interactive.py")
    elif choice == "2":
        run("sc_ai_expanded_kb_builder.py")
    elif choice == "3":
        print("\nProject files:")
        for f in sorted(os.listdir(ARTIFACTS)):
            if f.endswith((".py", ".md", ".json", ".mp3")):
                size = os.path.getsize(os.path.join(ARTIFACTS, f))
                print(f"  {f} ({size/1024:.0f} KB)")
    else:
        print("Fly safe.")

if __name__ == "__main__":
    main()
