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


def replay_json(path):
    """Explicit offline observations, never a live provider or source of alerts."""
    from pathlib import Path
    from .core import strict_small_json
    with Path(path).open('rb') as stream:
        raw=stream.read(1024*1024+1)
    if len(raw)>1024*1024:raise ValueError('Structured replay exceeds 1 MiB.')
    obj=strict_small_json(raw.decode('utf-8'))
    if not isinstance(obj,dict) or set(obj)!={'format','source','frames'} or obj['format']!='sc-copilot-replay-v1':
        raise ValueError('Expected sc-copilot-replay-v1 with source and frames.')
    frames=obj['frames']
    if not isinstance(frames,list) or not 1<=len(frames)<=5000:raise ValueError('Replay requires 1–5000 frames.')
    previous=-1; stats={}; latest=None; first=None
    for frame in frames:
        if not isinstance(frame,dict) or set(frame)!={'observed','values'}:raise ValueError('Each frame requires observed and values.')
        obs=Observation(obj['source'],frame['values'],frame['observed'])
        if obs.observed<=previous:raise ValueError('Replay timestamps must be strictly increasing.')
        previous=obs.observed;latest=obs
        if first is None:first=obs
        for field,val in obs.values.items():
            old=stats.get(field,(val,val,0));stats[field]=(min(old[0],val),max(old[1],val),old[2]+1)
    lines=[f'REPLAY ONLY — {len(frames)} historical/user-entered observations. No live state, alerts or account changes.',describe(latest)]
    lines.append(f'Elapsed recorded time: {latest.observed-first.observed:g} seconds; no interpolation.')
    for field in FIELDS:
        if field in stats:
            lo,hi,n=stats[field];lines.append(f'{field}: min {lo:g}; max {hi:g}; present {n}/{len(frames)} frames.')
            if field in first.values and field in latest.values:lines.append(f'  Recorded endpoint change: {latest.values[field]-first.values[field]:+g}.')
        else:lines.append(f'{field}: not recorded.')
    return '\n'.join(lines)

@dataclass(frozen=True)
class ProviderStatus:
    name:str
    mode:str
    available:bool
    reason:str

def provider_status():
    """Build capability manifest, not a claim of CIG approval."""
    return (
        ProviderStatus('historical replay','replay',True,'User-selected historical observations; no live alerts.'),
        ProviderStatus('manual HUD reports','manual',True,'Player declarations with expiration; never verified game state.'),
        ProviderStatus('official game telemetry (CIG SDK 5.0.4 API)','official',True,'Opt-in read-only stream from the game on this computer, with your Game Telemetry Passphrase.'),
        ProviderStatus('live game telemetry','live',False,'No other live adapter (community descriptors, memory or network) is authorized.'),
    )

def open_provider(mode,frames=()):
    """Only the offline replay adapter can be instantiated here."""
    if mode!='replay':raise PermissionError('Requested telemetry adapter is unavailable in this build.')
    return ReplayProvider(frames)

def capability_report():
    return '\n'.join(['Telemetry provider availability — no live authorization asserted.']+[f'{p.name}: {"available" if p.available else "blocked"}; {p.reason}' for p in provider_status()])
