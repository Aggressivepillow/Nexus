"""Session-only player-entered HUD readings, never represented as live telemetry."""
import math
import re
from .fuel_advisor import FIELDS,LOW,CRITICAL,band,guidance
from .fuel_trend import FuelTrend
from .hud_decline import ConditionTrend
from .condition_events import THRESHOLDS

DEFAULT_LIMITS={**THRESHOLDS, **dict.fromkeys(FIELDS,LOW)}
MIN_LIMITS={key:CRITICAL+1 if key in FIELDS else 1 for key in DEFAULT_LIMITS}


def load_limits(settings):
    limits=DEFAULT_LIMITS.copy()
    for field in limits:
        raw=settings.value('warnings/'+field)
        if isinstance(raw,str) and raw.isascii() and raw.isdigit() and len(raw)<=3:
            raw=int(raw)
        if type(raw) is int and MIN_LIMITS[field]<=raw<=100:
            limits[field]=raw
    return limits


TTL=120
LABELS={'shield_pct':'Shield','hull_pct':'Hull','hydrogen_fuel_pct':'Hydrogen fuel','quantum_fuel_pct':'Quantum fuel','environment_breathable':'Atmosphere'}

def valid_time(now):
    if type(now) not in (int,float) or not math.isfinite(now) or now<0:raise ValueError('Invalid observation time.')

class ManualAwareness:
    def __init__(self,limits=None):
        self.limits=DEFAULT_LIMITS.copy()
        self.clear()
        if limits is not None:self.set_limits(limits)

    def set_limits(self,limits):
        if limits.keys()!=DEFAULT_LIMITS.keys() or any(
                type(v) is not int or not MIN_LIMITS[k]<=v<=100 for k,v in limits.items()):
            raise ValueError('Invalid HUD thresholds.')
        changed={k for k in limits if limits[k]!=self.limits[k]}
        self.limits=limits.copy()
        for key,trend in self.conditions.items():
            trend.threshold=self.limits[key]
        self.announced={pair for pair in self.announced if pair[0] not in changed}


    def clear(self):
        self.values={};self.announced=set()
        self.trends={key:FuelTrend() for key in FIELDS}
        self.conditions={key:ConditionTrend(self.limits[key]) for key in THRESHOLDS}
    def update(self,field,value,now):
        valid_time(now)
        if field not in LABELS:raise ValueError('Unknown reading.')
        if value is None:
            self.values.pop(field,None)
            if field in self.trends:self.trends[field]=FuelTrend()
            if field in self.conditions:self.conditions[field]=ConditionTrend(self.limits[field])
            self.announced={k for k in self.announced if k[0]!=field}
            return
        if field=='environment_breathable':
            if type(value) is not bool:raise ValueError('Expected a displayed atmosphere flag.')
        elif type(value) not in (int,float) or not math.isfinite(value) or not 0<=value<=100:
            raise ValueError('Expected 0–100 percent.')
        previous=self.values.get(field)
        if previous is None or not 0<=now-previous[1]<=TTL:
            self.announced={k for k in self.announced if k[0]!=field}
        if field in self.trends:self.trends[field].add(now,value,TTL)
        if field in self.conditions:self.conditions[field].add(now,value)
        self.values[field]=(value,now)
        active={(f,level) for _,f,level,_ in self.warnings(now)}
        self.announced.intersection_update(active)
    def fresh(self,now):
        valid_time(now)
        return {k:(v,now-t) for k,(v,t) in self.values.items() if 0<=now-t<=TTL}
    def estimate(self,field,now):
        if field in self.conditions:
            return self.conditions[field].estimate(now)
        if field in self.trends and field in self.fresh(now):
            return self.trends[field].estimate(self.limits[field])
        return None

    def warnings(self,now):
        result=[]
        for field,(value,age) in self.fresh(now).items():
            if field=='environment_breathable' and value is False:
                result.append((0,field,'nonbreathable','Check suit, oxygen and return access in game.'))
            elif field in ('hydrogen_fuel_pct','quantum_fuel_pct'):
                level=band(value,self.limits[field])
                if level in ('critical','low'):
                    result.append((1 if level=='critical' else 3,field,level,guidance(field)))
                else:
                    forecast=self.estimate(field,now)
                    if forecast and forecast.approaching:
                        result.append((7,field,'forecast',forecast.describe(LABELS[field])))
            elif field in THRESHOLDS and value<=self.limits[field]:
                result.append((2 if field=='hull_pct' else 4,field,'low','Verify condition and consider repair or recovery before continuing.'))
            elif field in THRESHOLDS:
                forecast=self.estimate(field,now)
                if forecast and forecast.approaching:
                    priority=5 if field=='hull_pct' else 6
                    result.append((priority,field,'forecast',forecast.describe(LABELS[field])))
        return tuple(sorted(result))
    def message(self,row,now):
        _,field,level,advice=row
        value,age=self.fresh(now)[field]
        if level=='forecast':return f'{advice} Last report {age:.0f}s ago.'
        reading='non-breathable' if field=='environment_breathable' else f'{value:g}%'
        return f'Player-reported {LABELS[field]}: {reading}, entered {age:.0f} seconds ago. {advice}'
    def new_warnings(self,now):
        rows=self.warnings(now)
        active={(field,level) for _,field,level,_ in rows}
        fresh=[self.message(row,now) for row in rows if (row[1],row[2]) not in self.announced]
        self.announced=active
        return tuple(fresh)
    def report(self,now):
        fresh=self.fresh(now)
        lines=['Manual HUD context (player-entered, not live verified; expires after 120 seconds).']
        for field,label in LABELS.items():
            if field not in fresh:lines.append(f'{label}: unknown or expired.')
            else:
                v,age=fresh[field]
                reading=('breathable' if v else 'non-breathable') if field=='environment_breathable' else f'{v:g}%'
                lines.append(f'{label}: {reading}; entered {age:.0f}s ago.')
        for field in (*THRESHOLDS,*FIELDS):
            forecast=self.estimate(field,now)
            if forecast and not forecast.approaching:
                lines.append(forecast.describe(LABELS[field]))
        lines.extend(self.message(row,now) for row in self.warnings(now))
        lines.append('Missing or non-warning readings do not establish safety. No automatic game actions.')
        return '\n'.join(lines)

VOICE_FIELDS={'shield':'shield_pct','shields':'shield_pct','hull':'hull_pct','hydrogen fuel':'hydrogen_fuel_pct','quantum fuel':'quantum_fuel_pct'}
def voice_reading(text):
    if not isinstance(text,str) or len(text)>160 or any(ord(c)<32 for c in text):return None
    phrase=' '.join(text.strip().casefold().rstrip('.!?').split())
    match=re.fullmatch(r'report (shield|shields|hull|hydrogen fuel|quantum fuel) (100|[0-9]{1,2}) ?(?:percent|%)',phrase)
    if match:return VOICE_FIELDS[match[1]],int(match[2])
    if phrase in ('report atmosphere non-breathable','report atmosphere non breathable'):return 'environment_breathable',False
    if phrase=='report atmosphere breathable':return 'environment_breathable',True
    return None

def voice_response(store,text,now):
    entry=voice_reading(text)
    if entry is not None:
        field,value=entry
        store.update(field,value,now)
        reading=('breathable' if value else 'non-breathable') if field=='environment_breathable' else f'{value:g}%'
        lines=[f'Player-reported {LABELS[field]} recorded: {reading}. Expires in 120 seconds.']
        warnings=store.warnings(now)
        if warnings:lines.append(store.message(warnings[0],now))
        forecast=store.estimate(field,now)
        if forecast and (not warnings or warnings[0][1:3]!=(field,'forecast')):
            lines.append(forecast.describe(LABELS[field]))
        return ' '.join(lines)
    if isinstance(text,str) and text.strip().casefold().rstrip('?! .') in ('report ship status','what is my reported ship status','what are my current priorities'):
        return store.report(now)
    return None
