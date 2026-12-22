"""Experimental in-game character observations; not real-world health data.

The game leaves a false flag or a zero out of its messages (proto3), so inside a vitals or environment block that did arrive
an absent plain value is the game's own "no" or zero (ZEROES): air not breathable, no gravity, vacuum. A gauge counts only
with its maximum; an empty gauge is no reading. The aUEC balance is not filled in: 0 is also what the game sends before the
wallet is known (session_log). Enums and the seat name have no "no" value and stay unknown.
Reference: https://gist.github.com/zolij/5191b9c4ca28c6b476bb679dca34e2a9
"""
import math
import re
from .flight_fields import descriptor_at,compatible
from google.protobuf.descriptor import FieldDescriptor as F

GAUGES=('health','oxygen','hunger','thirst','body_temperature')
ACTIVITY_FIELDS={
    'actor_locomotion':('actor.state.locomotion','enum'),
    'actor_crew_role':('actor.state.crew_role','enum'),
    'actor_seat_name':('actor.state.seat_name','identifier'),
    'actor_uec_balance':('actor.state.uec_balance','balance'),
}
ENUMS={
    'actor_locomotion':tuple('ACTOR_LOCOMOTION_STATE_'+s for s in ('ON_FOOT','EVA','SEATED')),
    'actor_crew_role':tuple('ACTOR_CREW_ROLE_'+s for s in ('PILOT','GUNNER','CREW')),
}
FIELDS={
    **ACTIVITY_FIELDS,
    **{'actor_'+g+'_'+part:('actor.vitals.'+g+'.'+part,'raw') for g in GAUGES for part in ('current','max')},
    **{'actor_'+g+'_raw':('actor.vitals.'+g,'raw') for g in ('heart_rate','gravity','pressure')},
    'actor_intoxication_level':('actor.vitals.intoxication_level','int'),
    'environment_temperature_raw':('actor.environment.external_temperature','raw'),
    'environment_radiation_raw':('actor.environment.ambient_radiation_rate','raw'),
    'environment_breathable':('actor.environment.breathable_atmosphere','bool'),
}

ZEROES={**{'actor_'+g+'_current':0.0 for g in GAUGES},'actor_heart_rate_raw':0.0,'actor_gravity_raw':0.0,'actor_pressure_raw':0.0,'actor_intoxication_level':0,
        'environment_temperature_raw':0.0,'environment_radiation_raw':0.0,'environment_breathable':False}

def matches(field,kind,key=None):
    if kind=='enum':return compatible(field,kind,ENUMS[key])
    if kind=='identifier':return field is not None and field.type==F.TYPE_STRING
    if kind=='balance':return field is not None and field.type==F.TYPE_INT64
    if kind=='int':return field is not None and field.type==F.TYPE_INT32
    return compatible(field,kind,())

def valid(key,value):
    if key not in FIELDS:return False
    kind=FIELDS[key][1]
    if kind=='enum':return isinstance(value,str) and value in ENUMS[key]
    if kind=='identifier':return isinstance(value,str) and re.fullmatch(r'[A-Za-z0-9_./-]{1,100}',value) is not None
    if kind=='balance':return type(value) is int and 0<=value<2**63
    if kind=='bool':return type(value) is bool
    if kind=='int':return type(value) is int and -(2**31)<=value<2**31
    return type(value) in (int,float) and math.isfinite(value) and abs(value)<=1e12

def coverage(descriptor):
    return tuple((key,matches(descriptor_at(descriptor,path),kind,key)) for key,(path,kind) in FIELDS.items())

def absent_value(frame,present,key,path):
    """The default a ZEROES field has when its block arrived without it, else None."""
    if key not in ZEROES:return None
    block=path.rpartition('.')[0]
    return ZEROES[key] if present(frame,block+'.max' if key.endswith('_current') else block) is not None else None

def project(frame,present):
    result={}
    for key,(path,kind) in FIELDS.items():
        field=descriptor_at(frame.DESCRIPTOR,path)
        if not matches(field,kind,key):continue
        value=present(frame,path)
        if value is None:value=absent_value(frame,present,key,path)
        if kind=='enum':
            member=field.enum_type.values_by_number.get(value) if type(value) is int else None
            value=member.name if member is not None else None
        if valid(key,value):result[key]=value
    return result

def report(state):
    def read(key):
        item=state.get(key)
        if item is None or item.source!='experimental local telemetry' or not valid(key,item.value):return None
        if type(item.age) not in (int,float) or not 0<=item.age<=3:return None
        return item.value
    def label(v):return 'unknown' if v is None else str(v)
    lines=['Experimental in-game character observations; verify on the game HUD.']
    for gauge in GAUGES:
        current,maximum=(read('actor_'+gauge+'_'+part) for part in ('current','max'))
        lines.append(f'{gauge.replace("_"," ").title()}: current {label(current)}, max {label(maximum)} (reported scale).')
    for key in FIELDS:
        if any(key=='actor_'+g+'_'+part for g in GAUGES for part in ('current','max')):continue
        lines.append(key+': '+label(read(key)))
    lines.append('Reported activity, role and seat do not establish authority, actual location or player identity. Reported balance is not a verified ledger or spendable amount.')
    lines.append('No inferred medical state, oxygen duration, safe atmosphere or death. Units and gauge direction require verification; a group the game did not send is unknown.')
    return '\n'.join(lines)
