"""Experimental fuel observations; no inferred range, consumption or destination."""
from dataclasses import dataclass
import math
import re
from .condition_advisor import value

FIELDS={'hydrogen_fuel_pct':'Hydrogen fuel','quantum_fuel_pct':'Quantum fuel'}
LOW=20
CRITICAL=10
RECOVERY=25
COOLDOWN=60

def band(v, low=LOW):
    if type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=100:return None
    if v<=CRITICAL:return 'critical'
    if v<=low:return 'low'
    return 'above threshold'

def guidance(field):
    if field=='hydrogen_fuel_pct':
        return 'Verify the hydrogen indicator and consider reducing unnecessary travel or seeking a verified refueling facility.'
    return 'Verify quantum fuel and intended route in game before committing to a jump; consider a verified refueling facility.'

def report(state):
    lines=['Experimental fuel assessment; verify fraction units and indicators in game.']
    for field,label in FIELDS.items():
        v=value(state,field)
        level=band(v)
        if level is None:lines.append(label+': unknown.')
        else:
            lines.append(f'{label}: {v:g}% ({level}).'+(' '+guidance(field) if level!='above threshold' else ' Not a range or readiness guarantee.'))
    lines.append('Thresholds are application-defined; remaining range, consumption and reachable refueling locations are not established.')
    return '\n'.join(lines)

@dataclass(frozen=True)
class FuelNotice:
    field: str
    ship: str
    received: float
    level: str

class Tracker:
    """Confirm low readings across distinct consecutive frames. Keep cooldowns across reconnects."""
    def __init__(self):
        self.last_notified={}
        self.reset()

    def reset(self):
        self.ship=None;self.received=None;self.pending={};self.confirmed={};self.notices={}

    def update(self,values,now):
        ship=values.get('ship_class')
        if type(now) not in (int,float) or not math.isfinite(now) or not isinstance(ship,str) or not re.fullmatch(r'[A-Za-z0-9_./-]{1,100}',ship):
            self.reset();return
        if ship!=self.ship or self.received is None or not 0<now-self.received<=3:
            self.reset()
        self.ship=ship;self.received=now
        for field in FIELDS:
            v=values.get(field);level=band(v)
            if level is None:
                self.pending.pop(field,None);self.confirmed.pop(field,None);self.notices.pop(field,None);continue
            if level=='above threshold':
                self.pending.pop(field,None);self.notices.pop(field,None)
                if v>=RECOVERY:self.confirmed.pop(field,None)
                continue
            prior=self.confirmed.get(field)
            if prior=='critical' or prior==level:
                self.pending.pop(field,None);continue
            pending=self.pending.get(field)
            if pending is None or pending[0]!=level:
                self.pending[field]=(level,now);continue
            if now-pending[1]<1:continue
            self.confirmed[field]=level;self.pending.pop(field,None)
            self.notices[field]=FuelNotice(field,ship,now,level)

    def drain(self,values,received,now):
        messages=[]
        for field,notice in tuple(self.notices.items()):
            v=values.get(field)
            level=band(v)
            if (received is not None and 0<=now-received<=3 and 0<=now-notice.received<=3
                and values.get('ship_class')==notice.ship and level==notice.level):
                key=(field,level)
                if now-self.last_notified.get(key,-math.inf)>=COOLDOWN:
                    self.last_notified[key]=now
                    messages.append((0 if level=='critical' else 1,f'{FIELDS[field]} observation: {v:g}% ({level}). '+guidance(field)+' Experimental reading; verify in game.'))
        self.notices.clear()
        return tuple(message for _,message in sorted(messages))
