"""Session-only receipt-time trends; not a prediction of actual vehicle survival."""
from collections import deque
import math
import re
from .condition_events import THRESHOLDS

FIELDS={**THRESHOLDS,'hydrogen_fuel_pct':20,'quantum_fuel_pct':20}
WINDOW=4
MIN_SPAN=2
MAX_SAMPLES=64

class Tracker:
    def __init__(self):
        self.reset()

    def reset(self):
        self.ship=None
        self.received=None
        self.samples={}

    def update(self,values,now):
        ship=values.get('ship_class')
        if (type(now) not in (int,float) or not math.isfinite(now)
                or not isinstance(ship,str) or not re.fullmatch(r'[A-Za-z0-9_./-]{1,100}',ship)):
            self.reset()
            return
        if ship!=self.ship or self.received is None or not 0<now-self.received<=3:
            self.reset()
        self.ship=ship
        self.received=now
        for field in FIELDS:
            v=values.get(field)
            if type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=100:
                self.samples.pop(field,None)
                continue
            rows=self.samples.setdefault(field,deque(maxlen=MAX_SAMPLES))
            if rows and v>rows[-1][1]:
                rows.clear()
            rows.append((now,v))
            while rows and now-rows[0][0]>WINDOW:
                rows.popleft()

    def report(self,now):
        if (type(now) not in (int,float) or not math.isfinite(now)
                or self.received is None or not 0<=now-self.received<=3):
            return ()
        findings=[]
        for field,threshold in FIELDS.items():
            rows=self.samples.get(field)
            if not rows or len(rows)<3:
                continue
            start,first=rows[0]
            end,last=rows[-1]
            span=end-start
            if span<MIN_SPAN or first-last<1 or last>=first:
                continue
            rate=(first-last)/span
            line=f'{field}: observed decline {rate:.2f} percentage points/s over {span:.1f}s.'
            if last>threshold:
                eta=(last-threshold)/rate
                if eta<=120:
                    line+=f' At unchanged rate, advisory threshold {threshold}% in about {eta:.0f}s.'
            else:
                line+=' Already at/below advisory threshold.'
            findings.append(line+' Receipt-time extrapolation only; verify in game.')
        return tuple(findings)
