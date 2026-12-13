"""Provider contract for future verified read-only game telemetry.
Only the replay adapter exists today; no game protocol or live sensor access.
"""
from dataclasses import dataclass
from typing import Protocol
import math

FIELDS={'shield_pct':(0,100),'fuel_pct':(0,100),'hull_pct':(0,100),'ir_signature':(0,1e15),'em_signature':(0,1e15)}

@dataclass(frozen=True)
class Observation:
    source:str
    values:dict
    observed:float
    mode:str='replay'
    def __post_init__(self):
        if self.mode!='replay':raise ValueError('No verified live provider is installed')
        if not isinstance(self.source,str) or not self.source.strip() or len(self.source)>100:raise ValueError('Source required')
        if type(self.observed) not in (int,float) or not math.isfinite(self.observed) or self.observed<0:raise ValueError('Invalid timestamp')
        if not isinstance(self.values,dict) or not set(self.values)<=FIELDS.keys():raise ValueError('Unknown telemetry field')
        for name,value in self.values.items():
            if type(value) not in (int,float) or not math.isfinite(value) or not FIELDS[name][0]<=value<=FIELDS[name][1]:raise ValueError('Invalid telemetry value')
        from types import MappingProxyType
        object.__setattr__(self,'values',MappingProxyType(dict(self.values)))

class TelemetryProvider(Protocol):
    def poll(self)->Observation|None: ...

class ReplayProvider:
    def __init__(self,frames):self.frames=iter(frames)
    def poll(self):
        frame=next(self.frames,None)
        if frame is not None and (not isinstance(frame,Observation) or frame.mode!='replay'):raise ValueError('Invalid replay frame')
        return frame

def describe(observation):
    if observation is None:return 'Structured telemetry unavailable; no sensor readings inferred.'
    return 'REPLAY ONLY — '+observation.source+'; '+', '.join(f'{key}: {observation.values.get(key,"unknown")}' for key in FIELDS)
