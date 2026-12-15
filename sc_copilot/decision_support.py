"""Deterministic, read-only in-game recommendations from one observation snapshot."""
from dataclasses import dataclass
from .survival_advisor import read
from .condition_advisor import assess,value
from .fuel_advisor import FIELDS as FUEL_FIELDS,band,guidance
from .engineering_alerts import FIELDS as WARNING_FIELDS,severity,describe
from .engineering_observations import observed
from .activity_advisor import activity,role_guidance

@dataclass(frozen=True)
class Recommendation:
    priority:int
    source:str
    message:str

def recommendations(state):
    items=[]
    def add(priority,source,message):
        items.append(Recommendation(priority,source,message))
    if read(state,'environment_breathable') is False:
        add(0,'survival','Non-breathable atmosphere flag: verify suit, oxygen and return access in game.')
    for field in WARNING_FIELDS:
        flag=observed(state,field)
        level=severity(field,flag)
        if level in (1,2):
            add(1 if level==2 else 5,'engineering',describe(field,flag))
    for field,label in FUEL_FIELDS.items():
        v=value(state,field)
        level=band(v)
        if level in ('critical','low'):
            add(2 if level=='critical' else 4,'fuel',f'{label}: {v:g}% ({level}). '+guidance(field))
    for advisory in assess(state):
        if advisory.priority<2:
            add(3 if advisory.priority==0 else 4,'condition',advisory.condition+' '+advisory.guidance)
    for line in role_guidance(state):
        add(6,'role',line)
    return tuple(sorted(items,key=lambda row:row.priority))

def report(state,*,compact=False):
    items=recommendations(state)
    if compact:
        # Only the most urgent recommendation enters the leading context.
        urgent=next((row for row in items if row.priority<6),None)
        return 'Priority check (experimental): '+urgent.message if urgent else ''
    lines=['Unified decision support — fresh experimental observations; verify in game.']
    for row in items[:10]:
        lines.append(f'Priority {row.priority+1} | {row.source}: {row.message}')
    if len(items)>10:lines.append(f'{len(items)-10} additional checks omitted; review individual advisors.')
    if not items:lines.append('No prioritized checks from available observations; missing data does not establish safety.')
    lines.append(activity(state))
    lines.append('Priorities are application-defined, not game-certified severity. No automatic game actions or departure clearance.')
    return '\n'.join(lines)
