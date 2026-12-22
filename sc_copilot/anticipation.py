"""Proactive co-pilot tips: short heads-ups a pilot wants before something happens, from official telemetry.

Plain, deterministic and session-only. Each tip comes from fixed phrasings filled with numbers the game reported, so it
is instant and cannot invent facts; the local model is not involved. A tip is advice only: it never proposes, confirms
or sends a game action (game actions start only from the player's own words). Throttling:
- each tip fires once per situation (jump, contract step, contract threshold, landing);
- tips the player already acted on are skipped (already in SCM with shields up, tank already full);
- spoken tips share a budget (one per GAP seconds, at most WINDOW_MAX per WINDOW seconds; safety tips skip the gap);
- a tip that misses its moment expires instead of being said late; combat warning lights hold all non-safety tips;
- "stop suggesting that" mutes the kind of the last tip for good (setting proactive_muted) until "resume tips".

Phase 2 (2026-12-20): landing approach callouts, an idle nudge and reputation check-ins.
Landing units come from the SDK 5.0.4 types.proto comments: radar_altitude and altitude in meters, speed and
vertical_speed_indicator in meters per second (climb positive). Not yet confirmed in game. Approach callouts need the
optional altitude field (only set near a planet), so a zero radar altitude in space never looks like the ground.
Reputation is what the player said (reputation.py); telemetry has no rank.

Power plans (owner request 2026-12-21, power_plans.py): weapons still powered for a quantum jump, weapons off after
dropping into SCM outside armistice, and taking fire with weapons or shields off. These tips carry a plan; desktop.py
lets the player answer "yes" within 30 s to run it. The tip itself still sends nothing.
"""
from dataclasses import dataclass
import math
import random
import re
import time
from .reputation import CHECK_EVERY,title as title_case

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
# Landing approach (meters, meters per second; see module docstring).
APPROACH_REARM=500      # Climbing above this radar altitude starts a new approach.
GEAR_CALL=150           # Gear still up below this while descending.
GEAR_MAX_SPEED=150      # Faster than this is a low pass, not a landing.
SINK_HEIGHT,SINK_FAST=100,12
FAST_HEIGHT,FAST_SPEED=60,50
LIFTOFF_QUIET=20        # No approach callouts this soon after leaving the ground.
IDLE_AFTER=900          # Seconds with nothing changing and no word from the player before one nudge.
KINDS={'arrival':'quantum arrival heads-ups','gear':'gear-down reminders before a jump','contract':'contract updates',
       'contract-clock':'contract time warnings','refuel':'refuel reminders','departure':'departure checks',
       'approach':'landing approach callouts','sink':'sink rate warnings','idle':'idle nudges','reputation':'reputation check-ins','power':'power plan suggestions'}
STOP=re.compile(r"^(?:please )?(?:stop|quit|no more|don't keep|do not keep|enough)(?: of)?(?: (?:suggesting|saying|telling me|mentioning|reminding me(?: about)?|with))?"
                r" (?:that|this|it|those|these|them)(?: (?:one|tip|tips|suggestion|suggestions|reminder|reminders))?(?: (?:anymore|any more|again|please))?$"
                r"|^(?:mute|silence|skip) (?:that|this|those) (?:tip|tips|suggestion|suggestions|reminder|reminders)(?: (?:anymore|from now on))?$")
RESUME=re.compile(r"^(?:please )?(?:resume|restore|bring back|unmute|turn back on|reset)(?: all)?(?: (?:the|your|my))?(?: muted)? (?:tips|suggestions)(?: again)?$"
                  r"|^(?:you can )?start (?:suggesting|giving me tips) again$")
NAME=re.compile(r'[^\w .,\'()#/-]+')


@dataclass(frozen=True)
class Tip:
    kind:str
    key:tuple
    message:str
    expires:float
    safety:bool=False
    priority:int=5
    plan:str|None=None   # power_plans plan a "yes" runs (desktop.py), or None.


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
    def __init__(self,level='normal',*,rng=None,muted=(),reputation=None):
        self.level=level if level in LEVELS else 'normal'
        self.rng=rng or random.Random()
        self.spoken_at=[];self.pending=[];self.last=None;self.last_shown=None
        self.muted={k for k in muted if k in KINDS} if isinstance(muted,(list,tuple,set,frozenset)) else set()
        self.reputation=reputation
        self.log_live=False   # reactions.py announces accepted and finished contracts from the live log
        self.reset()

    def reset(self):
        """Forget situation memory (new telemetry session). The speech budget and muted kinds are kept."""
        self.fired=set();self.jump=None;self.qt=None;self.contract=None;self.landed=None;self.landing=0;self.pending=[]
        self.approach=0;self.height=None;self.air_landed=None;self.lifted=None
        self.active_at=None;self.idle_round=0;self.signature=None
        self.trips=0;self.in_qt=False;self.mode=None;self.mode_round=0;self.fights=0;self.firing=False

    # Player control --------------------------------------------------------------------------------------------
    def activity(self,now):
        """The player said or typed something: the idle clock starts again."""
        if not finite(now):return
        if self.active_at is not None and ('idle',self.idle_round) in self.fired:self.idle_round+=1
        self.active_at=now

    def mute_last(self,now,within=180):
        """Mute the kind of the most recent tip. Returns (kind or None, reply)."""
        recent=[t for t in (self.last,self.last_shown) if t is not None and finite(now) and 0<=now-t[1]<=within]
        last=recent[0] if recent else None   # The last spoken tip wins over one that was only shown.
        if last is None:
            return None,'I haven\'t suggested anything in the last few minutes, so there is nothing to stop. Settings has a Proactive co-pilot tips switch.'
        kind=last[0];self.muted.add(kind);self.pending=[t for t in self.pending if t.kind!=kind]
        return kind,f'Okay, no more {KINDS[kind]}. Say "resume tips" to bring them back.'

    def resume(self):
        if not self.muted:return 'No tips are muted.'
        names=', '.join(sorted(KINDS[k] for k in self.muted));self.muted=set()
        return f'Okay, {names} are back on.'

    def say(self,*options):
        return self.rng.choice(options)

    def allowed(self,needed):
        return level_value(self.level)>=needed

    def add(self,out,tip):
        if tip.key in self.fired:return
        self.fired.add(tip.key)
        if tip.kind not in self.muted:out.append(tip)

    def update(self,values,now,*,rate=None,now_ms=None,goal=None):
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
        self.approach_tips(values,now,out)
        self.power_tips(values,now,fire,out)
        self.ground(values,now,rate,out)
        self.idle(values,now,goal,fire,out)
        if fire:out=[t for t in out if t.safety]
        out.sort(key=lambda t:t.priority)
        self.pending=(self.pending+out)[-MAX_PENDING:]
        return out

    # Quantum arrival: the "twenty seconds out, want SCM and shields?" moment.
    def arrival(self,values,now,out):
        state=values.get('qt_state');eta=values.get('qt_eta_s')
        # Only 'aligning' means a jump is being lined up. 'quantum_spooled' is the master mode having finished switching (SDK 5.0.4).
        if state=='aligning' and values.get('landed') is not True and values.get('landing_gear')=='VEHICLE_COMPONENT_DEPLOYMENT_STATE_DEPLOYED' and self.allowed(QUIET):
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
                first=f' First up: {objective}.' if objective else ''
                message=first.strip() if self.log_live else f'Now tracking {title}.'+first
                if message:self.add(out,Tip('contract',('contract-new',ident),message,now+30,priority=4))
                entry=self.reputation.match(values.get('contract_giver')) if self.reputation is not None else None
                if entry and self.allowed(CHATTY):
                    self.add(out,Tip('reputation',('rep-new',ident),f"A job for {title_case(entry['org'])}. You told me you're {entry['rank']} with them.",now+30,priority=6))
            elif done is not None and previous[1] is not None and done>previous[1]:
                if total and done>=total:
                    message=self.say(f'That\'s every objective on {title} done.',f'All {total} objectives on {title} complete.')
                    self.reputation_tip(values,now,out)
                else:
                    count=f'{done} of {total}' if total else f'{done}'
                    message=self.say(f'Nice, that\'s {count} done.',f'Objective done, {count}.')+(f' Next up: {objective}.' if objective else '')
                if not (self.log_live and total and done>=total):self.add(out,Tip('contract',('contract-step',ident,done),message,now+30,priority=3))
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

    def reputation_tip(self,values,now,out):
        if self.reputation is None:return
        entry=self.reputation.completed(values.get('contract_giver'))
        if not entry or entry['done']%CHECK_EVERY or not self.allowed(NORMAL):return
        org=title_case(entry['org'])
        self.add(out,Tip('reputation',('rep-check',entry['org'],entry['done']),
                         f"That's {entry['done']} {org} contracts since you told me you're {entry['rank']}. Worth a look at your reputation in mobiGlas; tell me if you ranked up.",now+90,priority=5))

    # Power plans: the setup that fits what the ship is doing. Only when telemetry reports the power states.
    def power_tips(self,values,now,fire,out):
        weapons=values.get('power_weapons');shields=values.get('power_shield_generators')
        mode=values.get('master_mode');landed=values.get('landed');qt=values.get('qt_state')
        jumping=qt in ('aligning','traveling')
        if jumping and not self.in_qt:self.trips+=1
        self.in_qt=jumping
        changed=mode!=self.mode and self.mode is not None
        if changed:self.mode_round+=1
        self.mode=mode if isinstance(mode,str) else self.mode
        if fire and not self.firing:self.fights+=1
        self.firing=fire
        if landed is True or type(weapons) is not bool:return
        if fire and self.allowed(QUIET) and (weapons is False or shields is False or mode=='VEHICLE_MASTER_MODE_NAVIGATION'):
            off=[n for n,v in (('weapons',weapons),('shields',shields)) if v is False]
            what=(' and '.join(off)+(' are' if len(off)>1 else ' is')+' off') if off else 'you\'re in NAV'
            self.add(out,Tip('power',('power-combat',self.fights),f'Taking fire and {what}. Say yes for combat power.',now+15,safety=True,priority=1,plan='combat'))
            return
        if jumping and weapons is True and self.allowed(NORMAL):
            self.add(out,Tip('power',('power-travel',self.trips),self.say('Weapons are still powered for the jump. Say yes and I\'ll power them down.',
                                                                            'Weapons are drawing power in quantum. Say yes to switch them off.'),now+30,priority=4,plan='travel'))
        elif (changed and mode=='VEHICLE_MASTER_MODE_SCM' and weapons is False and values.get('armistice_zone') is not True
              and qt not in ('aligning','traveling') and self.allowed(NORMAL)):
            self.add(out,Tip('power',('power-arm',self.mode_round),self.say('In SCM with weapons powered down. Say yes for combat power.',
                                                                              'Weapons are still off now you\'re in SCM. Say yes to power up for combat.'),now+30,priority=3,plan='combat'))

    # Landing approach: gear, sink rate and speed callouts close to the ground.
    def approach_tips(self,values,now,out):
        landed=values.get('landed')
        if landed is True:
            if self.air_landed is not True:self.approach+=1
            self.air_landed=True;self.height=None;return
        if landed is False and self.air_landed is True:self.lifted=now;self.approach+=1
        if type(landed) is bool:self.air_landed=landed
        height=values.get('radar_altitude_raw');vs=values.get('vertical_speed_indicator_raw');speed=values.get('speed_raw')
        previous,self.height=self.height,(now,height) if finite(height) else None
        if not finite(values.get('altitude_raw')) or not finite(height,0.5,1e6) or not finite(vs,-1e4,1e4):return
        if height>APPROACH_REARM:
            if previous is not None and finite(previous[1]) and previous[1]<=APPROACH_REARM:self.approach+=1
            return
        if values.get('qt_state')=='traveling' or (self.lifted is not None and 0<=now-self.lifted<LIFTOFF_QUIET):return
        # Descending by the instrument and not climbing by the readings (guards against a sign surprise).
        sink=-vs
        trend=previous is not None and 0<now-previous[0]<=3 and finite(previous[1])
        if sink<1 or (trend and height>previous[1]+0.5):return
        if not self.allowed(QUIET):return
        gear=values.get('landing_gear')
        if height<=SINK_HEIGHT and sink>=SINK_FAST:
            self.add(out,Tip('sink',('sink',self.approach),self.say(f'Sink rate, {sink:.0f} meters a second at {height:.0f} meters.',f'Coming down fast, {sink:.0f} meters a second, {height:.0f} meters up.'),now+4,safety=True,priority=0))
        if height<=GEAR_CALL and gear in ('VEHICLE_COMPONENT_DEPLOYMENT_STATE_RETRACTED','VEHICLE_COMPONENT_DEPLOYMENT_STATE_RETRACTING') and (not finite(speed) or speed<=GEAR_MAX_SPEED):
            self.add(out,Tip('approach',('approach-gear',self.approach),self.say(f'Gear is still up at {height:.0f} meters. Say landing gear down if you\'re setting down.',f'{height:.0f} meters and the gear is up. Say landing gear down when you want it.'),now+8,safety=True,priority=1))
        if self.allowed(NORMAL) and height<=FAST_HEIGHT and gear=='VEHICLE_COMPONENT_DEPLOYMENT_STATE_DEPLOYED' and finite(speed,FAST_SPEED,1e5):
            self.add(out,Tip('approach',('approach-fast',self.approach),f'Fast for a landing, {speed:.0f} meters a second at {height:.0f} meters.',now+5,safety=True,priority=1))

    # Idle: one nudge after a long stretch where nothing changes and the player says nothing.
    def idle(self,values,now,goal,fire,out):
        loc=values.get('location_names')
        signature=(values.get('landed'),values.get('qt_state'),values.get('master_mode'),values.get('actor_locomotion'),values.get('actor_crew_role'),
                   self.contract,loc if isinstance(loc,tuple) else None)
        speed=values.get('speed_raw')
        moving=finite(speed) and speed>3
        if self.active_at is None or signature!=self.signature or moving or fire:self.activity(now)
        self.signature=signature
        if now-self.active_at<IDLE_AFTER or not self.allowed(NORMAL):return
        goal=name(goal,80) if goal else None
        title=name(values.get('contract_title'),50);objective=name(values.get('contract_objective'),70)
        if goal:text=f'It\'s been quiet a while. Your goal tonight was {goal}. Want help with the next step?'
        elif title:text=f'Still tracking {title}.'+(f' Next up: {objective}.' if objective else '')+' Ask me if you want a hand.'
        else:text=self.say('It\'s been quiet for a bit. Ask me for a mission, a trade run or a mining spot if you want ideas.','Quiet out here. Want me to find you something to do? Ask for a mission or a trade run.')
        self.add(out,Tip('idle',('idle',self.idle_round),text,now+120,priority=6))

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
        if finite(now):self.spoken_at.append(now);self.last=(tip.kind,now)

    def shown(self,tip,now):
        """A tip was shown in the log; "stop suggesting that" names it when no tip was spoken recently."""
        if finite(now):self.last_shown=(tip.kind,now)
