"""Proactive co-pilot tips: short heads-ups a pilot wants before something happens, from official telemetry.

Plain, deterministic and session-only. Each tip comes from fixed phrasings filled with numbers the game reported, so it
is instant and cannot invent facts; the local model is not involved. A tip is advice only: it never proposes, confirms
or sends a game action (game actions start only from the player's own words). Throttling:
- each tip fires once per situation (jump, contract step, contract threshold, landing);
- tips the player already acted on are skipped (already in SCM with shields up, tank already full);
- spoken tips share a budget (one per GAP seconds, at most WINDOW_MAX per WINDOW seconds; safety tips skip the gap);
- a tip that misses its moment expires instead of being said late; combat warning lights hold all non-safety tips.
"""
from dataclasses import dataclass
import math
import random
import re
import time

LEVELS=('off','quiet','normal','chatty')
QUIET,NORMAL,CHATTY=1,2,3
ARRIVAL_ETA=25          # Seconds before quantum arrival to give the heads-up.
ARRIVAL_MIN_ETA=6       # Too late to be useful below this.
CONTRACT_MARKS=(10,3)   # Minutes left on a tracked contract.
QT_LOW=25               # Quantum fuel percent worth topping up when no rate is learned yet.
QT_CRITICAL=10
RANGE_LOW_GM=30         # Learned range below this is worth a top-up before leaving.
H2_LOW=30
SHIELD_OK=90
GAP=60
WINDOW,WINDOW_MAX=600,6
MAX_PENDING=8
NAME=re.compile(r'[^\w .,\'()#/-]+')


@dataclass(frozen=True)
class Tip:
    kind:str
    key:tuple
    message:str
    expires:float
    safety:bool=False
    priority:int=5


def level_value(level):
    return LEVELS.index(level) if level in LEVELS else NORMAL


def finite(value,low=-math.inf,high=math.inf):
    return type(value) in (int,float) and math.isfinite(value) and low<=value<=high


def name(value,limit=40):
    """A game-reported name made safe and short for display and speech, or None."""
    if not isinstance(value,str):return None
    text=' '.join(NAME.sub(' ',value).split())
    if not text:return None
    return text if len(text)<=limit else text[:limit].rstrip()


def lit(values,*names):
    for key in names:
        state=values.get('warning_'+key)
        if isinstance(state,str) and ('_MAJOR_' in state or '_MINOR_' in state):return True
    return False


def under_fire(values):
    return lit(values,'hit','missile')


class Anticipator:
    def __init__(self,level='normal',*,rng=None):
        self.level=level if level in LEVELS else 'normal'
        self.rng=rng or random.Random()
        self.spoken_at=[];self.pending=[]
        self.reset()

    def reset(self):
        """Forget situation memory (new telemetry session). The speech budget is kept."""
        self.fired=set();self.jump=None;self.qt=None;self.contract=None;self.landed=None;self.landing=0;self.pending=[]

    def say(self,*options):
        return self.rng.choice(options)

    def allowed(self,needed):
        return level_value(self.level)>=needed

    def add(self,out,tip):
        if tip.key in self.fired:return
        self.fired.add(tip.key);out.append(tip)

    def update(self,values,now,*,rate=None,now_ms=None):
        """New tips for this frame (already de-duplicated). values: the latest fresh telemetry, or {} when stale."""
        if not finite(now):return []
        self.pending=[t for t in self.pending if t.expires>now]
        if self.level=='off' or not isinstance(values,dict) or not values:return []
        now_ms=time.time()*1000 if now_ms is None else now_ms
        out=[]
        fire=under_fire(values)
        if fire:self.pending=[t for t in self.pending if t.safety]
        self.arrival(values,now,out)
        self.contract_tips(values,now,now_ms,out)
        self.ground(values,now,rate,out)
        if fire:out=[t for t in out if t.safety]
        out.sort(key=lambda t:t.priority)
        self.pending=(self.pending+out)[-MAX_PENDING:]
        return out

    # Quantum arrival: the "twenty seconds out, want SCM and shields?" moment.
    def arrival(self,values,now,out):
        state=values.get('qt_state');eta=values.get('qt_eta_s')
        spooling=state=='aligning' or values.get('quantum_spooled') is True
        if spooling and values.get('landed') is not True and values.get('landing_gear')=='VEHICLE_COMPONENT_DEPLOYMENT_STATE_DEPLOYED' and self.allowed(QUIET):
            self.add(out,Tip('gear',('gear',self.landing),self.say('Landing gear is still down.','Heads up, your gear is still down.'),now+20,priority=1))
        if state!='traveling':
            if self.qt=='traveling':self.jump=None
            if state in ('off','idle','aligning','cooldown'):self.qt=state
            return
        if self.qt!='traveling' or self.jump is None:self.jump=(now,name(values.get('qt_destination')) or '')
        self.qt='traveling'
        if not finite(eta,ARRIVAL_MIN_ETA,ARRIVAL_ETA) or not self.allowed(QUIET):return
        place=self.jump[1]
        mode=values.get('master_mode');shields=values.get('shield_pct')
        nav=mode=='VEHICLE_MASTER_MODE_NAVIGATION'
        low=finite(shields,0,100) and shields<SHIELD_OK
        seconds=max(5,int(round(eta/5)*5))
        where=f' from {place}' if place else ''
        lead=self.say(f'About {seconds} seconds out{where}.',f'{seconds} seconds to arrival{where}.',f'Coming up on {place}, about {seconds} seconds.' if place else f'Arriving in about {seconds} seconds.')
        if nav and low:extra=self.say(f" You're in NAV with shields at {shields:.0f} percent. Say SCM mode if you want to be ready.",f" Still in NAV, shields {shields:.0f} percent. Say SCM mode when you want it.")
        elif nav:extra=self.say(" You're still in NAV. Say SCM mode if you want to be ready.",' Still in NAV mode. Say SCM mode when you want it.')
        elif low:extra=f' Shields are at {shields:.0f} percent.'
        elif self.allowed(CHATTY):extra=''
        else:return
        self.add(out,Tip('arrival',('arrival',self.jump),lead+extra,now+max(3,eta-ARRIVAL_MIN_ETA/2),priority=2))

    def contract_tips(self,values,now,now_ms,out):
        title=name(values.get('contract_title'),50)
        if not title:self.contract=None;return
        ident=values.get('contract_id') if isinstance(values.get('contract_id'),(str,int)) else title
        done=values.get('contract_done');total=values.get('contract_total')
        done=done if type(done) is int and done>=0 else None
        total=total if type(total) is int and total>0 else None
        objective=name(values.get('contract_objective'),70)
        previous=self.contract;self.contract=(ident,done,objective)
        if self.allowed(NORMAL) and previous is not None:
            if previous[0]!=ident:
                self.add(out,Tip('contract',('contract-new',ident),f'Now tracking {title}.'+(f' First up: {objective}.' if objective else ''),now+30,priority=4))
            elif done is not None and previous[1] is not None and done>previous[1]:
                if total and done>=total:message=self.say(f'That\'s every objective on {title} done.',f'All {total} objectives on {title} complete.')
                else:
                    count=f'{done} of {total}' if total else f'{done}'
                    message=self.say(f'Nice, that\'s {count} done.',f'Objective done, {count}.')+(f' Next up: {objective}.' if objective else '')
                self.add(out,Tip('contract',('contract-step',ident,done),message,now+30,priority=3))
            elif objective and previous[2] and objective!=previous[2] and done==previous[1]:
                self.add(out,Tip('contract',('contract-objective',ident,objective),f'Next up: {objective}.',now+30,priority=4))
        end=values.get('contract_ends_ms')
        if self.allowed(NORMAL) and finite(end) and finite(now_ms):
            left=(end-now_ms)/60000
            if 0<left:
                due=[m for m in CONTRACT_MARKS if left<=m]
                if due:
                    mark=min(due)
                    for m in due:
                        if m!=mark:self.fired.add(('contract-clock',ident,m))
                    minutes=max(1,int(round(left)))
                    unit='minute' if minutes==1 else 'minutes'
                    self.add(out,Tip('contract-clock',('contract-clock',ident,mark),self.say(f'Heads up, about {minutes} {unit} left on {title}.',f'{title} has about {minutes} {unit} left.'),now+60,priority=2))

    # On the ground: refuel before leaving, and a short departure check when you take the pilot seat.
    def ground(self,values,now,rate,out):
        landed=values.get('landed')
        if type(landed) is not bool:return
        if landed and self.landed is not True:self.landing+=1
        self.landed=landed
        if not landed:return
        qt=values.get('quantum_fuel_pct');h2=values.get('hydrogen_fuel_pct')
        qt=qt if finite(qt,0,100) else None;h2=h2 if finite(h2,0,100) else None
        if values.get('armistice_zone') is True and qt is not None:
            rng=qt/rate if finite(rate,1e-6,100) else None   # percent / (percent per Gm) = Gm
            critical=qt<QT_CRITICAL
            low=critical or (rng<RANGE_LOW_GM if rng is not None else qt<QT_LOW)
            if low and self.allowed(QUIET if critical else NORMAL):
                text=f'Quantum fuel is at {qt:.0f} percent'
                text+=f', about {rng:.0f} Gm of range at this session\'s rate.' if rng is not None else '.'
                text+=self.say(' Worth topping up before you head out.',' Might want to refuel before you leave.')
                if h2 is not None and h2<H2_LOW:text+=f' Hydrogen is at {h2:.0f} percent too.'
                self.add(out,Tip('refuel',('refuel',self.landing),text,now+120,safety=critical,priority=1 if critical else 3))
        seated=values.get('actor_locomotion')=='ACTOR_LOCOMOTION_STATE_SEATED' and values.get('actor_crew_role')=='ACTOR_CREW_ROLE_PILOT'
        if seated and self.allowed(CHATTY):
            from .glance import lit as lights
            parts=[f'Hydrogen {h2:.0f}' if h2 is not None else None,f'quantum {qt:.0f}' if qt is not None else None]
            on=[n.replace('_',' ') for n,_ in lights(values)[:3]]
            parts.append('warning lights: '+', '.join(on) if on else 'no warning lights')
            text=', '.join(p for p in parts if p)
            text=text[0].upper()+text[1:]+'.'
            objective=name(values.get('contract_objective'),70)
            if objective:text+=f' Next up: {objective}.'
            self.add(out,Tip('departure',('departure',self.landing),text,now+30,priority=5))

    def ready(self,now):
        """The tip to speak now, or None: highest priority unexpired pending tip that fits the speech budget."""
        if not finite(now):return None
        self.pending=[t for t in self.pending if t.expires>now]
        self.spoken_at=[t for t in self.spoken_at if 0<=now-t<WINDOW]
        if not self.pending or len(self.spoken_at)>=WINDOW_MAX:return None
        tip=min(self.pending,key=lambda t:t.priority)
        if not tip.safety and self.spoken_at and now-self.spoken_at[-1]<GAP:return None
        return tip

    def spoken(self,tip,now):
        """Record that tip was actually spoken; it leaves the queue and uses the budget."""
        self.pending=[t for t in self.pending if t is not tip]
        if finite(now):self.spoken_at.append(now)
