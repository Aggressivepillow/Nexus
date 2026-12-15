"""User-command recognition only; no game input backend is installed."""
import re

PHRASES=('toggle landing gear','toggle ship lights','activate quantum drive','toggle flight systems','toggle ship doors')
KEY=re.compile(r'(?:[A-Z0-9]|F(?:[1-9]|1[0-2]))\Z')
def normalized(text):
    if not isinstance(text,str) or len(text)>2000 or any(ord(c)<32 for c in text):return ''
    return ' '.join(text.strip().casefold().rstrip('.?!').split())
def preview(text,keys):
    phrase=normalized(text)
    if phrase not in PHRASES:return None
    key=keys.get(phrase,'').strip().upper()
    if not KEY.fullmatch(key):return 'Command recognized. No valid single key configured. Game input is disabled.'
    return f'Command recognized: {phrase}. Configured key {key}. Preview only; no input sent.'
def background_allowed(text,warnings,*,assisted):
    phrase=normalized(text)
    if warnings or assisted or not phrase:return False
    if phrase in PHRASES:return True
    # Deliberate questions only. No slash commands, imperative or compound action requests.
    return bool(re.match(r'^(?:what|which|where|when|why|how|is|are|does|do|can|could|should|would)\s',phrase)) and not any(c in phrase for c in ('/',';','|'))
def policy():
    return 'Standalone mode: no overlay, injected input, live game telemetry or automatic Game.log monitoring. Voice commands are dry-run previews only. Manual observations and offline recommendation tools remain available. Live integration requires documented authorization and a future reviewed build.'
