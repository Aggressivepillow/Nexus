"""In-game survival observations only; no medical or atmosphere safety inference."""
import math
from .actor_fields import GAUGES,valid
from .game_state import TELEMETRY_TTL

def read(state,key):
    item=state.get(key)
    if item is None or item.source!='experimental local telemetry' or not valid(key,item.value):return None
    if type(item.age) not in (int,float) or not math.isfinite(item.age) or not 0<=item.age<=TELEMETRY_TTL:return None
    return item.value

def ratio(state,gauge):
    if gauge not in GAUGES:return None
    current=read(state,'actor_'+gauge+'_current')
    maximum=read(state,'actor_'+gauge+'_max')
    if current is None or maximum is None or not 0<=current<=maximum or maximum<=0:return None
    return current/maximum*100

WARNING='Game reports a non-breathable atmosphere. Verify the game HUD, suit and oxygen indicators before continuing. This is an experimental observation, not proof of exposure.'

def report(state):
    lines=['Experimental character survival assessment (in-game only).']
    for gauge in GAUGES:
        pct=ratio(state,gauge)
        lines.append(gauge.replace('_',' ').title()+(': '+f'{pct:.1f}% of reported maximum (arithmetic only; direction unverified).' if pct is not None else ': usable current/max ratio unavailable.'))
    breathable=read(state,'environment_breathable')
    if breathable is False:lines.append(WARNING)
    elif breathable is True:lines.append('Atmosphere flag reported true; does not establish safety.')
    else:lines.append('Atmosphere flag unknown; verify the game HUD.')
    lines.append('No health, hunger, thirst, temperature or oxygen severity thresholds inferred. Remaining oxygen duration is unknown.')
    return '\n'.join(lines)

class Tracker:
    """Only a "not breathable" from an environment block that arrived can trigger (actor_fields.ZEROES); a missing block never does."""
    def __init__(self):
        self.last_notified=-math.inf
        self.reset()

    def reset(self):
        self.received=None;self.started=None;self.confirmed=False;self.pending=None

    def update(self,values,now):
        if type(now) not in (int,float) or not math.isfinite(now):
            self.reset();return
        if self.received is None or not 0<now-self.received<=TELEMETRY_TTL:self.reset()
        self.received=now
        if values.get('environment_breathable') is not False:
            self.started=None;self.confirmed=False;self.pending=None;return
        if self.confirmed:return
        if self.started is None:self.started=now;return
        if now-self.started>=1:
            self.confirmed=True;self.pending=now

    def drain(self,values,received,now):
        pending=self.pending;self.pending=None
        if pending is None or received is None or not 0<=now-pending<=TELEMETRY_TTL or not 0<=now-received<=TELEMETRY_TTL:return ()
        if values.get('environment_breathable') is not False or now-self.last_notified<60:return ()
        self.last_notified=now
        return (WARNING,)
