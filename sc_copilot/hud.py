"""The HUD window's facts (owner request 2026-12-27): contracts, the missile light, and the player's own map markers.

A position comes only from the game's /showlocation command, which the player types; it puts one line on the clipboard and Nexus reads
it when they click. Body positions are fixed figures for Stanton from an MIT-licensed community database (Valalol,
Star-Citizen-Navigation; notice in third_party/licences). Telemetry sends no position. No network, nothing sent to the game.
"""
import json
import math
import re
import time
from pathlib import Path

from .local_time import BODIES
from .safe_store import read,write

# name: (x, y, z in km as the database gives them, radius in m). Lagrange points have no radius.
_PLACES={
    'Hurston':(12850457,0,0,1000000),'Crusader':(-18962176,-2664960,0,7450010),'ArcCorp':(18587665,-22151917,0,800000),
    'microTech':(22462085,37185745,0,1000000),
    'Aberdeen':(12905758,40956,0,274000),'Arial':(12892673,-31476,0,344500),'Ita':(12830195,114914,0,325000),'Magda':(12792686,-74464,0,340830),
    'Cellin':(-18987612,-2709009,0,260000),'Daymar':(-18930540,-2610159,0,295000),'Yela':(-19022917,-2613996,0,313000),
    'Lyria':(18703607,-22121650,0,223000),'Wala':(18379649,-22000467,0,283000),
    'Calliope':(22398369,37168841,0,240000),'Clio':(22476728,37091020,0,337170),'Euterpe':(22488110,37081124,0,213000),
    'HUR-L1':(11565411,0,0,0),'HUR-L2':(14135503,0,0,0),'HUR-L3':(-12850458,-1,0,0),'HUR-L4':(6425228,11128824,0,0),'HUR-L5':(6425228,-11128824,0,0),
    'CRU-L1':(-17065957,-2398464,0,0),'CRU-L2':(-20858376,-2931474,0,0),'CRU-L3':(18962165,2664965,0,0),'CRU-L4':(-7173169,-17754204,0,0),'CRU-L5':(-11789009,15089246,0,0),
    'ARC-L1':(16729135,-19937007,0,0),'ARC-L2':(20446719,-24367451,0,0),'ARC-L3':(-25043447,14458842,0,0),
    'ARC-L4':(28478355,5021502,0,0),'ARC-L5':(-9890423,-27173732,0,0),
    'MIC-L1':(20215824,33467065,0,0),'MIC-L2':(24708827,40905202,0,0),'MIC-L3':(-22457170,-37187612,0,0),
    'MIC-L4':(-20971933,38045504,0,0),'MIC-L5':(43435204,-851407,0,0),
}
# /showlocation counts in meters.
SPACE={name:(x*1000,y*1000,z*1000,r) for name,(x,y,z,r) in _PLACES.items()}
PLANETS={'Hurston':('Aberdeen','Arial','Ita','Magda'),'Crusader':('Cellin','Daymar','Yela'),'ArcCorp':('Lyria','Wala'),'microTech':('Calliope','Clio','Euterpe')}
COPIED=re.compile(r'\s*Coordinates:\s*x:\s*(-?\d{1,12}(?:\.\d+)?)\s+y:\s*(-?\d{1,12}(?:\.\d+)?)\s+z:\s*(-?\d{1,12}(?:\.\d+)?)\s*',re.I)
NEAR=1.5   # within this many radii of a body's middle, a spot turns with that body
FORMAT='nexus-markers-v1'
MAX=200
LIMIT=64*1024


def parse(text):
    """(x, y, z) in meters from what /showlocation copies, or None for anything else."""
    m=COPIED.fullmatch(text) if isinstance(text,str) and len(text)<=200 else None
    if m is None:return None
    pos=tuple(float(v) for v in m.groups())
    return pos if all(abs(v)<1e11 for v in pos) else None


def _spin(body,at):
    """Degrees the body has turned since the clock's zero. Only differences matter, so the unknown offset cancels."""
    return (at/(BODIES[body][0]*3600)*360)%360 if body in BODIES else 0.0


def _turn(x,y,degrees):
    a=math.radians(degrees);return x*math.cos(a)-y*math.sin(a),x*math.sin(a)+y*math.cos(a)


def spot(pos,at):
    """A position as {'body','x','y','z'}: beside a body, measured from its middle with its turning taken out; else in the system."""
    for name,(x,y,z,r) in SPACE.items():
        if r and math.dist(pos,(x,y,z))<=r*NEAR:
            dx,dy=_turn(pos[0]-x,pos[1]-y,-_spin(name,at))
            return {'body':name,'x':dx,'y':dy,'z':pos[2]-z}
    return {'body':'','x':pos[0],'y':pos[1],'z':pos[2]}


def place(where,at):
    """Where a saved spot is in the system at the time `at`."""
    if not where['body']:return where['x'],where['y'],where['z']
    x,y,z,_=SPACE[where['body']];dx,dy=_turn(where['x'],where['y'],_spin(where['body'],at))
    return x+dx,y+dy,z+where['z']


def latlon(where):
    """(latitude, longitude) in radians of a spot beside a body."""
    return math.atan2(where['z'],math.hypot(where['x'],where['y'])),-math.atan2(where['x'],where['y'])


def course(a,b,at):
    """(meters, compass bearing or None) from spot a to spot b. On one body the distance runs over the ground."""
    if a['body'] and a['body']==b['body']:
        (la,oa),(lb,ob)=latlon(a),latlon(b);turn=ob-oa
        angle=math.acos(max(-1.0,min(1.0,math.sin(la)*math.sin(lb)+math.cos(la)*math.cos(lb)*math.cos(turn))))
        bearing=math.degrees(math.atan2(math.sin(turn)*math.cos(lb),math.cos(la)*math.sin(lb)-math.sin(la)*math.cos(lb)*math.cos(turn)))%360
        return angle*SPACE[a['body']][3],bearing
    return math.dist(place(a,at),place(b,at)),None


def nearest(pos):
    """(name, meters above its surface) of the closest body or point."""
    name=min(SPACE,key=lambda n:math.dist(pos,SPACE[n][:3])-SPACE[n][3])
    return name,max(0.0,math.dist(pos,SPACE[name][:3])-SPACE[name][3])


def far(meters):
    if meters<1000:return f'{meters:,.0f} m'
    if meters<1e6:return f'{meters/1000:,.1f} km'
    return f'{meters/1e6:,.1f} thousand km' if meters<1e9 else f'{meters/1e9:,.2f} Gm'


def named(names):
    """The body or point the telemetry's location names mention, most exact name first, or None."""
    known={n.casefold():n for n in SPACE}
    for name in reversed(names if isinstance(names,(tuple,list)) else ()):
        if isinstance(name,str) and name.casefold() in known:return known[name.casefold()]
    return None


# Markers: the player's own, in DATA/hud_markers.json.

def path(data):return Path(data)/'hud_markers.json'


def clean(name):
    return ' '.join(''.join(c for c in str(name) if c.isprintable()).split())[:40]


def load(file):
    saved=read(file,limit=LIMIT);rows=saved.get('markers') if saved.get('format')==FORMAT else None;out=[]
    number=lambda v:type(v) in (int,float) and math.isfinite(v) and abs(v)<1e11
    for row in rows if isinstance(rows,list) else []:
        if (isinstance(row,dict) and isinstance(row.get('name'),str) and clean(row['name']) and (row.get('body')=='' or row.get('body') in SPACE)
                and all(number(row.get(k)) for k in 'xyz')):
            out.append({'name':clean(row['name']),'body':row['body'],**{k:row[k] for k in 'xyz'}})
    return out[-MAX:]


def save(file,rows):
    write(file,json.dumps({'format':FORMAT,'markers':rows},ensure_ascii=False),format=FORMAT,limit=LIMIT)


def add(rows,name,where):
    """A new list with this marker; one of the same name is replaced. Raises ValueError when full."""
    name=clean(name) or f'Marker {len(rows)+1}'
    rest=[r for r in rows if r['name'].casefold()!=name.casefold()]
    if len(rest)>=MAX:raise ValueError(f'{MAX} markers are saved already. Remove one first.')
    return rest+[{'name':name,**where}]


# What the pages say.

def missile(values):
    """'major', 'minor' or None: the game's missile warning light. It gives no direction, distance or kind."""
    state=values.get('warning_missile')
    if not isinstance(state,str):return None
    return 'major' if '_MAJOR_' in state else 'minor' if '_MINOR_' in state else None


def contracts(values,saved=(),now=None):
    """[(title, detail)]: the tracked contract from telemetry first, then other open ones from the game log."""
    now=time.time() if now is None else now;out=[];title=values.get('contract_title')
    if title:
        detail=[]
        if 'contract_total' in values:detail.append(f'{values["contract_done"]}/{values["contract_total"]} done')
        if 'contract_ends_ms' in values:
            left=(values['contract_ends_ms']/1000-now)/60
            detail.append(f'{left:.0f} min left' if left>=0 else 'time limit passed')
        if values.get('contract_objective'):detail.append(values['contract_objective'])
        out.append((title,'  ·  '.join(detail)))
    out+=[(row['name'],'open') for row in saved if not title or row['name'].casefold()!=title.casefold()[:len(row['name'])]]
    return out
