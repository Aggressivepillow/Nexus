"""Live displays: what the Ship, Quantum, Body and Status tabs show, from the official 5.0 telemetry only.

Real data (SDK 5.0.4 types.proto): heading, speed, vertical speed, shield faces, hull, gear, lights, doors, quantum
state/spool/calibration/ETA/distance, overall health and vitals, crime stat, seat operator mode and the game's own
performance statistics (only while the game's telemetry debug info is on).
Not in the telemetry, so never shown as fact: pitch, roll, position, per-limb injuries. Climb angle and bank are
estimated from vertical speed and turn rate and are always labelled as estimates.
Session memory only: none of these keys are in telemetry_history.FIELDS, and nothing here is logged.
"""
import math
from dataclasses import dataclass,field

TABS=('ship','quantum','body','status','tools')
VEHICLE_TYPES={'VEHICLE_TYPE_'+s:s.lower() for s in ('SPACESHIP','GROUND','GRAVLEV','BOAT')}
OPERATOR_MODES={'ACTOR_OPERATOR_MODE_'+s:s.lower() for s in ('INACTIVE','FLIGHT','COMBAT','TURRET','MISSILE','SCANNING','MINING','QUANTUM_NAVIGATION','REFUEL','SALVAGE')}
ACTIVITIES=('offline','on_foot','eva','flight','combat','mining','salvage','scanning','refuel','quantum','downed','dead')
ACTIVITY_TAB={'offline':'status','on_foot':'body','eva':'body','downed':'body','dead':'body','quantum':'quantum','mining':'tools','salvage':'tools'}   # Every other scene (situations.py) uses the Ship tab.
ACTIVITY_LABEL={'offline':'No telemetry','on_foot':'On foot','eva':'EVA','flight':'Flight','combat':'Combat','mining':'Mining',
                'salvage':'Salvage','scanning':'Scanning','refuel':'Refuel','quantum':'Quantum','downed':'Downed','dead':'Dead',
                'landing':'Gear down','landed':'Landed','hangar':'Hangar','ground':'Ground vehicle'}   # The last row is added by situations.scene_of.
PERF={  # key: (path inside game.debug, upper bound)
    'perf_fps':('fps',2000),'perf_frame_ms':('frame_time_ms',10000),'perf_main_ms':('main_thread_ms',10000),
    'perf_render_ms':('render_thread_ms',10000),'perf_gpu_ms':('gpu_ms',10000),
    'perf_vram_used_mb':('vram.used_mb',1<<22),'perf_vram_budget_mb':('vram.budget_mb',1<<22),
    'net_ping_ms':('network.ping_ms',100000),'server_fps':('server.fps',2000),
}
SEVERITY=('ok','minor','serious','critical')


def finite(value,high,low=0):
    return type(value) in (int,float) and math.isfinite(value) and low<=value<=high

def enum_name(message,name,value):
    field=message.DESCRIPTOR.fields_by_name.get(name) if message is not None else None
    if field is None or field.enum_type is None or type(value) is not int:return None
    member=field.enum_type.values_by_number.get(value)
    return member.name if member is not None else None


def project(frame,present):
    """Telemetry values the live displays need that live_telemetry.project does not already read."""
    out={}
    vehicle=present(frame,'vehicle.state')
    if vehicle is not None:
        kind=VEHICLE_TYPES.get(enum_name(vehicle,'type',present(vehicle,'type')))
        if kind:out['vehicle_type']=kind
        travel=present(vehicle,'quantum_travel')
        if travel is not None:   # Inside a present quantum message an absent ratio is the documented 0.
            for key,name in (('qt_spool_pct','spool_ratio'),('qt_calibration_pct','calibration_ratio')):
                value=present(travel,name)
                if value is None:value=0.0
                if finite(value,1):out[key]=round(value*100,1)
    state=present(frame,'actor.state')
    if state is not None:
        mode=OPERATOR_MODES.get(enum_name(state,'operator_mode',present(state,'operator_mode')))
        if mode:out['operator_mode']=mode
    weapons=present(frame,'weapons.weapons')
    if weapons is not None:   # Item names only (e.g. "Arbor MH1 Mining Laser"); the Tools tab matches them to known tools.
        names=[]
        for row in list(weapons)[:32]:
            name=present(row,'name')
            if isinstance(name,str):
                name=' '.join(name.split())
                if 1<=len(name)<=100 and name.isprintable() and name not in names:names.append(name)
        if names:out['weapon_names']=tuple(names)
    debug=present(frame,'game.debug')
    if debug is not None:
        for key,(path,high) in PERF.items():
            value=present(debug,path)
            if finite(value,high):out[key]=round(value,1)
        network=present(debug,'network')
        if network is not None:
            loss=present(network,'packet_loss_percent')
            loss=0.0 if loss is None else loss
            if finite(loss,100):out['net_loss_pct']=round(loss,1)
        server=present(debug,'server')
        if server is not None:
            hitches=present(server,'hitch_count')
            hitches=0 if hitches is None else hitches
            if type(hitches) is int and 0<=hitches<1<<32:out['server_hitches']=hitches
    return out


def life_after(life,events):
    """Downed/dead from the game's discrete events; a spawn or respawn clears it."""
    for kind in events:
        if kind=='GAME_EVENT_TYPE_ACTOR_DOWNED':life='downed'
        elif kind=='GAME_EVENT_TYPE_ACTOR_DEAD':life='dead'
        elif kind in ('GAME_EVENT_TYPE_ACTOR_SPAWN','GAME_EVENT_TYPE_ACTOR_RESPAWN'):life=None
    return life


def lit(state):
    return isinstance(state,str) and ('_MAJOR_' in state or '_MINOR_' in state)


def activity(values,life=None):
    if life in ('downed','dead'):return life
    if not values:return 'offline'
    if values.get('qt_state') in ('aligning','traveling'):return 'quantum'
    loco=values.get('actor_locomotion')
    if loco=='ACTOR_LOCOMOTION_STATE_ON_FOOT':return 'on_foot'
    if loco=='ACTOR_LOCOMOTION_STATE_EVA':return 'eva'
    mode=values.get('operator_mode')
    if mode in ('combat','turret','missile') or values.get('actor_crew_role')=='ACTOR_CREW_ROLE_GUNNER':return 'combat'
    if any(lit(values.get('warning_'+k)) for k in ('hit','missile')):return 'combat'
    if mode in ('mining','salvage','scanning','refuel'):return mode
    if mode=='quantum_navigation':return 'quantum'
    if any(k in values for k in ('ship_class','heading_raw','speed_raw','hull_pct')):return 'flight'
    return 'on_foot' if any(k.startswith('actor_') for k in values) else 'offline'


def turn(a,b):
    """Signed shortest angle from heading a to heading b in degrees."""
    return (b-a+180)%360-180


class Attitude:
    """Heading is real. Climb angle comes from vertical speed over speed; bank from turn rate (coordinated-turn
    estimate, clamped). Both are labelled estimates: the game sends neither pitch nor roll."""
    def __init__(self):self.heading=None;self.stamp=None;self.bank=0.0;self.climb=0.0

    def update(self,values,now):
        heading=values.get('heading_raw');speed=values.get('speed_raw');vs=values.get('vertical_speed_indicator_raw')
        if not finite(heading,360):self.heading=None;self.stamp=None;return self
        if finite(speed,1e5) and finite(vs,1e5,-1e5) and speed>=5:
            self.climb=math.degrees(math.asin(max(-1.0,min(1.0,vs/speed))))
        else:self.climb=0.0
        target=0.0
        if self.heading is not None and self.stamp is not None and 0<now-self.stamp<=2 and finite(speed,1e5):
            rate=math.radians(turn(self.heading,heading)/(now-self.stamp))
            target=math.degrees(math.atan(speed*rate/9.81)) if speed>=5 else 0.0
            target=max(-60.0,min(60.0,target))
        self.bank+=(target-self.bank)*0.5
        if abs(self.bank)<0.5:self.bank=0.0
        self.heading=heading;self.stamp=now
        return self


@dataclass(frozen=True)
class Condition:
    label:str
    detail:str
    severity:str
    area:str   # head, chest, heart, stomach, body: where the tag points on the figure


def pct(values,gauge):
    cur,mx=values.get('actor_'+gauge+'_current'),values.get('actor_'+gauge+'_max')
    if not finite(cur,1e9,-1e9) or not finite(mx,1e9) or mx<=0:return None
    return max(0.0,min(100.0,cur*100/mx))


def level(value,minor,serious,critical):
    """Severity for a falling percentage: below critical/serious/minor thresholds."""
    if value is None:return 'ok'
    return 'critical' if value<critical else 'serious' if value<serious else 'minor' if value<minor else 'ok'


INJURY_LEVEL={'minor':'minor','moderate':'serious','severe':'critical'}


def conditions(values,life=None,injuries=()):
    """Body status tags. Thresholds are Nexus's own, not the game's; telemetry has no per-limb injuries, so
    injuries (part, severity, tier) are the ones the game log reported."""
    out=[Condition(part.capitalize() or 'Injury',f'Tier {tier} med bed' if tier else 'Med bed',INJURY_LEVEL.get(severity,'serious'),part or 'body')
         for part,severity,tier in injuries]
    if life=='dead':out.append(Condition('Dead','Reported by the game','critical','body'))
    elif life=='downed':out.append(Condition('Downed','Incapacitated; needs a medic','critical','body'))
    health=pct(values,'health')
    if health is not None and level(health,75,50,25)!='ok':out.append(Condition('Health',f'{health:.0f}%',level(health,75,50,25),'body'))
    oxygen=pct(values,'oxygen')
    if oxygen is not None and level(oxygen,60,40,20)!='ok':out.append(Condition('Oxygen',f'{oxygen:.0f}%',level(oxygen,60,40,20),'chest'))
    heart=values.get('actor_heart_rate_raw')
    if finite(heart,400) and heart>0 and (heart>=140 or heart<40):
        out.append(Condition('Heart rate',f'{heart:.0f} bpm','serious' if heart>=170 or heart<30 else 'minor','heart'))
    temp=values.get('actor_body_temperature_current')
    if finite(temp,100,-100) and (temp<35 or temp>38.5):
        cold=temp<35;bad=temp<32 or temp>40
        out.append(Condition('Too cold' if cold else 'Too hot',f'{temp:.1f} °C','serious' if bad else 'minor','body'))
    for gauge,label in (('hunger','Hungry'),('thirst','Thirsty')):
        value=pct(values,gauge)
        if value is not None and level(value,30,15,5)!='ok':out.append(Condition(label,f'{value:.0f}%',level(value,30,15,5),'stomach'))
    drugs=values.get('actor_intoxication_level')
    if type(drugs) is int and 1<=drugs<=3:
        out.append(Condition(('Mildly intoxicated','Intoxicated','Overdosed')[drugs-1],f'Level {drugs}',SEVERITY[drugs],'head'))
    rad=values.get('environment_radiation_raw')
    if finite(rad,1e9) and rad>0:out.append(Condition('Radiation',f'{rad:.2f} exposure rate','minor' if rad<1 else 'serious','body'))
    if values.get('environment_breathable') is False and oxygen is not None and oxygen<100:
        out.append(Condition('Unbreathable air','Keep your helmet on','minor','head'))
    return out


def worst(items):
    return max((SEVERITY.index(c.severity) for c in items),default=0)


def shield_faces(values):
    """(front, back, left, right) percentages, or a single bubble, or ()."""
    names=('front','back','left','right')
    faces=tuple(values.get('shield_'+n+'_pct') for n in names)
    if all(finite(v,100) for v in faces):return faces
    if all(finite(v,100) for v in faces[:2]):return faces[:2]
    level=values.get('shield_pct')
    return (level,) if finite(level,100) else ()


def quantum_phase(values):
    state=values.get('qt_state')
    if state=='aligning':return 'spooling' if values.get('qt_spool_pct',100)<100 else 'calibrating'
    return state if state in ('traveling','cooldown','idle','off') else None


def distance_text(km):
    if not finite(km,1e13):return '—'
    if km>=1e6:return f'{km/1e6:,.2f} Gm'
    if km>=1000:return f'{km/1000:,.1f} Mm'
    return f'{km:,.1f} km'


def eta_text(seconds):
    if not finite(seconds,7*86400):return '—'
    seconds=int(round(seconds));m,s=divmod(seconds,60);h,m=divmod(m,60)
    return f'{h}:{m:02d}:{s:02d}' if h else f'{m}:{s:02d}'


def perf_rows(values):
    """(label, text, severity) rows for the Status tab; empty when the game's debug info is off."""
    rows=[]
    def add(key,label,fmt,bad=None,worse=None,high=True):
        value=values.get(key)
        if value is None:return
        sev='ok'
        if bad is not None:
            over=(lambda t:value>=t) if high else (lambda t:value<=t)
            sev='serious' if over(worse) else 'minor' if over(bad) else 'ok'
        rows.append((label,fmt.format(value),sev))
    add('perf_fps','Game FPS','{:.0f}',30,20,high=False)
    add('perf_frame_ms','Frame time','{:.1f} ms',33.4,50)
    add('perf_main_ms','Main thread','{:.1f} ms')
    add('perf_render_ms','Render thread','{:.1f} ms')
    add('perf_gpu_ms','GPU','{:.1f} ms')
    if 'perf_vram_used_mb' in values and 'perf_vram_budget_mb' in values:
        used,budget=values['perf_vram_used_mb'],values['perf_vram_budget_mb']
        sev='serious' if budget and used>=budget else 'minor' if budget and used>=0.9*budget else 'ok'
        rows.append(('Video memory',f'{used/1024:.1f} / {budget/1024:.1f} GB',sev))
    add('net_ping_ms','Ping','{:.0f} ms',120,250)
    add('net_loss_pct','Packet loss','{:.1f}%',1,5)
    add('server_fps','Server FPS','{:.0f}',10,5,high=False)
    add('server_hitches','Server hitches','{:d}')
    return rows


@dataclass
class View:
    """Everything one paint needs, built from one snapshot."""
    fresh:bool
    status:str
    activity:str
    values:dict=field(default_factory=dict)
    life:str|None=None
    scene:str='offline'   # The steady scene from situations.Follower; the activity is this frame's alone.
    injuries:tuple=()

    @property
    def tab(self):return ACTIVITY_TAB.get(self.scene,'ship')
    @property
    def label(self):return ACTIVITY_LABEL[self.scene]
    @property
    def ship(self):return self.values.get('ship_class') or self.values.get('vehicle_type','').title() or None
    @property
    def conditions(self):return conditions(self.values,self.life,self.injuries)
    @property
    def crime(self):
        value=self.values.get('crime_stat')
        return value if type(value) is int else None


def view(status,values,fresh,life=None,scene=None,injuries=()):
    from .situations import scene_of
    values=dict(values) if fresh else {}
    return View(bool(fresh),status,activity(values,life),values,life,scene if fresh and scene else scene_of(values,life),tuple(injuries))
