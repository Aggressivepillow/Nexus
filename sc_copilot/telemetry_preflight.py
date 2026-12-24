"""Spoken pre-flight check from the latest fresh official telemetry frame (owner request 2026-12-20).

Read-only and template based: no model call, nothing is sent to the game. It reads what CIG's 5.0 telemetry
reports for the ship you are in (doors and locks, power groups, gear, lights, fuel, shields, hull, warning
lights) and leads with anything that needs attention before take-off. The game reports doors as one combined
open/lock state, not per hatch; a missing field is said as not reported, never guessed.
"""
import re
from .game_actions import normalized

# "run a pre-flight check", "preflight", "do the pre flight checks", "are we ready to fly", "ready for takeoff".
# Mission variants ("run combat preflight") and the player-confirmed checklist commands stay with ship_preflight.
CHECK=re.compile(r"^(?:(?:run|do|perform|start|begin|give me|let'?s do)\s+(?:a\s+|the\s+|our\s+|my\s+)?)?"
                 r"(?:ship\s+)?pre[- ]?flight(?:\s+(?:check|checks|checklist))?(?:\s+please)?$"
                 r"|^(?:are we|am i|is the ship|is my ship)\s+(?:ready|good|clear|set)\s+(?:to|for)\s+(?:fly|flight|take ?off|takeoff|launch|depart|go)$"
                 r"|^(?:ready|clear)\s+(?:for|to)\s+(?:take ?off|takeoff|launch)$")
# Short questions about one thing: "are my doors locked", "is the ramp open", "is my gear down", "are the lights on".
QUESTION=r"^(?:are|is|did|have|has|what(?:'s| is| are)?|check|tell me)\b"
ACCESS=(('doors',re.compile(r'\b(?:doors?|ramp|hatch(?:es)?|locked|unlocked|lock(?:s|ed)? up)\b')),
        ('gear',re.compile(r'\b(?:landing gear|gear)\b')),
        ('lights',re.compile(r'\b(?:ship |exterior |external )?lights\b')))

POWER=(('powerplants','power'),('engines','engines'),('shield_generators','shield generators'),('shield_emitters','shield emitters'),
       ('life_support','life support'),('coolers','coolers'),('weapons','weapons'),('sensors','sensors'),('gravity_generators','gravity'))
# Off before take-off is a problem for these; the rest (weapons, gravity, sensors) are said but not flagged.
NEEDED=('powerplants','engines','coolers','life_support','shield_generators')
LOW_FUEL=25      # percent
LOW_HULL=90      # percent
SHIP_KEYS=('ship_class','shield_pct','hull_pct','hydrogen_fuel_pct','landing_gear','door_open_state','vehicle_lights_enabled')
DEPLOYMENT={'VEHICLE_COMPONENT_DEPLOYMENT_STATE_DEPLOYED':'down','VEHICLE_COMPONENT_DEPLOYMENT_STATE_RETRACTED':'up',
            'VEHICLE_COMPONENT_DEPLOYMENT_STATE_DEPLOYING':'coming down','VEHICLE_COMPONENT_DEPLOYMENT_STATE_RETRACTING':'going up'}


def strip(text):
    phrase=normalized(text)
    if not phrase or len(phrase)>120:return ''
    phrase=re.sub(r'^(?:(?:hey |ok |okay )?(?:nexus|co-?pilot)[, ]+)?(?:please |can you |could you |would you )*','',phrase,count=1)
    return re.sub(r'\s+please$','',phrase.rstrip(' ,'))


def kind(text):
    """'preflight', 'doors', 'gear', 'lights' or None. Pure."""
    phrase=strip(text)
    if not phrase or phrase.startswith('/'):return None
    if CHECK.match(phrase):return 'preflight'
    if not re.match(QUESTION,phrase) or re.search(r'\b(?:best|which ship|buy|compare|does a|do the|of a|for a|what happens|when (?:i|you|we) die)\b',phrase):return None
    for name,pattern in ACCESS:
        if pattern.search(phrase):return name
    return None


def in_ship(values):
    return bool(values) and any(key in values for key in SHIP_KEYS)


def pct(values,key):
    value=values.get(key)
    return value if type(value) in (int,float) and 0<=value<=100 else None


def doors(values):
    """(spoken phrase or None, needs attention)."""
    opened=values.get('door_open_state');locked=values.get('door_lock_state')
    state={'DOOR_OPEN_STATE_OPENED':'open','DOOR_OPEN_STATE_CLOSED':'closed'}.get(opened)
    lock={'DOOR_LOCK_STATE_LOCKED':'locked','DOOR_LOCK_STATE_UNLOCKED':'unlocked'}.get(locked)
    if state is None and lock is None:return None,False
    if state and lock:text=f'doors {state} and {lock}'
    elif state:text=f'doors {state}, lock not reported'
    else:text=f'doors {lock}, open or closed not reported'
    return text,state=='open' or lock=='unlocked'


def gear(values):
    state=DEPLOYMENT.get(values.get('landing_gear'))
    return f'gear {state}' if state else None


def lights(values):
    on=values.get('vehicle_lights_enabled')
    return 'lights on' if on is True else 'lights off' if on is False else None


def warnings(values):
    return [key[8:].replace('_',' ') for key,value in sorted(values.items())
            if key.startswith('warning_') and isinstance(value,str) and ('_MAJOR_' in value or '_MINOR_' in value)]


def join(items):
    items=[i for i in items if i]
    return items[0] if len(items)==1 else ', '.join(items[:-1])+' and '+items[-1] if items else ''


def sentence(text):
    return text[:1].upper()+text[1:]+'.' if text else ''


def report(values):
    """Spoken pre-flight check. values: the latest fresh frame (LiveState.snapshot)."""
    if not in_ship(values):
        return "I can't see a ship right now. Get in the pilot seat and ask for the pre-flight check again."
    issues,okay=[],[]
    door_text,door_issue=doors(values)
    (issues if door_issue else okay).append(door_text or 'doors not reported')
    off=[label for key,label in POWER if values.get('power_'+key) is False]
    if any(values.get('power_'+key) is False for key in NEEDED):
        issues.append(join(off)+' off')
    else:
        reported=[label for key,label in POWER if values.get('power_'+key) is True]
        if reported:okay.append('power on' if not off else 'power on except '+join(off))
    hydrogen,quantum=pct(values,'hydrogen_fuel_pct'),pct(values,'quantum_fuel_pct')
    for name,value in (('hydrogen',hydrogen),('quantum fuel',quantum)):
        if value is None:continue
        (issues if value<LOW_FUEL else okay).append(f'{name} {"only " if value<LOW_FUEL else ""}{value:.0f} percent')
    hull=pct(values,'hull_pct')
    if hull is not None:(issues if hull<LOW_HULL else okay).append(f'hull {hull:.0f} percent' if hull<LOW_HULL else 'hull good')
    shields=pct(values,'shield_pct')
    if shields is not None and not any(values.get('power_'+k) is False for k in ('shield_generators','shield_emitters')):
        okay.append(f'shields {shields:.0f} percent')
    lit=warnings(values)
    if lit:issues.append('warning lights: '+join(lit[:4]))
    state=gear(values)
    if state:
        # Gear up while sitting on a pad, or moving, is worth saying; gear down on the pad is normal.
        (issues if values.get('landed') is True and state!='gear down' else okay).append(state)
    light=lights(values)
    if light:okay.append(light)
    ship=values.get('ship_class') if isinstance(values.get('ship_class'),str) and len(values['ship_class'])<=80 else ''
    head='Pre-flight check'+(', '+ship if ship else '')+'. '
    if issues:
        verdict=('One thing to check: ' if len(issues)==1 else f'{len(issues)} things to check: ')+join(issues)+'.'
        rest=sentence(join(okay))
        return head+verdict+(' '+rest if rest else '')
    if not okay:return head+'The game is not reporting any ship systems yet.'
    lamps=' No warning lights.' if any(key.startswith('warning_') for key in values) else ''
    return head+sentence(join(okay))+lamps+' You are good to go.'


def answer(text,values,fresh,status='disconnected'):
    """Spoken reply for a pre-flight request or a door/gear/lights question, or None when text is neither."""
    name=kind(text)
    if name is None:return None
    if not fresh or not values:
        return f'I have no live telemetry right now ({status}), so I can\'t check the ship. Connect official game telemetry in Operations, then ask again.'
    if name=='preflight':return report(values)
    if not in_ship(values):return "I can't see a ship right now."
    if name=='doors':
        text,issue=doors(values)
        return sentence(text) if text else 'The game is not reporting door state for this ship.'
    if name=='gear':
        state=gear(values)
        return sentence(state.replace('gear','landing gear is',1)) if state else 'The game is not reporting landing gear for this ship.'
    state=lights(values)
    return sentence(state.replace('lights','ship lights are',1)) if state else 'The game is not reporting ship lights.'
