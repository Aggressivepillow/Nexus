#!/usr/bin/env python3
"""
Star Citizen AI — Voice Personality Tuning
Combines personality traits with voice selection and generates styled samples.
"""

from legacy_paths import legacy_path

import json
import os
from typing import Dict

PERSONALITY_FILE = legacy_path('ai_personality.json')
VOICE_CONFIG = legacy_path('voice_personality.json')

DEFAULT_VOICE_PERSONALITY = {
    "voice_id": "ara",
    "personality": "crewmate",
    "speed_note": "Use web UI slider or post-process audio for speed",
    "style_hints": {
        "abathur": "terse, analytical, third-person",
        "military": "formal, direct, radio-style",
        "cyberpunk": "cool, slightly detached",
        "casual": "friendly, contractions, conversational",
    }
}

DISTINCT_PRESETS = {
    "abathur": {
        "voice_id": "ara",
        "personality": "abathur",
        "description": "Terse, analytical, evolutionary. Third-person observations.",
    },
    "military": {
        "voice_id": "atlas",
        "personality": "military",
        "description": "Direct, formal, radio-procedure style.",
    },
    "cyberpunk": {
        "voice_id": "eve",
        "personality": "cyberpunk",
        "description": "Cool, detached, netrunner flavor (female).",
    },
    "casual": {
        "voice_id": "eve",
        "personality": "casual",
        "description": "Friendly, conversational, contractions.",
    },
    "engineer": {
        "voice_id": "orion",
        "personality": "engineer",
        "description": "Technical, systems-focused, precise.",
    },
    "netrunner": {
        "voice_id": "naksh",
        "personality": "cyberpunk",
        "description": "Cyberpunk netrunner, Japanese-English accent flavor.",
    },
    "veteran": {
        "voice_id": "luna",
        "personality": "veteran_pilot",
        "description": "Experienced, calm, slightly dry.",
    },
}

def load_voice_config() -> Dict:
    if os.path.exists(VOICE_CONFIG):
        with open(VOICE_CONFIG) as f:
            return json.load(f)
    return DEFAULT_VOICE_PERSONALITY.copy()

def save_voice_config(cfg: Dict):
    with open(VOICE_CONFIG, "w") as f:
        json.dump(cfg, f, indent=2)

def set_voice(voice_id: str) -> str:
    cfg = load_voice_config()
    cfg["voice_id"] = voice_id
    save_voice_config(cfg)
    return f"Voice set to {voice_id}."

def set_voice_personality(personality: str) -> str:
    cfg = load_voice_config()
    cfg["personality"] = personality
    save_voice_config(cfg)
    try:
        from sc_ai_personality import set_trait, load_abathur
        if personality == "abathur":
            load_abathur()
        else:
            set_trait("role_flavor", personality)
    except Exception:
        pass
    return f"Voice personality set to {personality}."

def list_distinct() -> str:
    lines = ["**Distinct Voice + Personality Presets**"]
    for name, p in DISTINCT_PRESETS.items():
        lines.append(f"- {name}: {p['voice_id']} — {p['description']}")
    return "\n".join(lines)

def apply_preset(name: str) -> str:
    if name not in DISTINCT_PRESETS:
        return f"Unknown preset. Available: {', '.join(DISTINCT_PRESETS.keys())}"
    p = DISTINCT_PRESETS[name]
    set_voice(p["voice_id"])
    set_voice_personality(p["personality"])
    return f"Applied preset '{name}' ({p['voice_id']} + {p['personality']})."

def quick_tweak(preset: str = None, voice: str = None, personality: str = None) -> str:
    """Personal tweak helper — change voice, personality, or apply a full preset."""
    msgs = []
    if preset:
        msgs.append(apply_preset(preset))
    if voice:
        msgs.append(set_voice(voice))
    if personality:
        msgs.append(set_voice_personality(personality))
    if not msgs:
        return list_distinct() + "\n\nUse quick_tweak(preset='cyberpunk') or quick_tweak(voice='eve', personality='casual')."
    return "\n".join(msgs)

def style_for_voice(text: str) -> str:
    from sc_ai_personality import apply_personality, load_personality
    return apply_personality(text, load_personality())

def tuning_summary() -> str:
    cfg = load_voice_config()
    return (
        f"**Voice Personality Tuning**\n"
        f"Voice ID: {cfg.get('voice_id')}\n"
        f"Personality: {cfg.get('personality')}\n"
        "Available presets: " + ", ".join(DISTINCT_PRESETS.keys())
    )

def main():
    print(tuning_summary())
    print("\n" + quick_tweak(preset="netrunner"))
    print(style_for_voice("Shields are low. Reallocate power."))

if __name__ == "__main__":
    main()
