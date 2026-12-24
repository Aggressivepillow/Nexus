"""What the AI knows about the player's situation without being told: one compact, bounded brief per question.

Built from the latest fresh official telemetry frame, the player's declared profile and the saved hangar. The brief
goes into the required part of the prompt (so it survives the light model's budget), and heads_up() lists urgent
things the player did not ask about, using the same limits as the glance strip. Advice only; nothing is sent.
"""
import math
import sqlite3
import time
from .glance import DEFAULT_LIMITS,percent_level,number,lit
from .ship_state import POWER

LIGHT_LIMIT=360
FULL_LIMIT=900
CONTRACT_WARN_MIN=10
LABELS=(('shield_pct','shields'),('hull_pct','hull'),('hydrogen_fuel_pct','H2'),('quantum_fuel_pct','QT'))


def clip(text,limit):
    text=' '.join(str(text).split())
    return text if len(text)<=limit else text[:limit-1].rstrip()+'…'


def minutes_left(values,now_ms):
    end=values.get('contract_ends_ms')
    if type(end) not in (int,float) or not math.isfinite(end):return None
    return (end-(time.time()*1000 if now_ms is None else now_ms))/60000


def live_parts(values,now_ms=None):
    from .actor_situation import where
    parts=[]
    ship=values.get('ship_class')
    readings=', '.join(f'{label} {values[key]:.0f}%' for key,label in LABELS if number(values.get(key)))
    if isinstance(ship,str) or readings:parts.append(' '.join(p for p in (clip(ship,60) if isinstance(ship,str) else 'ship',readings) if p))
    place=where(values)
    if place:
        law=[clip(values['jurisdiction'],40)] if isinstance(values.get('jurisdiction'),str) and values['jurisdiction'] else []
        if values.get('armistice_zone') is True:law.append('armistice')
        parts.append('at '+clip(place,90)+(' ('+', '.join(law)+')' if law else ''))
    crime=values.get('crime_stat')
    if type(crime) is int:parts.append(f'CrimeStat {crime}' if crime>0 else 'no CrimeStat')
    if values.get('qt_state') in ('aligning','traveling'):
        qt='quantum '+values['qt_state']
        if isinstance(values.get('qt_destination'),str):qt+=' to '+clip(values['qt_destination'],40)
        eta=values.get('qt_eta_s')
        if type(eta) in (int,float) and math.isfinite(eta) and eta>=0:qt+=f' ETA {eta:.0f}s'
        parts.append(qt)
    if isinstance(values.get('contract_title'),str):
        c='contract '+clip(values['contract_title'],50)
        if type(values.get('contract_total')) is int:c+=f' {values.get("contract_done",0)}/{values["contract_total"]}'
        left=minutes_left(values,now_ms)
        if left is not None:c+=f', {max(0,left):.0f} min left'
        if isinstance(values.get('contract_objective'),str):c+=', next: '+clip(values['contract_objective'],60)
        parts.append(c)
    if type(values.get('actor_uec_balance')) is int and values['actor_uec_balance']>=0:parts.append(f'{values["actor_uec_balance"]:,} aUEC')
    if values.get('actor_locomotion')=='ACTOR_LOCOMOTION_STATE_ON_FOOT':parts.append('on foot')
    elif values.get('actor_locomotion')=='ACTOR_LOCOMOTION_STATE_EVA':parts.append('in EVA')
    if any(values.get(key) is not None for key in POWER):
        off=[label for key,label in POWER.items() if values.get(key) is False and key!='power_gravity_generators']
        parts.append(('powered off: '+', '.join(off)+'; ' if off else '')+'power pips not reported by the game')
    from .body_ask import readings
    if body:=readings(values):parts.append(body.rstrip('.').lower())
    lights=[name.replace('_',' ') for name,_ in lit(values)[:4]]
    if lights:parts.append('warning lights: '+', '.join(lights))
    return parts


def refuel_near(kb,values):
    """'; refuel stops nearby: ...' from the saved location records (refuel_ask), or '' when nothing is known."""
    if kb is None:return ''
    from .refuel_ask import low_fuel_stops
    try:near=low_fuel_stops(kb,values)
    except (sqlite3.Error,OSError,ValueError,TypeError):return ''
    return '' if not near else '; you can refuel right here' if near=='here' else '; stops nearby: '+clip(near,110)


def heads_up(values,fresh,limits=None,now_ms=None,kb=None):
    """Urgent items worth mentioning even when the player asked about something else. Most severe first. With kb, the
    first fuel item also names refuel stops from the saved location records (read only when fuel is low)."""
    if not fresh or not values:return []
    limits=limits or DEFAULT_LIMITS
    items=[];stops=None
    for key,label in (('quantum_fuel_pct','Quantum fuel'),('hydrogen_fuel_pct','Hydrogen fuel'),('hull_pct','Hull'),('shield_pct','Shields')):
        v=values.get(key)
        if number(v) and percent_level(key,v,limits)!='ok':
            tail=''
            if 'fuel' in key:
                tail='; refuel before your next jump'
                if stops is None:stops=refuel_near(kb,values);tail+=stops
            items.append((percent_level(key,v,limits),f'{label} is at {v:.0f}%'+tail))
    for name,level in lit(values)[:3]:items.append((level,f'{name.replace("_"," ")} warning light is on'))
    crime=values.get('crime_stat')
    if type(crime) is int and crime>0:items.append(('caution',f'you have CrimeStat {crime}; avoid security checkpoints and armistice landing zones'))
    left=minutes_left(values,now_ms)
    if left is not None and 0<=left<=CONTRACT_WARN_MIN:items.append(('caution',f'your contract has about {left:.0f} min left'))
    items.sort(key=lambda item:0 if item[0]=='critical' else 1)
    return [text for _,text in items[:3]]


def hangar(kb,limit=8):
    try:
        with kb.connect() as db:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='hangar'").fetchone():return ''
            names=[n for n, in db.execute('SELECT name FROM hangar ORDER BY id LIMIT 50') if isinstance(n,str) and n.strip()]
    except (sqlite3.Error,OSError):return ''
    unique=list(dict.fromkeys(clip(n,40) for n in names))
    if not unique:return ''
    more=len(unique)-limit
    return 'owns '+', '.join(unique[:limit])+(f' (+{more} more)' if more>0 else '')


def brief(values,fresh,kb=None,*,light=True,limits=None,now_ms=None):
    """One bounded line for the prompt, or '' when nothing is known."""
    parts=live_parts(values,now_ms) if fresh and values else []
    owned=hangar(kb) if kb is not None else ''
    if owned:parts.append(owned)
    warn=heads_up(values,fresh,limits,now_ms,kb)
    # Heads-up first so clipping to the light budget never drops it.
    text=('Heads-up: '+'; '.join(warn)+' | ' if warn else '')+(('Live: ' if fresh and values else 'No live telemetry; ')+'; '.join(parts) if parts else '')
    text=text.rstrip(' |')
    return clip(text,LIGHT_LIMIT if light else FULL_LIMIT) if text else ''


ADVICE_FOR=120   # seconds a callout stays something the player may be asking about


def with_advice(text,advice,now,*,light=True):
    """The brief with the newest callouts in front, so the AI and the Command deck say the same thing. advice: (time, words).
    Telemetry callouts only: the game log never goes in, because this line can reach the player's ChatGPT plan."""
    recent=[(words,now-at) for at,words in advice if 0<=now-at<=ADVICE_FOR][-2:]
    if not recent:return text
    said='You just told them: '+' '.join(f'"{clip(words,90)}" ({age:.0f}s ago)' for words,age in reversed(recent))
    return clip(said+(' | '+text if text else ''),LIGHT_LIMIT if light else FULL_LIMIT)
