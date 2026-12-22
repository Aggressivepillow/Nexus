"""Live engagement awareness from official telemetry: missile and shield-face callouts, engagement end, after-action.

Advisory only. Nothing here sends input to the game; the pilot decides and acts. Session only, nothing saved.
The 5.0 telemetry has no target, lock or attacker data, so "engagement" means: hit or missile warning lights,
or a fast shield or hull loss, on the vehicle the player controls.
"""
from collections import deque
from dataclasses import dataclass,field
import math
import re

FACES=('front','back','left','right')
FACE_FIELDS=tuple('shield_'+f+'_pct' for f in FACES)
TTL=3            # A gap longer than this between frames breaks continuity.
CALM=30          # Seconds without warnings or shield/hull loss before an engagement counts as over.
DROP=10          # Shield points lost within WINDOW seconds starts an engagement.
WINDOW=3
HULL_LOSS=0.5    # Hull points lost between frames that count as being hit.
FACE_LOW=25      # A face at or under this percent, with another FACE_GAP points stronger, gets a callout.
FACE_GAP=40
FACE_COOLDOWN=20
MISSILE_COOLDOWN=8
MAX_PENDING=8
CRITICAL,URGENT,INFO=3,2,1  # Notice levels: CRITICAL cuts into Nexus's own speech, URGENT is worth speaking, INFO is shown only.
# Callouts and short power advice during an engagement (owner request 2026-12-21). Each threshold speaks once until the
# value has recovered. Telemetry reports power on/off only, not how it is split, and offers no action to split it, so the
# advice is for the pilot's own hands.
SHIELD_STEPS=((3,CRITICAL,'Shields down! Break off.'),(25,URGENT,'Shields {:.0f} percent. Put more power into shields.'),(50,URGENT,'Shields {:.0f} percent.'))
HULL_STEPS=((25,CRITICAL,'Hull {:.0f} percent. Get out of there.'),(50,URGENT,'Hull {:.0f} percent.'),(75,URGENT,'Hull {:.0f} percent.'))
REARM=20
LIGHTS={'cooling':'Cooling warning. Ease off the guns.','power':'Power plant warning.','weapons':'Weapons warning.','thrusters':'Thruster warning.'}
STEADY,STEADY_SHIELD=15,90   # seconds into an engagement, and shield percent, before suggesting weapon power

def lit(value):
    return isinstance(value,str) and ('_MAJOR_' in value or '_MINOR_' in value)

def major(value):
    return isinstance(value,str) and '_MAJOR_' in value

def pct(value):
    return value if type(value) in (int,float) and math.isfinite(value) and 0<=value<=100 else None

def count(value):
    return value if type(value) is int and 0<=value<=10_000 else None

def faces(shields):
    """Per-face shield percentages from the official repeated field. 1 face is a bubble and adds nothing."""
    if not isinstance(shields,(list,tuple)) or len(shields) not in (2,4):return {}
    if not all(type(v) in (int,float) and math.isfinite(v) and 0<=v<=1 for v in shields):return {}
    return {FACE_FIELDS[i]:round(v*100,2) for i,v in enumerate(shields)}

def minutes(seconds):
    return f'{seconds:.0f} seconds' if seconds<90 else f'{seconds/60:.1f} minutes'


@dataclass
class Engagement:
    ship:str
    started:float
    last_threat:float
    start_shield:float|None
    start_hull:float|None
    min_shield:float|None
    min_hull:float|None
    last_shield:float|None=None
    last_hull:float|None=None
    decoys_start:int|None=None
    noise_start:int|None=None
    decoys_last:int|None=None
    noise_last:int|None=None
    hits:int=0
    missiles:int=0
    face_lows:dict=field(default_factory=dict)
    ended:float|None=None
    interrupted:bool=False
    told:set=field(default_factory=set)   # one-off callouts already given in this engagement

    def observe(self,shield,hull,decoys,noise):
        if shield is not None:
            self.last_shield=shield;self.min_shield=shield if self.min_shield is None else min(self.min_shield,shield)
        if hull is not None:
            self.last_hull=hull;self.min_hull=hull if self.min_hull is None else min(self.min_hull,hull)
        if decoys is not None:
            if self.decoys_start is None:self.decoys_start=decoys
            self.decoys_last=decoys
        if noise is not None:
            if self.noise_start is None:self.noise_start=noise
            self.noise_last=noise

    def used(self,start,last):
        return None if start is None or last is None else max(0,start-last)

    def summary(self):
        span=(self.ended or self.last_threat)-self.started
        lines=[f'After-action ({self.ship}): {minutes(span)} engagement'+(', telemetry interrupted before it ended.' if self.interrupted else '.')]
        if self.min_shield is not None:lines.append(f'Shields: lowest {self.min_shield:.0f}%'+(f', now {self.last_shield:.0f}%.' if self.last_shield is not None else '.'))
        if self.min_hull is not None:
            lost=self.start_hull-self.last_hull if self.start_hull is not None and self.last_hull is not None else None
            lines.append(f'Hull: lowest {self.min_hull:.0f}%'+(f', lost {lost:.0f} points this engagement.' if lost is not None and lost>0 else ', no net loss.'))
        if self.face_lows:lines.append('Weakest shield faces seen: '+', '.join(f'{k} {v:.0f}%' for k,v in sorted(self.face_lows.items(),key=lambda kv:kv[1])))
        lines.append(f'Warning lights: {self.hits} incoming-hit, {self.missiles} missile onsets (light onsets, not exact hit or missile counts).')
        flares,chaff=self.used(self.decoys_start,self.decoys_last),self.used(self.noise_start,self.noise_last)
        if flares is not None or chaff is not None:
            lines.append('Countermeasures used: '+', '.join(p for p in (f'{flares} flares' if flares is not None else None,f'{chaff} chaff' if chaff is not None else None) if p)+'.')
        return lines


def systems_check(values,engagement):
    """Post-combat checklist from the latest frame. Things to look at, not diagnosed faults."""
    items=[]
    hull=pct(values.get('hull_pct'));shield=pct(values.get('shield_pct'))
    if hull is not None and hull<100:
        items.append(f'Hull {hull:.0f}%: '+('repair before the next fight (station or RMC).' if hull<=70 else 'minor damage; repair when convenient.'))
    if shield is not None and shield<50:items.append(f'Shields {shield:.0f}%: let them recover before re-engaging.')
    for label,start,last in (('flares',engagement.decoys_start,engagement.decoys_last),('chaff',engagement.noise_start,engagement.noise_last)):
        if last is not None and (last==0 or (start and last<=start*0.25)):items.append(f'{label.title()}: {last} left; restock at the next station.')
    from .flight_fields import ANNUNCIATORS
    still=[name.replace('_',' ') for name in ANNUNCIATORS.values() if name not in ('hit','missile') and lit(values.get('warning_'+name))]
    if still:items.append('Warning lights still on: '+', '.join(still)+'. Check engineering.')
    for key,label in (('hydrogen_fuel_pct','Hydrogen fuel'),('quantum_fuel_pct','Quantum fuel')):
        value=pct(values.get(key))
        if value is not None and value<25:items.append(f'{label} {value:.0f}%: refuel before travelling far.')
    if not items:items.append('No low readings or warning lights in the latest frame.')
    return ['Post-combat systems check:']+['- '+i for i in items]


class Life:
    """Lines for the game's own downed, dead and respawn events. Leaving a seat, a match ending or lost telemetry sends
    other events or none, so they say nothing here. Whether the ship itself was destroyed is not reported."""
    DOWNED=('You are down. Hang in there.','You are hurt badly. Stay with me.')
    DEAD=("They got us. I'll be here when you're back.","That's us gone. Shake it off, we go again.","We're done for. See you in a moment.")
    BACK=("Welcome back. Let's have another go.",'Good to have you back.','And we are back.')
    def __init__(self):self.state=None;self.deaths=0;self.pending=[]
    def update(self,events,now):
        for kind in events:
            if kind=='GAME_EVENT_TYPE_ACTOR_DEAD' and self.state!='dead':
                self.pending.append((CRITICAL,self.DEAD[self.deaths%len(self.DEAD)],now));self.state='dead';self.deaths+=1
            elif kind=='GAME_EVENT_TYPE_ACTOR_DOWNED' and self.state is None:
                self.pending.append((CRITICAL,self.DOWNED[self.deaths%len(self.DOWNED)],now));self.state='downed'
            elif kind in ('GAME_EVENT_TYPE_ACTOR_RESPAWN','GAME_EVENT_TYPE_ACTOR_SPAWN'):
                if self.state=='dead':self.pending.append((URGENT,self.BACK[(self.deaths-1)%len(self.BACK)],now))
                self.state=None
    def drain(self,now):
        result=tuple((level,message) for level,message,stamp in self.pending if 0<=now-stamp<=TTL)
        self.pending=[];return result


class Speaker:
    """Which callout to say now: the most serious fresh one, spaced out, and never late."""
    GAP=4            # seconds between ordinary callouts; critical ones do not wait
    def __init__(self):self.waiting=[];self.last=None;self.level=INFO      # level: of the callout next() gave last
    def add(self,notices,now):
        self.waiting+=[(level,message,now) for level,message in notices if level>=URGENT]
    def next(self,now,*,talking=False):
        self.waiting=[w for w in self.waiting if 0<=now-w[2]<=TTL]
        if not self.waiting:return None
        best=max(self.waiting,key=lambda w:w[0])
        if best[0]<CRITICAL and (talking or self.last is not None and 0<=now-self.last<self.GAP):return None
        self.waiting=[w for w in self.waiting if w is not best and w[0]>=CRITICAL] if best[0]>=CRITICAL else [w for w in self.waiting if w is not best]
        self.last=now;self.level=best[0]
        return best[1]


class Tracker:
    """Follow one vehicle's engagement across frames. Callouts are advisory; nothing is sent to the game."""
    def __init__(self):
        self.history=deque(maxlen=10);self.pending=deque(maxlen=MAX_PENDING)
        self.last_missile=-math.inf;self.last_face=-math.inf;self.current=None
        self.reset()

    def reset(self):
        self.close(interrupted=True)
        self.ship=None;self.received=None;self.window=deque();self.hit=False;self.missile=False;self.values={}
        self.steps={};self.lights=None;self.stock={}

    def close(self,*,interrupted,now=None):
        engagement,self.current=getattr(self,'current',None),None
        if engagement is None:return None
        engagement.ended=engagement.last_threat if now is None else now;engagement.interrupted=interrupted
        self.history.append(engagement)
        return engagement

    def notice(self,level,message,now):
        self.pending.append((level,message,now))

    def crossed(self,key,value,steps,speak):
        """The step to call out when value has just fallen to it. The first reading only sets the baseline."""
        first=key not in self.steps;said=self.steps.setdefault(key,set())
        if value is None:return None
        said-={s for s in said if value>s+REARM}
        new=[s for s in steps if value<=s[0] and s[0] not in said]
        if first or speak:said.update(s[0] for s in new)
        return new[0] if new and speak and not first else None

    def once(self,engaged,key,level,message,now):
        if key not in engaged.told:engaged.told.add(key);self.notice(level,message,now)

    def callouts(self,values,engaged,shield,hull,decoys,noise,now):
        for key,value,steps in (('shield',shield,SHIELD_STEPS),('hull',hull,HULL_STEPS)):
            step=self.crossed(key,value,steps,engaged is not None)
            if step:self.notice(step[1],step[2].format(value),now)
        lights={k for k in LIGHTS if major(values.get('warning_'+k))}
        new=lights-self.lights if self.lights is not None else set();self.lights=lights
        for label,left in (('flares',decoys),('chaff',noise)):
            before=self.stock.get(label)
            if left is not None:self.stock[label]=left
            if left==0 and before:self.notice(URGENT,f'Out of {label}.',now)
        if engaged is None:return
        for name in LIGHTS:
            if name in new:self.once(engaged,name,URGENT,LIGHTS[name],now)
        if values.get('boost_critical') is True:self.once(engaged,'boost',URGENT,'Boost is spent. More power to engines brings it back faster.',now)
        if (now-engaged.started>=STEADY and shield is not None and shield>=STEADY_SHIELD and now-engaged.last_threat<=8
            and values.get('power_weapons') is not False):
            self.once(engaged,'steady',URGENT,'Shields are holding. You can put more power into weapons.',now)

    def update(self,values,now):
        ship=values.get('ship_class') if isinstance(values,dict) else None
        if type(now) not in (int,float) or not math.isfinite(now) or not isinstance(ship,str) or not re.fullmatch(r'[A-Za-z0-9_./-]{1,100}',ship):
            self.reset();return
        if ship!=self.ship or self.received is None or not 0<now-self.received<=TTL:
            if self.received is not None and now<=self.received:return
            self.reset()
        self.ship=ship;self.received=now;self.values=dict(values)
        shield,hull=pct(values.get('shield_pct')),pct(values.get('hull_pct'))
        decoys,noise=count(values.get('decoy_amount')),count(values.get('noise_amount'))
        hit,missile=lit(values.get('warning_hit')),lit(values.get('warning_missile'))
        if shield is not None:
            self.window.append((now,shield))
            while self.window and now-self.window[0][0]>WINDOW:self.window.popleft()
        dropping=shield is not None and max(s for _,s in self.window)-shield>=DROP
        engaged=self.current
        hull_loss=engaged is not None and hull is not None and engaged.last_hull is not None and engaged.last_hull-hull>=HULL_LOSS
        threat=hit or missile or dropping or hull_loss
        if threat and engaged is None:
            engaged=self.current=Engagement(ship,now,now,shield,hull,shield,hull)
            reading=', '.join(p for p in (f'shields {shield:.0f}%' if shield is not None else None,f'hull {hull:.0f}%' if hull is not None else None) if p)
            self.notice(INFO,'Engagement detected'+(': '+reading if reading else '')+'. Tracking until things go quiet.',now)
        if engaged is not None:
            if hit and not self.hit:engaged.hits+=1
            if missile and not self.missile:engaged.missiles+=1
            if threat:engaged.last_threat=now
            engaged.observe(shield,hull,decoys,noise)
            for key in FACE_FIELDS:
                v=pct(values.get(key))
                if v is not None:engaged.face_lows[key[7:-4]]=min(v,engaged.face_lows.get(key[7:-4],100))
        if missile and not self.missile and now-self.last_missile>=MISSILE_COOLDOWN:
            self.last_missile=now
            stock=', '.join(p for p in (f'{decoys} flares' if decoys is not None else None,f'{noise} chaff' if noise is not None else None) if p)
            self.notice(CRITICAL,'Missile warning. '+(stock+' reported.' if stock else 'Countermeasure counts unknown.'),now)
        self.callouts(values,engaged,shield,hull,decoys,noise,now)
        if engaged is not None and now-self.last_face>=FACE_COOLDOWN:
            seen={key[7:-4]:pct(values.get(key)) for key in FACE_FIELDS if pct(values.get(key)) is not None}
            if len(seen)>=2:
                weak=min(seen,key=seen.get);strong=max(seen,key=seen.get)
                if seen[weak]<=FACE_LOW and seen[strong]-seen[weak]>=FACE_GAP:
                    self.last_face=now
                    self.notice(URGENT,f'{weak.title()} shield {seen[weak]:.0f}%, {strong} {seen[strong]:.0f}%. Turn your {strong} side toward the threat.',now)
        self.hit,self.missile=hit,missile
        if engaged is not None and not hit and not missile and now-engaged.last_threat>=CALM:
            done=self.close(interrupted=False)
            spoken=f'Engagement over after {minutes(done.ended-done.started)}.'+(f' Hull {done.last_hull:.0f} percent.' if done.last_hull is not None else '')+' Systems check posted.'
            self.notice(URGENT,spoken,now)
            self.notice(INFO,'\n'.join(done.summary()+systems_check(values,done)),now)

    def drain(self,now):
        """Pending (level, message). Urgent callouts older than TTL are dropped; after-action text is kept."""
        if type(now) not in (int,float) or not math.isfinite(now):return ()
        result=tuple((level,message) for level,message,stamp in self.pending if level==INFO or 0<=now-stamp<=TTL)
        self.pending.clear()
        return result

    def debrief(self):
        """(text lines, one spoken sentence) for the end-of-session debrief. Empty when nothing happened."""
        done=list(self.history)
        if not done:return [],''
        lines=[f'Combat: {len(done)} engagement'+('s' if len(done)!=1 else '')+' this session (most recent last).']
        for e in done:lines.extend('  '+l for l in e.summary())
        lowest=min((e.min_hull for e in done if e.min_hull is not None),default=None)
        missiles=sum(e.missiles for e in done)
        spoken=f'{len(done)} engagement'+('s' if len(done)!=1 else '')+'.'+(f' Lowest hull {lowest:.0f} percent.' if lowest is not None else '')+(f' {missiles} missile warnings.' if missiles else '')
        return lines,spoken

    def report(self,now):
        lines=['Combat watch (official telemetry, session only; advisory, never acts in the game).']
        if self.current is not None:
            e=self.current
            lines.append(f'Engagement in progress for {minutes(now-e.started)}; last threat {now-e.last_threat:.0f}s ago.')
            lines.extend(e.summary()[1:])
            lines.extend(systems_check(self.values,e))
        elif not self.history:lines.append('No engagements this session.')
        for e in reversed(self.history):lines.append('');lines.extend(e.summary())
        lines.append('Telemetry has no target, lock or attacker data: engagements are inferred from your own warning lights and shield/hull loss.')
        return '\n'.join(lines)
