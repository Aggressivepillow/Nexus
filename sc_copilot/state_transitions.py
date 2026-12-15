"""Session-only observation transitions, never inferred flight or combat states."""
from dataclasses import dataclass
import math

from .flight_fields import FIELDS as FLIGHT_FIELDS,ENGINEERING_FIELDS,ACCESS_FIELDS,valid
from .fuel_advisor import band
from .actor_fields import FIELDS as ACTOR_FIELDS,valid as valid_actor
from .equipment_fields import FIELDS as EQUIPMENT_FIELDS
ACTOR_TRANSITIONS=('actor_locomotion','actor_crew_role','actor_seat_name','environment_breathable')

FLIGHT_TRANSITIONS=('hydrogen_fuel_pct','quantum_fuel_pct','landing_gear','landed','master_mode','vtol','transformation','quantum_spooled','boost_engaged','boost_critical',*ENGINEERING_FIELDS,*ACCESS_FIELDS)
VEHICLE_FIELDS=('shield_pct','hull_pct',*FLIGHT_TRANSITIONS)
FIELDS=('process','build','ship_class',*VEHICLE_FIELDS,*ACTOR_TRANSITIONS)
THRESHOLDS={'shield_pct':25,'hull_pct':50}
TELEMETRY_FIELDS=('ship_class',*VEHICLE_FIELDS,*ACTOR_TRANSITIONS)

@dataclass(frozen=True)
class Transition:
    field: str
    previous: str
    current: str
    received: float

    def describe(self):
        return f'{self.field}: {self.previous} → {self.current}. Observation transition only; verify in game.'

def project(state):
    values={}
    for field in FIELDS:
        item=state.get(field)
        if item is None:values[field]='unknown'
        elif field in THRESHOLDS:
            values[field]='low' if item.value<=THRESHOLDS[field] else 'above advisory threshold'
        elif field in FLIGHT_FIELDS:
            if not valid(field,item.value):values[field]='unknown'
            elif field.endswith('_fuel_pct'):values[field]=band(item.value)
            else:values[field]=str(item.value)
        elif field in ACTOR_TRANSITIONS:values[field]=str(item.value) if valid_actor(field,item.value) else 'unknown'
        else:values[field]=str(item.value)
    values['telemetry availability']='recognized fields' if any(state.get(f) is not None for f in ('ship_class','shield_pct','hull_pct',*FLIGHT_FIELDS,*ACTOR_FIELDS,*EQUIPMENT_FIELDS)) else 'no recognized fields'
    values['log availability']='readable' if state.log_status=='readable' else 'unavailable or stale'
    return values

class Tracker:
    """Two consecutive samples at least one second apart confirm a change.
    Initial state is silent. A long sampling gap establishes a new baseline.
    """
    def __init__(self):
        self.reset()

    def reset(self):
        self.stable={};self.pending={};self.last=None;self.ship=None;self.generation=None

    def update(self,state,now):
        if type(now) not in (int,float) or not math.isfinite(now):
            self.reset();return ()
        if self.last is not None and now<=self.last:return ()
        values=project(state)
        if self.last is None or now-self.last>5:
            self.reset();self.stable=values;self.last=now
            self.ship=values['ship_class'];self.generation=state.generation
            return ()
        self.last=now
        # Do not compare vehicle observations across different or unknown classes.
        if values['ship_class']!=self.ship or values['ship_class']=='unknown':
            for field in VEHICLE_FIELDS:
                self.stable[field]=values[field];self.pending.pop(field,None)
        self.ship=values['ship_class']
        # A changed log generation is not evidence of a new build.
        if state.generation!=self.generation:
            self.stable['build']=values['build'];self.pending.pop('build',None)
        self.generation=state.generation
        events=[]
        for field,value in values.items():
            previous=self.stable.get(field,'unknown')
            if value==previous:self.pending.pop(field,None);continue
            pending=self.pending.get(field)
            if pending is None or pending[0]!=value:
                self.pending[field]=(value,now,state.telemetry_received);continue
            if now-pending[1]<1:continue
            # A second UI poll of a cached frame is not independent evidence.
            if field in TELEMETRY_FIELDS and value!='unknown':
                stamp=state.telemetry_received
                if stamp is None or pending[2] is None or stamp<=pending[2]:continue
            self.stable[field]=value;self.pending.pop(field,None)
            events.append(Transition(field,previous,value,now))
        return tuple(events)
