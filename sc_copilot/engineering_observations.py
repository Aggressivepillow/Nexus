"""Experimental power flags and annunciators, not component diagnostics."""
from .flight_fields import POWER_SYSTEMS,ANNUNCIATORS,valid
from .game_state import TELEMETRY_TTL
import math

def observed(state,key):
    item=state.get(key)
    if item is None or item.source!='experimental local telemetry':return None
    if type(item.age) not in (int,float) or not math.isfinite(item.age) or not 0<=item.age<=TELEMETRY_TTL:return None
    return item.value if valid(key,item.value) else None

def report(state,*,compact=False):
    power={name:observed(state,'power_'+name) for name in POWER_SYSTEMS}
    indicators={name:observed(state,'warning_'+name) for name in ANNUNCIATORS.values()}
    warnings=[]
    for name,value in indicators.items():
        if value is not None and ('_MAJOR_' in value or '_MINOR_' in value):
            warnings.append((0 if '_MAJOR_' in value else 1,name,value.removeprefix('ANNUNCIATOR_STATE_').replace('_',' ').lower()))
    lines=['Experimental engineering observations; verify in game.']
    for _,name,status in sorted(warnings):
        lines.append(f'{name.replace("_"," ").title()}: reported {status} indicator. Check corresponding in-game display.')
    if not warnings:lines.append('No recognized major/minor indicators; missing data does not imply nominal systems.')
    if not compact:
        for name,flag in power.items():
            status='reported true' if flag is True else 'reported false' if flag is False else 'unknown'
            lines.append(f'{name.replace("_"," ").title()} power: {status}.')
        for name,status in indicators.items():
            if status is not None and ('_MAJOR_' in status or '_MINOR_' in status):continue
            lines.append(f'{name.replace("_"," ").title()} indicator: '+(status.removeprefix('ANNUNCIATOR_STATE_').lower() if status else 'unknown')+'.')
    else:
        lines.append(f'Explicit power flags: {sum(v is not None for v in power.values())}/{len(power)}; recognized indicators: {sum(v is not None for v in indicators.values())}/{len(indicators)}.')
    lines.append('Power flags do not establish capacity, allocation, installed equipment or component health. No fault cause or combat status inferred.')
    return '\n'.join(lines)
