"""User-command recognition only; no keystroke backend. Confirmed official game actions live in game_actions.py."""
import re

GROUPS={
    'Flight and navigation':('toggle landing gear','toggle ship lights','activate quantum drive','toggle flight systems','toggle cruise control','toggle speed limiter','toggle coupled mode','toggle master mode','request landing','request takeoff','toggle ship power'),
    'Engineering and utility':('toggle ship doors','toggle engines','toggle shields','toggle weapon power','reset power distribution','toggle scanning mode','activate scanner ping','toggle mining mode','toggle salvage mode','toggle tractor beam','toggle cargo doors','toggle docking mode'),
    'Communications and cockpit':('open communications','open mobi glass','open star map','toggle cockpit view','toggle camera view','toggle helmet light','toggle flashlight'),
}
PHRASES=tuple(phrase for group in GROUPS.values() for phrase in group)
KEY=re.compile(r'(?:[A-Z0-9]|F(?:[1-9]|1[0-2])|NUM[0-9]|SPACE|ENTER|TAB|UP|DOWN|LEFT|RIGHT|HOME|END|INSERT|DELETE|PAGEUP|PAGEDOWN)\Z')
MODIFIERS=('CTRL','ALT','SHIFT')

def canonical_key(value):
    if not isinstance(value,str) or len(value)>40:return ''
    parts=[p.strip().upper() for p in value.split('+')]
    if not parts or not KEY.fullmatch(parts[-1]):return ''
    mods=parts[:-1]
    if len(set(mods))!=len(mods) or any(m not in MODIFIERS for m in mods):return ''
    result='+'.join([m for m in MODIFIERS if m in mods]+[parts[-1]])
    # Never let the command registry collide with the companion's own global microphone key.
    return '' if result=='CTRL+ALT+F9' else result

def validate_mappings(raw,*,strict=False):
    if not isinstance(raw,dict):
        if strict:raise ValueError('Expected a command mapping.')
        return {}
    result={}
    for phrase,key in raw.items():
        if phrase not in PHRASES or not isinstance(key,str):
            if strict:raise ValueError('Unknown command or invalid mapping.')
            continue
        if not key.strip():continue
        clean=canonical_key(key)
        if not clean:
            if strict:raise ValueError('Invalid or reserved key for '+phrase)
            continue
        result[phrase]=clean
    return result
def normalized(text):
    if not isinstance(text,str) or len(text)>2000 or any(ord(c)<32 for c in text):return ''
    return ' '.join(text.strip().casefold().rstrip('.?!').split())
ALIASES={'landing gear toggle':'toggle landing gear','toggle exterior lights':'toggle ship lights','open starmap':'open star map','open mobiglas':'open mobi glass','reset ship power distribution':'reset power distribution','scanner ping':'activate scanner ping'}
# Directional requests cannot safely be treated as toggles.
DIRECTIONAL={'lower landing gear','raise landing gear','extend landing gear','retract landing gear','turn on ship lights','turn off ship lights','open ship doors','close ship doors'}
def preview(text,keys):
    phrase=normalized(text)
    if phrase in DIRECTIONAL:return 'Directional request recognized. Current control state is not verified; use the in-game control yourself. No input sent.'
    phrase=ALIASES.get(phrase,phrase)
    if phrase not in PHRASES:return None
    key=canonical_key(keys.get(phrase,''))
    if not key:return 'Command recognized. No valid single key configured. Game input is disabled.'
    return f'Command recognized: {phrase}. Configured key {key}. Preview only; no input sent.'
def background_allowed(text,warnings,*,assisted):
    phrase=normalized(text)
    if warnings or assisted or not phrase:return False
    from .manual_awareness import voice_reading
    from .ship_voice import parse
    if parse(text):return True
    from .game_actions import CONFIRM_PHRASES,CANCEL_PHRASES
    if phrase in CONFIRM_PHRASES or phrase in CANCEL_PHRASES or phrase=='list game actions':return True
    if phrase in PHRASES or phrase in ALIASES or phrase in DIRECTIONAL or voice_reading(text) is not None or phrase=='report ship status':return True
    # Deliberate questions only. No slash commands, imperative or compound action requests.
    return bool(re.match(r'^(?:what|which|where|when|why|how|is|are|does|do|can|could|should|would)\s',phrase)) and not any(c in phrase for c in ('/',';','|'))
def policy():
    return ('Standalone mode: no overlay, injected keystrokes, game memory access or automatic log discovery. '
            'Session kill tracking reads only a selected Game.log. Optional read-only flight warnings use the local SC Telemetry Deck web app '
            "or CIG's official game telemetry API (opt-in, this computer only, your Game Telemetry Passphrase). "
            'Keybind voice commands are dry-run previews only. Game actions go only through the official action API, '
            'one confirmed action at a time (combat actions included); never loops, timers or automation. Manual observations and offline recommendation tools remain available.')
