"""What changed in each version, in the player's words. Shown once in the chat after an update; no network.

Every release adds its own entry here (tests/test_everyday.py checks that the current version has one).
"""
from .release import VERSION,version_tuple

NOTES={
    '0.9.20':('Answers that were wrong in your first answer check are corrected.','A kill is now called out even when the kill sound starts late.'),
    '0.9.21':('Settings, the main menu and the chat have a new look, with a search box for settings.','Make your own crew: name, voice, job and story, under Settings > Character.','Trades and rewards are written down in a money log.'),
    '0.9.22':('Pick your own talk key, and a key that stops me talking, under Settings > Listening.','Microphone and speaker have their own page with a test for each, and are remembered.',
              'A Star Citizen page shows the game folder and what I read from it.','Teach me names and your own stop phrases, and set how sensitive the microphone is.',
              'Pick a colour theme, and a dark or light look, under Settings > Display.','Copy or clear the chat, hide your callsign and folders while streaming, and see how big and fast each AI answer was.'),
}
MAX_VERSIONS=3


def news(seen,version=VERSION,notes=NOTES):
    """[(version, lines)] newer than the version seen last, newest first. Nothing for a version that is not known here."""
    try:now=version_tuple(version);last=version_tuple(seen) if seen else None
    except (ValueError,TypeError):return []
    found=[(v,notes[v]) for v in sorted(notes,key=version_tuple,reverse=True) if version_tuple(v)<=now and (last is None or version_tuple(v)>last)]
    return found[:1] if last is None else found[:MAX_VERSIONS]


def text(found):
    return '\n\n'.join(f'New in {version}\n'+'\n'.join('• '+line for line in lines) for version,lines in found)
