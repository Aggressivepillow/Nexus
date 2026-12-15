"""Session-only game observations. No inference of undocumented game state."""
import math
import re
import time
from dataclasses import dataclass

LOG_TTL=5
PROCESS_TTL=20
TELEMETRY_TTL=3

@dataclass(frozen=True)
class LogState:
    received: float
    process: str
    process_received: float
    status: str
    generation: int
    build: str|None
    version: str|None
    session: object
    last_change: float|None

@dataclass(frozen=True)
class Observation:
    field: str
    value: object
    source: str
    age: float|None
    scope: str

@dataclass(frozen=True)
class GameState:
    observations: tuple
    log_status: str
    telemetry_status: str
    generation: int|None
    telemetry_received: float|None=None

    def get(self,field):
        return next((item for item in self.observations if item.field==field),None)

    def describe(self):
        lines=['Unified game observations (source-separated; verify in game).',
               'Log: '+self.log_status+'; telemetry: '+self.telemetry_status+'.']
        for item in self.observations:
            age='' if item.age is None else f'; receipt age {item.age:.1f}s'
            label='build ID' if item.field=='build' else item.field
            lines.append(f'{label}: {item.value} [{item.source}; {item.scope}{age}]')
        from .flight_fields import FIELDS
        from .equipment_fields import FIELDS as EQUIPMENT_FIELDS
        from .actor_fields import FIELDS as ACTOR_FIELDS
        for field in ('process','build','version_identifier','last_session_marker','ship_class','shield_pct','hull_pct',*FIELDS,*EQUIPMENT_FIELDS,*ACTOR_FIELDS,'declared_ship','declared_location','declared_goal'):
            if self.get(field) is None:lines.append(field+': unknown')
        lines.append('Actual location, combat status and installed equipment are not established by these sources. Fuel units and flight fields require in-game verification.')
        return '\n'.join(lines)

def elapsed(stamp,now,ttl):
    if type(stamp) not in (int,float) or not math.isfinite(stamp):return None
    age=now-stamp
    return age if 0<=age<=ttl else None

def compose(log=None,telemetry=None,declared=None,*,now=None):
    now=time.monotonic() if now is None else now
    if type(now) not in (int,float) or not math.isfinite(now):raise ValueError('Invalid monotonic time.')
    observations=[];generation=None;telemetry_received=None;log_status='disabled or stale';telemetry_status='disabled'
    def add(field,value,source,age,scope):
        observations.append(Observation(field,value,source,age,scope))
    if isinstance(log,LogState):
        log_age=elapsed(log.received,now,LOG_TTL)
        if log_age is not None:
            log_status=log.status
            process_age=elapsed(log.process_received,now,PROCESS_TTL)
            if process_age is not None and log.process in ('StarCitizen.exe observed','not observed'):
                add('process',log.process,'Windows process check',process_age,'process presence only')
            if log.status=='readable':
                generation=log.generation
                if isinstance(log.build,str) and re.fullmatch(r'\d{4,12}',log.build):
                    add('build',log.build,'Game.log',log_age,'historical marker in current log generation')
                if isinstance(log.version,str) and re.fullmatch(r'[a-fA-F0-9-]{8,64}',log.version):
                    add('version_identifier',log.version,'Game.log',log_age,'historical marker, not semantic patch')
                from .awareness import Event
                if isinstance(log.session,Event) and log.session.kind in ('login','disconnect'):
                    add('last_session_marker',f'{log.session.kind} at {log.session.timestamp}','Game.log',log_age,'historical marker, not connection status')
    if telemetry is not None:
        telemetry_status,values,received=telemetry
        age=elapsed(received,now,TELEMETRY_TTL)
        if age is not None:
            telemetry_received=received
            ship=values.get('ship_class')
            if isinstance(ship,str) and re.fullmatch(r'[A-Za-z0-9_./-]{1,100}',ship):
                add('ship_class',ship,'experimental local telemetry',age,'latest frame; compatibility unverified')
            for field in ('shield_pct','hull_pct'):
                value=values.get(field)
                if type(value) in (int,float) and math.isfinite(value) and 0<=value<=100:
                    add(field,value,'experimental local telemetry',age,'latest frame; compatibility unverified')
            from .flight_fields import FIELDS,valid
            for field in FIELDS:
                value=values.get(field)
                if valid(field,value):add(field,value,'experimental local telemetry',age,'latest frame; compatibility and units unverified')
            from .equipment_fields import FIELDS as EQUIPMENT_FIELDS,valid as valid_equipment
            for field in EQUIPMENT_FIELDS:
                value=values.get(field)
                if valid_equipment(field,value):add(field,value,'experimental local telemetry',age,'latest frame; reported entries only, not complete inventory')
            from .actor_fields import FIELDS as ACTOR_FIELDS,valid as valid_actor
            for field in ACTOR_FIELDS:
                value=values.get(field)
                if valid_actor(field,value):add(field,value,'experimental local telemetry',age,'in-game actor; latest frame; units unverified')
        else:telemetry_status+='; no fresh frame'
    if isinstance(declared,dict):
        for field in ('ship','location','goal'):
            value=declared.get(field)
            if isinstance(value,str) and value.strip() and len(value)<=200 and not any(ord(c)<32 for c in value):
                add('declared_'+field,value.strip(),'player declaration',None,'not live verified')
    return GameState(tuple(observations),log_status,telemetry_status,generation,telemetry_received)
