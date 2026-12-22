"""Flight fields. An absent value stays unknown, with one exception: DEFINITE.

The game's messages (proto3) leave out a plain bool that is false. Inside a flight state or power block that did arrive,
an absent flag is therefore the game's own "no": not landed, that system is off. Reading it as unknown kept the pull-up,
collision and proximity callouts silent in every flight (play-test 2026-12-22). When the block itself is missing the
value is still unknown.
References:
https://github.com/Sokren/sc-telemetry-deck/blob/main/docs/api/game-telemetry-api.md
https://gist.github.com/zolij/5191b9c4ca28c6b476bb679dca34e2a9
Fuel fractions are community-observed; units and availability require in-game verification.
"""
import math

INSTRUMENTS='vehicle.state.flight.instruments.'
STATE='vehicle.state.flight.state.'
GEAR=('RETRACTED','DEPLOYING','DEPLOYED','RETRACTING')
MODES=('NAVIGATION','SCM','STEALTH')
POWER_SYSTEMS=('powerplants','engines','weapons','coolers','life_support','gravity_generators','sensors','shield_generators','shield_emitters')
ANNUNCIATORS={'pwr':'power','wpn':'weapons','thr':'thrusters','shld':'shields','cool':'cooling','qdrv':'quantum_drive','radr':'radar','prox':'proximity','hit':'hit','misl':'missile'}
ANNUNCIATOR_STATES=tuple('ANNUNCIATOR_STATE_'+s for s in ('NOMINAL','OFF','MINOR_FLASHING','MINOR_ON','MAJOR_FLASHING','MAJOR_ON'))
ENGINEERING_FIELDS={
    **{'power_'+key:('vehicle.state.power.'+key,'bool',()) for key in POWER_SYSTEMS},
    **{'warning_'+name:('vehicle.state.annunciators.'+key,'enum',ANNUNCIATOR_STATES) for key,name in ANNUNCIATORS.items()},
}
ACCESS_FIELDS={
    'door_open_state':('vehicle.state.doors.open_state','enum',('DOOR_OPEN_STATE_OPENED','DOOR_OPEN_STATE_CLOSED')),
    'door_lock_state':('vehicle.state.doors.lock_state','enum',('DOOR_LOCK_STATE_UNLOCKED','DOOR_LOCK_STATE_LOCKED')),
    'vehicle_lights_enabled':('vehicle.state.lights_enabled','bool',()),
}
FIELDS={
    **ENGINEERING_FIELDS,
    **ACCESS_FIELDS,
    'hydrogen_fuel_pct':(INSTRUMENTS+'hydrogen_fuel','fraction',()),
    'quantum_fuel_pct':(INSTRUMENTS+'quantum_fuel','fraction',()),
    'landing_gear':(STATE+'gear','enum',tuple('VEHICLE_COMPONENT_DEPLOYMENT_STATE_'+s for s in GEAR)),
    'landed':(STATE+'is_landed','bool',()),
    'master_mode':('vehicle.state.master_mode.mode','enum',tuple('VEHICLE_MASTER_MODE_'+s for s in MODES)),
    'vtol':(STATE+'vtol','enum',tuple('VEHICLE_COMPONENT_DEPLOYMENT_STATE_'+s for s in GEAR)),
    'transformation':(STATE+'transformation','enum',tuple('VEHICLE_COMPONENT_DEPLOYMENT_STATE_'+s for s in GEAR)),
    'quantum_spooled':('vehicle.state.master_mode.spooled','bool',()),
    **{key+'_raw':(INSTRUMENTS+key,'raw',()) for key in ('speed','altitude','radar_altitude','vertical_speed_indicator','atmospheric_density','heading')},
    'boost_engaged':(INSTRUMENTS+'boost.engaged','bool',()),
    'boost_critical':(INSTRUMENTS+'boost.critical','bool',()),
    'boost_output_raw':(INSTRUMENTS+'boost.output','raw',()),
    'boost_reserves_raw':(INSTRUMENTS+'boost.reserves','raw',()),
}
DEFINITE=('landed',*('power_'+k for k in POWER_SYSTEMS))

def descriptor_at(descriptor,path):
    from google.protobuf.descriptor import FieldDescriptor as F
    parts=path.split('.')
    for i,name in enumerate(parts):
        field=descriptor.fields_by_name.get(name)
        if field is None or field.is_repeated:return None
        if i==len(parts)-1:return field
        if field.type!=F.TYPE_MESSAGE:return None
        descriptor=field.message_type

def compatible(field,kind,names):
    from google.protobuf.descriptor import FieldDescriptor as F
    if field is None:return False
    if kind in ('fraction','raw'):return field.type in (F.TYPE_FLOAT,F.TYPE_DOUBLE)
    if kind=='bool':return field.type==F.TYPE_BOOL
    return field.type==F.TYPE_ENUM and all(n in field.enum_type.values_by_name for n in names)

def valid(key,value):
    _,kind,names=FIELDS[key]
    if kind=='fraction':return type(value) in (int,float) and math.isfinite(value) and 0<=value<=100
    if kind=='raw':return type(value) in (int,float) and math.isfinite(value) and abs(value)<=1e12
    if kind=='bool':return type(value) is bool
    return isinstance(value,str) and value in names

def project(frame,present):
    result={}
    for key,(path,kind,names) in FIELDS.items():
        field=descriptor_at(frame.DESCRIPTOR,path)
        if not compatible(field,kind,names):continue
        value=present(frame,path)
        if value is None and key in DEFINITE and present(frame,path.rpartition('.')[0]) is not None:value=False
        if kind=='fraction' and type(value) in (int,float) and math.isfinite(value) and 0<=value<=1:
            result[key]=round(value*100,4)
        elif kind=='raw' and valid(key,value):result[key]=value
        elif kind=='bool' and type(value) is bool:result[key]=value
        elif kind=='enum' and type(value) is int:
            member=field.enum_type.values_by_number.get(value)
            if member is not None and member.name in names:result[key]=member.name
    return result

def coverage(descriptor):
    return tuple((key,compatible(descriptor_at(descriptor,path),kind,names)) for key,(path,kind,names) in FIELDS.items())
