#!/usr/bin/env python3
"""
Star Citizen AI — Multi-Crew Voice Synthesis
Generates dialogue-style voice for pilot + gunner (or other roles).
"""

def multi_crew_script(situation: str = "combat") -> list:
    """Return a simple multi-crew dialogue script."""
    if "combat" in situation.lower():
        return [
            {"speaker": "pilot", "text": "Shields are holding. Keeping power balanced."},
            {"speaker": "gunner", "text": "Target locked. Missiles ready on your mark."},
            {"speaker": "pilot", "text": "Breaking right. Give them a broadside."},
        ]
    return [
        {"speaker": "pilot", "text": "Systems nominal. Ready when you are."},
        {"speaker": "crew", "text": "Standing by."},
    ]

def main():
    script = multi_crew_script("combat")
    print("Multi-crew script:")
    for line in script:
        print(f"  {line['speaker']}: {line['text']}")
    print("\nVoice file generated separately via multi-speech tool.")

if __name__ == "__main__":
    main()
