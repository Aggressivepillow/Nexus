"""Read-only assessment of experimental observations, not a diagnosis of game state."""
from dataclasses import dataclass
import math
from .game_state import TELEMETRY_TTL
from .condition_events import THRESHOLDS

@dataclass(frozen=True)
class Advisory:
    field: str
    priority: int
    condition: str
    guidance: str

def value(state,field):
    item=state.get(field)
    if item is None or item.source!='experimental local telemetry':return None
    if type(item.age) not in (int,float) or not math.isfinite(item.age) or not 0<=item.age<=TELEMETRY_TTL:return None
    if type(item.value) not in (int,float) or not math.isfinite(item.value) or not 0<=item.value<=100:return None
    return item.value

def assess(state):
    findings=[]
    for field,threshold in THRESHOLDS.items():
        observed=value(state,field)
        label='Shield' if field=='shield_pct' else 'Hull'
        if observed is None:
            findings.append(Advisory(field,3,label+' condition unknown.',f'Check {label.lower()} indicators in game; no usable observation.'))
        elif observed<=threshold:
            if field=='hull_pct':
                guidance='Review damage and component status in game; consider disengaging from the current activity and seeking repair when appropriate.'
            else:
                guidance='Check shield indicators, power allocation and whether recovery is possible; consider moving away from hazards if safe.'
            findings.append(Advisory(field,0 if field=='hull_pct' else 1,f'{label} observation {observed:g}% (at/below advisory threshold {threshold}%).',guidance))
        else:
            findings.append(Advisory(field,2,f'{label} observation {observed:g}% (above advisory threshold {threshold}%).','This reading alone does not establish readiness, remaining component health or safety.'))
    return tuple(sorted(findings,key=lambda a:(a.priority,a.field)))

def report(state,*,compact=False):
    findings=assess(state)
    lines=['Experimental ship condition assessment; verify in game.']
    if compact:
        lines.extend(a.condition+' '+a.guidance for a in findings if a.priority<2)
        if not any(a.priority<2 for a in findings):
            lines.append('No observed threshold breach; unknown readings are not evidence of readiness.')
        unknown=[a.field for a in findings if a.priority==3]
        if unknown:lines.append('Unavailable: '+', '.join(unknown)+'.')
    else:
        lines.extend(a.condition+' '+a.guidance for a in findings)
        lines.append('Not assessed: fuel, power, cooling, ammunition, individual component damage, location and combat status.')
    lines.append('Advisory thresholds are application-defined; cause and unique vehicle identity are unknown. No automatic game controls.')
    return '\n'.join(lines)
