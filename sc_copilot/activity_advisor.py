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


def correlated_guidance(state):
    """Combine fresh flags without inferring causality or unique actor/ship identity."""
    findings=[]
    mode=read(state,'actor_locomotion')
    air=read(state,'environment_breathable')
    hull=value(state,'hull_pct')
    shield=value(state,'shield_pct')
    from .condition_events import THRESHOLDS
    low_fuel=any(band(value(state,field)) in ('low','critical')
                 for field in ('hydrogen_fuel_pct','quantum_fuel_pct'))
    if mode=='ACTOR_LOCOMOTION_STATE_EVA' and air is False:
        findings.append('EVA and non-breathable atmosphere flags co-reported: prioritize checking suit oxygen and a return route in game.')
    if hull is not None and hull<=THRESHOLDS['hull_pct'] and low_fuel:
        findings.append('Low hull and fuel readings co-reported: verify repair and refueling options before committing to further travel.')
    if hull is not None and shield is not None and hull<=THRESHOLDS['hull_pct'] and shield<=THRESHOLDS['shield_pct']:
        findings.append('Low hull and shield readings co-reported: verify vehicle condition and consider disengaging if appropriate.')
    return tuple(findings)


def role_guidance(state):
    """Role-specific checks only when fresh seated observations establish a role flag."""
    if read(state,'actor_locomotion')!='ACTOR_LOCOMOTION_STATE_SEATED':
        return ()
    role=read(state,'actor_crew_role')
    seat=read(state,'actor_seat_name')
    result=[]
    if role=='ACTOR_CREW_ROLE_PILOT':
        if any(band(value(state,f)) in ('low','critical') for f in ('hydrogen_fuel_pct','quantum_fuel_pct')):
            result.append('Pilot checklist: verify fuel and route before departure or further travel.')
        if value(state,'hull_pct') is None:
            result.append('Pilot checklist: vehicle hull reading unavailable; check the vehicle display.')
    elif role=='ACTOR_CREW_ROLE_GUNNER':
        result.append('Gunner checklist: confirm station readiness, ammunition and crew communications in game.')
    elif role=='ACTOR_CREW_ROLE_CREW':
        result.append('Crew checklist: confirm assigned station, engineering responsibilities and communication with the pilot.')
    if seat is not None and role in ROLES:
        result.append('Reported seat: '+seat+'; verify actual station assignment.')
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
    parts.extend(correlated_guidance(state))
    parts.extend(role_guidance(state))
    return '\n'.join(parts)
