"""Local deterministic advice from fresh observations and historical event receipts."""
from .survival_advisor import read
from .condition_advisor import value
from .fuel_advisor import band
from .gameplay_events import Event,LABELS
from .game_state import TELEMETRY_TTL
import math

ACTIVITY={
    'ACTOR_LOCOMOTION_STATE_ON_FOOT':'On foot: check HUD vitals, equipment and your intended route.',
    'ACTOR_LOCOMOTION_STATE_EVA':'EVA: verify suit oxygen, destination and return access before proceeding.',
    'ACTOR_LOCOMOTION_STATE_SEATED':'Seated: verify your station, vehicle indicators and intended activity.',
}
ROLES={
    'ACTOR_CREW_ROLE_PILOT':'Pilot role: review flight, fuel and vehicle condition before departure.',
    'ACTOR_CREW_ROLE_GUNNER':'Gunner role: check station status and coordinate with your crew.',
    'ACTOR_CREW_ROLE_CREW':'Crew role: coordinate assigned duties and verify station status.',
}
EVENT_ADVICE={
    'GAME_EVENT_TYPE_ACTOR_SPAWN':'If this was your spawn, review character equipment and intended activity.',
    'GAME_EVENT_TYPE_ACTOR_RESPAWN':'If this was your respawn, verify current location, equipment and any recovery options.',
    'GAME_EVENT_TYPE_ACTOR_DEAD':'If this concerned your character, check the current recovery or respawn screen before deciding what to do.',
    'GAME_EVENT_TYPE_ACTOR_DOWNED':'If this concerned your character, check the current in-game recovery options and coordinate with available teammates.',
    'GAME_EVENT_TYPE_ACTOR_ENTER_SEAT':'If this was your seat entry, verify station and assigned role.',
    'GAME_EVENT_TYPE_ACTOR_LEAVE_SEAT':'If this was your seat exit, verify your current activity, surroundings and access route.',
}

def activity(state):
    mode=read(state,'actor_locomotion')
    role=read(state,'actor_crew_role')
    lines=[ACTIVITY.get(mode,'Activity unknown; verify current game HUD.')]
    if mode=='ACTOR_LOCOMOTION_STATE_SEATED':
        lines.append(ROLES.get(role,'Crew role unknown; verify station.'))
    elif role is not None:
        lines.append('Role flag also reported; current station not established.')
    if read(state,'environment_breathable') is False:
        lines.append('Atmosphere flag false; verify suit and oxygen indicators.')
    return ' '.join(lines)

def event_advice(events,now):
    if type(now) not in (int,float) or not math.isfinite(now):return ()
    result=[];seen=set()
    for event in events:
        if not isinstance(event,Event) or event.kind not in EVENT_ADVICE or event.kind in seen:continue
        if type(event.received) not in (int,float) or not math.isfinite(event.received) or not 0<=now-event.received<=TELEMETRY_TTL:continue
        seen.add(event.kind)
        result.append(LABELS[event.kind]+' receipt (identity/current state unknown). '+EVENT_ADVICE[event.kind])
    return tuple(result)

def compact_context(state):
    """Bound the leading context so live observations survive prompt clipping."""
    parts=['Unified game observations (experimental; verify in game).']
    build=state.get('build')
    if build is not None:parts.append('build ID: '+str(build.value))
    # Keep the highest-useful live readings before the full verbose report.
    for field in ('ship_class','shield_pct','hull_pct','hydrogen_fuel_pct','quantum_fuel_pct','actor_locomotion','actor_crew_role','environment_breathable'):
        item=state.get(field)
        if item is not None and item.source=='experimental local telemetry':parts.append(field+': '+str(item.value))
    parts.append(activity(state))
    return '\n'.join(parts)
