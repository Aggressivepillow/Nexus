"""Experimental annunciator notices; no inferred equipment failure or combat."""
import math
import re
from .flight_fields import ANNUNCIATORS,valid

FIELDS=tuple('warning_'+name for name in ANNUNCIATORS.values())
COOLDOWN=60
TTL=3
MAX_NOTICES=3

def severity(field,value):
    if not valid(field,value):return None
    if '_MAJOR_' in value:return 2
    if '_MINOR_' in value:return 1
    return 0

def describe(field,value):
    name=field.removeprefix('warning_').replace('_',' ').title()
    status=value.removeprefix('ANNUNCIATOR_STATE_').replace('_',' ').lower()
    return f'{name}: reported {status} indicator. Check the corresponding in-game display; cause and component health are unknown.'

class Tracker:
    """Confirm severity across distinct frames; flashing/steady changes are not escalation."""
    def __init__(self):
        self.last_notified={}
        self.reset()

    def reset(self):
        self.ship=None;self.received=None;self.pending={};self.confirmed={};self.notices={}

    def update(self,values,now):
        ship=values.get('ship_class')
        if type(now) not in (int,float) or not math.isfinite(now) or not isinstance(ship,str) or not re.fullmatch(r'[A-Za-z0-9_./-]{1,100}',ship):
            self.reset();return
        if ship!=self.ship or self.received is None or not 0<now-self.received<=TTL:
            self.reset()
        self.ship=ship;self.received=now
        for field in FIELDS:
            level=severity(field,values.get(field))
            if level is None or level==0:
                self.pending.pop(field,None);self.confirmed.pop(field,None);self.notices.pop(field,None)
                continue
            if self.confirmed.get(field)==level:
                self.pending.pop(field,None);continue
            if field in self.notices and self.notices[field][0]!=level:self.notices.pop(field,None)
            prior=self.pending.get(field)
            if prior is None or prior[0]!=level:
                self.pending[field]=(level,now);continue
            if now-prior[1]<1:continue
            old=self.confirmed.get(field,0)
            self.confirmed[field]=level;self.pending.pop(field,None)
            if level>old:self.notices[field]=(level,now,ship)

    def drain(self,values,received,now):
        if type(now) not in (int,float) or not math.isfinite(now):return ()
        admitted=[]
        candidates=sorted(self.notices.items(),key=lambda item:(-item[1][0],item[0]))
        for field,(level,stamp,ship) in candidates:
            value=values.get(field)
            if (received is None or not 0<=now-received<=TTL or not 0<=now-stamp<=TTL
                or values.get('ship_class')!=ship or severity(field,value)!=level):
                self.notices.pop(field,None);continue
            key=(field,level)
            if now-self.last_notified.get(key,-math.inf)<COOLDOWN:
                self.notices.pop(field,None);continue
            if len(admitted)>=MAX_NOTICES:continue
            self.last_notified[key]=now
            self.notices.pop(field,None)
            admitted.append((level,describe(field,value)))
        return tuple(admitted)
