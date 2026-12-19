"""Travel awareness from official telemetry: quantum fuel use per jump, range, law changes and your threat reports.

Session memory only. Quantum fuel rates are learned from your own completed jumps in this session, per ship class.
Nothing is sent to the game and nothing is saved.
"""
from collections import deque
from dataclasses import dataclass
import math
import re
import statistics
import time

TTL=3
MIN_JUMP_KM=1000         # Shorter hops are too noisy to learn from.
RATES_KEPT=10
LAW_COOLDOWN=20
URGENT,INFO,PLACE=2,1,0  # PLACE notices carry location names for the threat lookup and are not shown on their own.

def pct(value):
    return value if type(value) in (int,float) and math.isfinite(value) and 0<=value<=100 else None

def km(value):
    return value if type(value) in (int,float) and math.isfinite(value) and 0<=value<=1e10 else None

def gm(distance_km):
    return f'{distance_km/1e6:,.1f} Gm' if distance_km>=1e6 else f'{distance_km:,.0f} km'


@dataclass(frozen=True)
class Notice:
    level:int
    message:str
    place:tuple=()


@dataclass
class Jump:
    ship:str
    start_fuel:float|None
    destination:str|None
    distance:float|None=None
    last_remaining:float|None=None
    last_fuel:float|None=None
    warned:bool=False


class Tracker:
    def __init__(self):
        self.rates={}   # ship class -> recent quantum fuel percent per Gm.
        self.pending=deque(maxlen=16);self.last_law={};self.jumps=deque(maxlen=50)
        self.reset()

    def reset(self):
        self.ship=None;self.received=None;self.qt=None;self.jump=None
        self.place=None;self.place_candidate=None;self.armistice=None;self.crime=None

    def notice(self,level,message,place=(),now=None):
        self.pending.append((Notice(level,message,place),now))

    def rate(self,ship):
        rates=self.rates.get(ship)
        return statistics.median(rates) if rates else None

    def update(self,values,now):
        if not isinstance(values,dict) or type(now) not in (int,float) or not math.isfinite(now):self.reset();return
        if self.received is not None and now<=self.received:return
        if self.received is None or now-self.received>TTL:self.reset()
        self.received=now
        self.travel(values,now)
        self.law(values,now)

    def travel(self,values,now):
        ship=values.get('ship_class')
        if not isinstance(ship,str) or not re.fullmatch(r'[A-Za-z0-9_./-]{1,100}',ship):
            self.ship=None;self.qt=None;self.jump=None;return
        if ship!=self.ship:self.qt=None;self.jump=None
        self.ship=ship
        state=values.get('qt_state');fuel=pct(values.get('quantum_fuel_pct'));remaining=km(values.get('qt_remaining_km'))
        if state=='traveling':
            if self.qt!='traveling':self.jump=Jump(ship,fuel,values.get('qt_destination'))
            jump=self.jump
            if jump is not None:
                if remaining is not None:
                    jump.distance=remaining if jump.distance is None else max(jump.distance,remaining);jump.last_remaining=remaining
                if fuel is not None:jump.last_fuel=fuel
                rate=self.rate(ship)
                if not jump.warned and rate and jump.distance and jump.start_fuel is not None:
                    need=jump.distance/1e6*rate
                    if need>jump.start_fuel:
                        jump.warned=True
                        self.notice(URGENT,f'Quantum fuel {jump.start_fuel:.0f} percent may not cover this {gm(jump.distance)} jump. About {need:.0f} percent needed at this session\'s rate.',now=now)
        elif self.qt=='traveling' and self.jump is not None:
            self.finish(self.jump,fuel,now)
            self.jump=None
        if state in ('off','idle','aligning','traveling','cooldown'):self.qt=state

    def finish(self,jump,fuel,now):
        end=fuel if fuel is not None else jump.last_fuel
        if jump.distance is None or jump.start_fuel is None or end is None:return
        # The game clears the remaining distance early when travel stops early, so use the last value seen.
        travelled=jump.distance-(jump.last_remaining or 0) if (jump.last_remaining or 0)>max(MIN_JUMP_KM,0.02*jump.distance) else jump.distance
        used=jump.start_fuel-end
        if travelled<MIN_JUMP_KM or used<=0:return
        rate=used/(travelled/1e6)
        if not math.isfinite(rate) or rate>100:return
        self.rates.setdefault(jump.ship,deque(maxlen=RATES_KEPT)).append(rate)
        self.jumps.append((travelled,used))
        median=self.rate(jump.ship)
        message=f'Jump done: {gm(travelled)}'+(f' to {jump.destination}' if jump.destination else '')+f' used {used:.1f} percent quantum fuel.'
        if median and end>0:message+=f' About {gm(end/median*1e6)} of range left at this session\'s rate.'
        self.notice(INFO,message,now=now)

    def law(self,values,now):
        names=values.get('location_names')
        names=names if isinstance(names,tuple) and names and all(isinstance(n,str) for n in names) else None
        if names is not None and names!=self.place:
            # Require two frames in a row so a flicker during a transition is not an arrival.
            if self.place_candidate==names:
                self.place=names;self.place_candidate=None
                self.notice(PLACE,'Arrived at '+names[-1],names,now)
            else:self.place_candidate=names
        armistice=values.get('armistice_zone')
        if type(armistice) is bool:
            if self.armistice is not None and armistice!=self.armistice and now-self.last_law.get('armistice',-math.inf)>=LAW_COOLDOWN:
                self.last_law['armistice']=now
                self.notice(INFO,'Entered an armistice zone.' if armistice else 'Left the armistice zone.',now=now)
            self.armistice=armistice
        crime=values.get('crime_stat')
        if type(crime) is int and 0<=crime<=10:
            if self.crime is not None and crime!=self.crime:
                if crime>self.crime:self.notice(URGENT,f'CrimeStat now {crime}.',now=now)
                elif crime==0:self.notice(INFO,'CrimeStat cleared.',now=now)
            self.crime=crime

    def debrief(self):
        if not self.jumps:return [],''
        distance=sum(d for d,_ in self.jumps);used=sum(u for _,u in self.jumps)
        return [f'Travel: {len(self.jumps)} measured quantum jumps, {gm(distance)} in total, {used:.1f} percent quantum fuel used.'],f'{len(self.jumps)} quantum jumps, {gm(distance)}.'

    def drain(self,now):
        """Pending notices. Urgent ones older than TTL are dropped."""
        if type(now) not in (int,float) or not math.isfinite(now):return ()
        result=tuple(n for n,stamp in self.pending if n.level!=URGENT or (stamp is not None and 0<=now-stamp<=TTL))
        self.pending.clear()
        return result

    def report(self,values=None):
        lines=['Quantum fuel use learned this session (official telemetry; your completed jumps only, not saved):']
        if not self.rates:lines.append('No completed jumps over 1,000 km yet.')
        for ship,rates in sorted(self.rates.items()):
            lines.append(f'{ship}: {statistics.median(rates):.2f} percent per Gm (median of {len(rates)} jumps).')
        fuel=pct((values or {}).get('quantum_fuel_pct'));ship=(values or {}).get('ship_class')
        rate=self.rate(ship) if isinstance(ship,str) else None
        if fuel is not None and rate:lines.append(f'Now: {fuel:.0f} percent quantum fuel, about {gm(fuel/rate*1e6)} of range at that rate.')
        elif fuel is not None:lines.append(f'Now: {fuel:.0f} percent quantum fuel; make a jump to learn this ship\'s rate.')
        lines.append('Rates vary with drive, ship mass and route. Keep a reserve and check the in-game route planner before long trips.')
        return '\n'.join(lines)


def threats_here(kb,names,*,now=None):
    """Your own unexpired /threat-report entries for any level of this location, most specific first."""
    now=time.time() if now is None else now
    names=[n for n in names if isinstance(n,str) and n.strip()][:8]
    if not names:return []
    with kb.connect() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='threat_reports'").fetchone():return []
        rows=db.execute(f"SELECT location,level,note,expires FROM threat_reports WHERE expires>? AND location COLLATE NOCASE IN ({','.join('?'*len(names))})",(now,*names)).fetchall()
    order={n.casefold():i for i,n in enumerate(names)}
    rows.sort(key=lambda r:-order.get(str(r[0]).casefold(),0))
    return [f'Your threat report for {loc}: {level}, expires in {max(0,(expires-now)/60):.0f} min'+(f'. {note}' if note else '.') for loc,level,note,expires in rows]
