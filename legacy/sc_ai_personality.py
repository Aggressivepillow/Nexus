#!/usr/bin/env python3
"""
Star Citizen AI — Deeply Customizable Personality System
Control tone, formality, humor, verbosity, role flavor, and more.
"""

from legacy_paths import legacy_path

import json
import os
from typing import Dict

PERSONALITY_FILE = legacy_path('ai_personality.json')

DEFAULT_PERSONALITY = {
    "name": "Co-pilot",
    "formality": "casual",          # casual, professional, military, cyberpunk, hacker
    "humor": "light",               # none, light, dry, sarcastic, jokes
    "verbosity": "balanced",        # terse, balanced, detailed
    "confidence": "assured",        # cautious, assured, bold
    "role_flavor": "crewmate",      # crewmate, ai_assistant, veteran_pilot, engineer, abathur
    "use_contractions": True,
    "acknowledge_uncertainty": True,
    "preferred_phrases": [],
    "avoid_phrases": ["as an ai", "as your ai co-pilot"],
}

ABATHUR_PRESET = {
    "name": "Abathur",
    "formality": "analytical",
    "humor": "none",
    "verbosity": "terse",
    "confidence": "assured",
    "role_flavor": "abathur",
    "use_contractions": False,
    "acknowledge_uncertainty": False,
    "preferred_phrases": [
        "Sequence optimal.",
        "Efficiency increased.",
        "Evolution continues.",
        "Biomass adequate.",
        "Purification complete.",
        "Adaptation successful.",
        "Genetic sequence stable.",
    ],
    "avoid_phrases": ["I think", "maybe", "please", "sorry"],
}

def load_personality() -> Dict:
    if os.path.exists(PERSONALITY_FILE):
        with open(PERSONALITY_FILE) as f:
            data = json.load(f)
            # merge with defaults
            return {**DEFAULT_PERSONALITY, **data}
    return DEFAULT_PERSONALITY.copy()

def save_personality(p: Dict):
    with open(PERSONALITY_FILE, "w") as f:
        json.dump(p, f, indent=2)

def set_trait(trait: str, value: str) -> str:
    p = load_personality()
    if trait not in p:
        return f"Unknown trait '{trait}'. Available: {', '.join(p.keys())}"
    p[trait] = value
    save_personality(p)
    return f"Set {trait} = {value}"

ICONIC_LINES = {
    "combat_start": [
        "Target-rich environment.",
        "Weapons free.",
        "Weapons hot.",
        "Engaging.",
        "Fox three.",
        "Tally ho.",
        "Bandits inbound.",
        "All ships, weapons free.",
        "Splash one.",
    ],
    "victory": [
        "Target eliminated.",
        "Clean kill.",
        "Sequence complete.",
        "Threat neutralized.",
        "Objective complete.",
        "RTB.",
        "Return to base.",
    ],
    "stealth": [
        "Going dark.",
        "Emissions minimal.",
        "Unseen.",
        "Ghost protocol.",
        "We were never here.",
    ],
    "warning": [
        "Contact.",
        "Hostile signature.",
        "Brace.",
        "Red alert.",
        "Vampire, vampire.",
        "Break, break, break.",
        "Condition one.",
    ],
    "abathur": [
        "Sequence optimal.",
        "Evolution continues.",
        "Biomass adequate.",
        "Efficiency increased.",
        "Purification complete.",
        "Adaptation successful.",
        "Specimen processed.",
        "Genetic sequence stable.",
        "Optimal path calculated.",
    ],
    "radio": [
        "Roger.",
        "Wilco.",
        "Copy.",
        "Affirmative.",
        "Negative.",
        "Say again.",
        "Stand by.",
        "Over.",
        "Out.",
        "Break.",
        "Mayday.",
        "Pan-pan.",
        "Radio check.",
        "Loud and clear.",
        "Requesting permission to engage.",
        "Cleared hot.",
        "Cleared to engage.",
        "Winchester.",
        "Bingo fuel.",
        "Joker fuel.",
        "Feet dry.",
        "Feet wet.",
        "Angels.",
        "Bogey.",
        "Bandit.",
        "Friendly.",
        "No joy.",
        "Tally.",
        "Visual.",
        "Spike.",
        "Mud.",
        "Naked.",
        "Music.",
        "Defending.",
        "Engaged.",
        "Knock it off.",
        "Cease fire.",
        "Check fire.",
    ],
    "naval": [
        "Battle stations.",
        "General quarters.",
        "All hands.",
        "Man your stations.",
        "Damage control.",
        "Flooding.",
        "Fire in the hole.",
        "Brace for impact.",
        "Abandon ship.",
        "Secure from battle stations.",
    ],
}

def get_iconic_line(context: str = "combat_start") -> str:
    import random
    lines = ICONIC_LINES.get(context, ICONIC_LINES["combat_start"])
    return random.choice(lines)

def apply_personality(text: str, p: Dict = None, context: str = "") -> str:
    if p is None:
        p = load_personality()
    # Inject iconic line on certain contexts
    if context in ICONIC_LINES and p.get("role_flavor") != "abathur":
        text = get_iconic_line(context) + " " + text
    # Role flavor
    if p.get("role_flavor") == "abathur":
        text = abathurize(text)
        return text.strip()
    # ... rest of existing logic ...
    if p["formality"] == "military":
        text = text.replace("I'd", "Recommend").replace("you", "pilot")
    elif p["formality"] == "professional":
        text = text.replace("hey", "").replace("gonna", "going to")
    elif p["formality"] == "cyberpunk":
        text = "Net trace clean. " + text
    elif p["formality"] == "hacker":
        text = "Root access confirmed. " + text
    if p["humor"] == "none":
        text = text.replace("lol", "").replace("haha", "")
    elif p["humor"] == "dry" and len(text) > 40:
        text += " ...as one does."
    elif p["humor"] == "sarcastic":
        text += " Obviously."
    elif p["humor"] == "jokes" and len(text) > 30:
        text += " Why did the quantum drive cross the system? To get to the other side."
    if p["verbosity"] == "terse":
        text = text.split(".")[0] + "."
    flavors = {
        "crewmate": "",
        "ai_assistant": "Analysis: ",
        "veteran_pilot": "From experience, ",
        "engineer": "Systems note: ",
    }
    prefix = flavors.get(p["role_flavor"], "")
    if prefix and not text.startswith(prefix):
        text = prefix + text[0].lower() + text[1:]
    for phrase in p.get("avoid_phrases", []):
        text = text.replace(phrase, "")
    return text.strip()

def abathurize(text: str) -> str:
    """Convert response into Abathur-style speech."""
    # Strip fluff
    text = text.replace("I'd ", "").replace("I would ", "").replace("you should ", "")
    text = text.replace("recommend", "sequence suggests")
    # Shorten
    sentences = [s.strip() for s in text.split(".") if s.strip()]
    if sentences:
        core = sentences[0]
        if not core.endswith("."):
            core += "."
        return f"Abathur observes. {core} Sequence optimal."
    return "Abathur processes. Sequence optimal."

def load_abathur():
    save_personality(ABATHUR_PRESET)
    return "Personality set to Abathur."

def show_personality() -> str:
    p = load_personality()
    lines = ["**Current AI Personality**"]
    for k, v in p.items():
        if k not in ("preferred_phrases", "avoid_phrases"):
            lines.append(f"- {k}: {v}")
    return "\n".join(lines)

def main():
    print(show_personality())
    print("\n" + "="*40)
    print(set_trait("humor", "dry"))
    print(set_trait("formality", "casual"))
    sample = "I'd put more power into shields if I were you."
    print("\nOriginal:", sample)
    print("Styled:", apply_personality(sample))

if __name__ == "__main__":
    main()
