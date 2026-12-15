"""Experimental condition observations, not combat or unique vehicle identity."""
import math
import re
from dataclasses import dataclass

MAX_GAP=3
CHANGE=10
THRESHOLDS={'shield_pct':25,'hull_pct':50}

@dataclass(frozen=True)
class ConditionEvent:
    ship_class: str
    field: str
    previous: float
    current: float
    received: float
    kind: str

    def describe(self):
        label={'shield_pct':'Shield','hull_pct':'Hull'}[self.field]
        delta=self.current-self.previous
        return (f'{label} observation for {self.ship_class}: {self.previous:g}% → {self.current:g}% '
                f'({delta:+g} percentage points). Experimental telemetry; verify in game. '
                'Cause and unique vehicle identity are unknown.')

class Detector:
    """Single-stream baselines. Missing fields invalidate only their own baseline."""
    def __init__(self):
        self.reset()

    def reset(self):
        self.ship=None;self.received=None;self.baselines={};self.previous={}

    def update(self,values,now):
        if type(now) not in (int,float) or not math.isfinite(now):
            self.reset();return ()
        ship=values.get('ship_class')
        if not isinstance(ship,str) or not re.fullmatch(r'[A-Za-z0-9_./-]{1,100}',ship):
            self.reset();return ()
        if ship!=self.ship or self.received is None or not 0<now-self.received<=MAX_GAP:
            self.reset()
        self.ship=ship;self.received=now
        events=[]
        for field,threshold in THRESHOLDS.items():
            value=values.get(field)
            if type(value) not in (int,float) or not math.isfinite(value) or not 0<=value<=100:
                self.baselines.pop(field,None);self.previous.pop(field,None);continue
            baseline=self.baselines.setdefault(field,value)
            prior=self.previous.get(field,value)
            self.previous[field]=value
            crossed=prior>threshold>=value
            if crossed or abs(value-baseline)>=CHANGE:
                kind='low crossing' if crossed else 'decrease' if value<baseline else 'increase'
                events.append(ConditionEvent(ship,field,prior if crossed else baseline,value,now,kind))
                self.baselines[field]=value
        return tuple(events)
