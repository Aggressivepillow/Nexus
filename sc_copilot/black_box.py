"""The black box: a short rolling record of damage to the ship, and a plain account for "what just happened?".

Owner request 2026-12-23. Fed by every official telemetry frame and by the live game log (game_log.py); read only, kept in
memory, never saved. Neither source names a weapon or a damage type, and neither can tell a missile from a torpedo. So a
cause is stated as fact only for what the log records (a collision, a destroyed ship), is called "most likely" when it rests
on the ship's warning lights, and is otherwise unknown.
"""
import math
import re
import threading

KEEP=600        # seconds an entry stays
MAX=20
TTL=3           # a longer gap between frames breaks the comparison
BEFORE=6        # a warning this long before damage belongs to it
JOIN=10         # damage or log lines this close together are one event
AFTER=5         # warning lights and switched-off systems this soon after damage are its doing
STOP=40         # meters per second lost between two frames: faster than a ship can brake
HULL,SHIELD,FACE=0.5,3,5    # percent points that count as damage
FACES=('front','back','left','right')
LIGHTS={'power':'power','weapons':'weapons','thrusters':'thrusters','cooling':'cooling','quantum_drive':'quantum drive','radar':'radar'}

_NAMES=r"(?:missile|torpedo|gun ?fire|guns|cannon(?: fire)?|laser(?: fire)?|bomb|rocket|collision|crash)"
_OURS=r"(?:me|us|my ship|our ship|the ship)"
ASKED=re.compile('(?:'+'|'.join((
    r"what(?: the (?:heck|hell))? (?:just )?happened(?: to "+_OURS+r")?",
    r"what (?:just )?(?:hit|shot|killed|damaged|destroyed) "+_OURS,
    r"what (?:did )?(?:i|we) (?:just )?(?:get )?hit by",
    r"(?:how|why) did (?:i|we|my ship|the ship) (?:just )?(?:die|blow up|explode|get (?:damaged|destroyed|hit))",
    r"(?:was|were|am) (?:i|we|my ship) (?:just )?(?:hit|shot) by (?:a |an )?"+_NAMES+r"(?: or (?:a |an )?"+_NAMES+r")?",
    r"did (?:i|we) (?:just )?(?:get hit|get shot|crash|hit something|collide)(?: by (?:a |an )?"+_NAMES+r")?",
    r"did (?:a |an )?"+_NAMES+r" (?:just )?hit "+_OURS,
    r"(?:was|is) (?:that|it) (?:a |an )?"+_NAMES+r"(?: or (?:a |an )?"+_NAMES+r")?",
    r"(?:(?:check|read|report|show me|pull up|what(?:'s| is) (?:in|on)) )?(?:(?:my|the|our) )?black ?box(?: data| report| record(?:ing)?)?",
))+r")(?: (?:just now|just then|right now|there|back there|please))*")
LEAD=re.compile(r"^(?:(?:hey|ok|okay|so|nexus|please|can you|could you|tell me) )+")


def asked(text):
    """True for a question about what just damaged the ship."""
    if not isinstance(text,str) or not 3<=len(text)<=120 or text.lstrip().startswith('/'):return False
    phrase=' '.join(re.sub(r"[?.!,]+",' ',text.casefold().replace('\u2019',"'")).split())
    return ASKED.fullmatch(LEAD.sub('',phrase)) is not None


def _number(value,high=100):
    return value if type(value) in (int,float) and math.isfinite(value) and 0<=value<=high else None


def _lit(values,name):
    state=values.get('warning_'+name)
    return isinstance(state,str) and ('_MAJOR_' in state or '_MINOR_' in state)


def _join(items):
    return items[0] if len(items)==1 else ', '.join(items[:-1])+' and '+items[-1]


def _ago(seconds):
    if seconds<10:return 'just now'
    if seconds<90:return f'about {int(round(seconds/5)*5)} seconds ago'
    return f'about {int(round(seconds/60))} minutes ago'


class Entry:
    def __init__(self,now):
        self.start=self.end=now
        self.ship='';self.hull=None;self.shield=None;self.faces=set()      # hull/shield: [before, lowest]
        self.missile=self.hit=self.proximity=False;self.stop=0
        self.collision=None;self.lost=None;self.hits=0;self.attackers=set()
        self.lights=set();self.off=set();self.injuries=[]


class BlackBox:
    def __init__(self):
        self.lock=threading.Lock();self.entries=[];self.last=None;self.stamp=None
        self.seen={};self.stopped=None;self.missile_at=None;self.heard=None

    def _entry(self,now,ship):
        """The entry this moment belongs to, a new one when the last is over: quiet since, another ship, or that one destroyed."""
        e=self.entries[-1] if self.entries else None
        if e is not None and now-e.end<=(JOIN if e.lost is None else 2) and not (ship and e.ship and ship!=e.ship):
            e.end=max(now,e.end);return e
        self.entries=(self.entries+[Entry(now)])[-MAX:]
        return self.entries[-1]

    def _warnings(self,entry,now):
        for name in ('missile','hit','proximity'):
            if name in self.seen and now-self.seen[name]<=BEFORE:setattr(entry,name,True)
        if self.stopped is not None and now-self.stopped[0]<=TTL:entry.stop=max(entry.stop,self.stopped[1])

    def frame(self,values,now):
        """One telemetry frame."""
        ship=values.get('ship_class') if isinstance(values,dict) else None
        with self.lock:
            if not isinstance(ship,str):self.last=None;return
            before,stamp=self.last,self.stamp
            self.last,self.stamp=dict(values),now;self.heard=now
            if before is None or before.get('ship_class')!=ship or not 0<now-stamp<=TTL:
                self.seen={};self.stopped=None;return
            for name,light in (('missile','missile'),('hit','hit'),('proximity','proximity')):
                if _lit(values,light):self.seen[name]=now
            if _lit(values,'missile') and not _lit(before,'missile'):self.missile_at=now
            speed,was=_number(values.get('speed_raw'),1e6),_number(before.get('speed_raw'),1e6)
            if speed is not None and was is not None and now-stamp<=0.6 and was-speed>=STOP and 'traveling' not in (values.get('qt_state'),before.get('qt_state')):
                self.stopped=(now,was-speed)
            fell={}
            for key,least in (('hull_pct',HULL),('shield_pct',SHIELD),*(('shield_'+f+'_pct',FACE) for f in FACES)):
                a,b=_number(before.get(key)),_number(values.get(key))
                if a is not None and b is not None and a-b>=least:fell[key]=(a,b)
            if values.get('power_shield_generators') is False or values.get('power_shield_emitters') is False:
                fell={k:v for k,v in fell.items() if k=='hull_pct'}      # shields switched off are not shields shot away
            entry=self.entries[-1] if self.entries and now-self.entries[-1].end<=AFTER else None
            if fell:
                entry=self._entry(now,ship);entry.ship=ship
                for key,attr in (('hull_pct','hull'),('shield_pct','shield')):
                    if key in fell:
                        a,b=fell[key];old=getattr(entry,attr)
                        setattr(entry,attr,[a,b] if old is None else [old[0],min(old[1],b)])
                entry.faces|={f for f in FACES if 'shield_'+f+'_pct' in fell}
            if entry is None:return
            self._warnings(entry,now)
            entry.lights|={label for name,label in LIGHTS.items() if _lit(values,name) and not _lit(before,name)}
            from .ship_state import POWER
            entry.off|={label for key,label in POWER.items() if before.get(key) is True and values.get(key) is False}

    def event(self,event,now):
        """One live log event (game_log.Event)."""
        if event.kind not in ('collision','ship-lost','ship-hit','injury'):return
        with self.lock:
            self.heard=now
            if event.kind=='injury':
                if self.entries and now-self.entries[-1].end<=JOIN:
                    self.entries[-1].injuries.append(' '.join(p for p in (event.extra,event.name) if p))
                return
            entry=self._entry(now,event.name);entry.ship=event.name or entry.ship
            self._warnings(entry,now)
            if event.kind=='collision':entry.collision=max(event.amount,entry.collision or 0)
            elif event.kind=='ship-lost':entry.lost=event.extra
            else:entry.hits+=1;entry.attackers.add(event.extra)

    def report(self,now,values=None,name=lambda class_name:'',log=False):
        """The spoken account. values: the current fresh frame or {}. log: whether the game log is being read."""
        with self.lock:
            self.entries=[e for e in self.entries if now-e.end<=KEEP]
            return 'Checking your black box data now. '+self._account(now,values or {},name,log)

    def _account(self,now,values,name,log):
        if not self.entries:
            if self.missile_at is not None and now-self.missile_at<=KEEP:
                return f'A missile warning came on {_ago(now-self.missile_at)}, but I recorded no damage after it.'
            if values:
                state=_join([f'{label} {values[key]:.0f} percent' for key,label in (('hull_pct','hull'),('shield_pct','shields')) if _number(values.get(key)) is not None] or ['no damage readings'])
                return f'I have recorded no damage in the last {KEEP//60} minutes. Right now: {state}.'
            if log or self.heard is not None and now-self.heard<=KEEP:return f'I have recorded no damage in the last {KEEP//60} minutes.'
            return "I have nothing recorded. I'm not getting ship telemetry or reading the ship's log right now."
        e=self.entries[-1];parts=[]
        ship=name(e.ship) or e.ship.replace('_',' ')
        when=_ago(now-e.end)
        if e.lost is not None:parts.append(f'Your {ship or "ship"} was destroyed {when}.')
        else:parts.append(f'Your last damage was {when}.')
        parts+=cause(e)
        lost=[f'{label} from {a:.0f} to {b:.0f} percent' for label,pair in (('shields',e.shield),('hull',e.hull)) if pair for a,b in (pair,)]
        if lost:parts.append('You lost '+_join(lost)+'.')
        elif e.faces:parts.append('Your '+_join([f for f in FACES if f in e.faces])+' shields took damage.')
        if e.lights:parts.append('Warning lights came on for '+_join(sorted(e.lights))+'.')
        if e.off:parts.append('These switched off: '+_join(sorted(e.off))+'.')
        if e.injuries:parts.append('You took a '+_join([i+' injury' for i in e.injuries[-3:]])+'.')
        earlier=len(self.entries)-1
        if earlier:parts.append(f'I also recorded {earlier} earlier damage {"event" if earlier==1 else "events"} in the last {KEEP//60} minutes.')
        return ' '.join(parts)


def cause(e):
    """Sentences about what did it, never more certain than the sources."""
    if e.collision is not None or e.lost=='collision':
        speed=f' at about {e.collision} meters per second' if e.collision else ''
        return [f"It was a collision: the ship's log records you hitting something{speed}."]
    combat=["The ship's log lists it as combat."] if e.lost=='combat' else []
    if e.missile:
        also=' The hit warning was on too, so gunfire may have done some of it.' if e.hit or e.hits else ''
        return combat+['Most likely a missile or torpedo, because your missile warning was on. Your sensors cannot tell those two apart.'+also]
    if e.stop and (e.hit or e.hits):
        return combat+['I cannot say for certain. You were being hit and also stopped dead, so it may be gunfire or a collision.']
    if e.stop:
        return combat+[f'Most likely a collision: you lost {e.stop:.0f} meters per second in an instant, with no missile or hit warning.']
    if e.hit or e.hits:
        who=_join(sorted('a '+a if a!='another attacker' else a for a in e.attackers)) if e.attackers else ''
        why=f"the ship's log shows hits on you from {who}" if who else 'your incoming hit warning was on'
        return combat+[f'Most likely gunfire: {why}, with no missile warning. Your sensors do not record the weapon type.']
    if combat:return combat+['It does not say which weapon, so the exact cause is unknown.']
    maybe=' Your proximity warning was on, so a collision is possible, but I cannot confirm it.' if e.proximity else ''
    return ["Cause unknown. There was no missile or hit warning, and your sensors don't record what did the damage."+maybe]
