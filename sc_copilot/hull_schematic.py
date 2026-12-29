"""Original parametric hull studies. Only outside dimensions come from the catalogue.
No game geometry. +X is starboard, -Z is forward, +Y is up.
"""
import math
import sqlite3
import struct
from pathlib import Path
from .model_view import IDENTITY


def dimensions(ship):
    values = ship.get('dimension') or {}
    if not isinstance(values, dict):
        return None
    size = tuple(values.get(k) for k in ('length', 'width', 'height'))
    if all(type(x) in (float, int) and 0.01 <= x <= 5000 for x in size):
        return size
    # RSI technical specs, https://robertsspaceindustries.com/en/comm-link/transmission/20965-Argo-MOTH
    if str(ship.get('class_name','')).casefold()=='argo_moth':
        return 45,25.75,15


def catalog(kb):
    from .loadout_board import fleet
    return [dict(id=s['class_name'].casefold(), name=s['name'], kind='ship', points=[],
                 version=s.get('version',''), schematic=s)
            for s in fleet(kb).values() if isinstance(s.get('class_name'),str) and s['class_name'] and dimensions(s)]


def from_local(folder, ship_class):
    """Called on the hologram loader thread. A missing database must stay missing."""
    path = Path(folder) / 'knowledge.sqlite'
    if not path.is_file() or not isinstance(ship_class,str):
        return None
    class Reader:
        def connect(self):
            return sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True, timeout=1)
    from .ship_catalog import ships
    try:
        for ship in ships(Reader()):
            if str(ship.get('class_name','')).casefold()==ship_class.casefold() and dimensions(ship):
                return build(ship)
    except sqlite3.Error:
        return None


def build(ship):
    """Loft bevelled sections, then scale the complete assembly to the measured envelope."""
    size = dimensions(ship)
    if not size:
        raise ValueError('Missing hull measurements')
    length, width, height = size
    pieces = []
    def loft(name, sections):
        # Each station is z, half-beam, half-height, centre x, centre y.
        rings = []
        for z,w,h,x,y in sections:
            rings.append([(x+w*u,y+h*v,z) for u,v in
                          ((-.64,1),(.64,1),(1,.46),(1,-.46),(.64,-1),(-.64,-1),(-1,-.46),(-1,.46))])
        faces = [rings[0],rings[-1][::-1]]
        for a,c in zip(rings,rings[1:]):
            for i in range(8):
                faces.append([a[i-1],c[i-1],c[i],a[i]])
        pieces.append((name,faces))

    def pod(name,x,y,z,w,h,depth):
        loft(name,[(z-depth,w*.56,h*.55,x,y),(z-.65*depth,w,h,x,y),
                   (z+.77*depth,w,h,x,y),(z+depth,w*.78,h*.81,x,y)])

    career = ship.get('career')
    medical = ship.get('role')=='Medical'
    wide = career in ('Transporter','Transport','Industrial') or medical
    if ship.get('is_power_suit'):
        pod('Torso',0,.3,0,.28,.28,.26)
        pod('Frame',0,.62,-.08,.21,.15,.16)
        for s in (-1,1):
            pod('Arm',s*.39,.19,-.13,.11,.31,.14)
            pod('Leg',s*.17,-.23,0,.13,.34,.13)
            pod('Foot',s*.17,-.53,-.13,.14,.07,.25)
    elif ship.get('is_vehicle'):
        pod('Chassis',0,0,0,.37,.16,.49)
        pod('Cab',0,.21,-.14,.27,.09,.22)
        for s in (-1,1):
            for z in (-.31,0,.31):
                pod('Running gear',s*.4,-.12,z,.1,.15,.125)
        if career=='Combat':
            pod('Turret',0,.36,0,.19,.1,.18)
            pod('Barrel',0,.37,-.29,.035,.034,.28)
    else:
        bike=ship.get('is_gravlev')
        beam=.16 if bike else .29 if wide else .19
        nose=.62 if wide else .15
        loft('Backbone',[(-.5,beam*nose,.045,0,0),(-.29,beam*.84,.125,0,.02),
                         (.11,beam,.15,0,0),(.40,beam*.84,.125,0,0),(.46,beam*.65,.075,0,0)])
        pod('Bridge',0,.14,-.23,beam*.58,.095,.18)
        for s,side in ((-1,'Port'),(1,'Starboard')):
            if wide:
                pod(side+' bay',s*.34,0,0,.135,.145,.36)
                for z in (-.23,-.04,.15):
                    pod(side+' rib',s*.34,0,z,.15,.16,.022)
            elif not bike:
                sweep=.10 if career=='Exploration' else .24
                loft(side+' foil',[(-.21,.035,.025,s*.13,0),(sweep-.12,.19,.04,s*.26,0),
                                    (sweep+.03,.17,.03,s*.33,0),(.36,.05,.015,s*.425,0)])
            else:
                pod(side+' skid',s*.36,-.04,0,.09,.075,.39)
            x=.33 if wide else .22 if not bike else .35
            pod(side+' drive',s*x,0,.31,.105,.105,.19)
            pod(side+' nozzle',s*x,0,.48,.086,.085,.034)
            if not wide:
                loft(side+' vane',[(.09,.02,.02,s*x,.06),(.32,.024,.118,s*(x+.04),.15),
                                   (.405,.015,.09,s*(x+.06),.14)])
        if medical:
            pod('Rescue module',0,.15,.16,.15,.1,.14)
            pod('Beacon',0,.26,.16,.025,.02,.085)
            pod('Beacon cross',0,.26,.16,.085,.02,.025)
    points=[p for _,faces in pieces for face in faces for p in face]
    lo,hi=tuple(map(min,zip(*points))),tuple(map(max,zip(*points)))
    extents=(width,height,length)
    def scaled(p):
        return tuple(extents[i]*((p[i]-lo[i])/(hi[i]-lo[i])-.5) for i in range(3))
    def buffer(values,code,count,fmt):
        return (struct.pack('<'+str(len(values))+fmt,*values),code,count,len(values)//count)
    meshes,draws={},[]
    triangles=0
    for idx,(name,faces) in enumerate(pieces):
        vertices,normals,indices=[],[],[]
        for face in faces:
            pts=list(map(scaled,face))
            a,b,c=pts[:3]
            u,v=([q[i]-a[i] for i in range(3)] for q in (b,c))
            normal=[u[i-2]*v[i-1]-u[i-1]*v[i-2] for i in range(3)]
            norm=math.hypot(*normal) or 1
            start=len(vertices)//3
            for p in pts:
                vertices.extend(p)
                normals.extend(x/norm for x in normal)
            for i in range(1,len(pts)-1):
                indices.extend((start,start+i,start+i+1))
        triangles+=len(indices)//3
        meshes[idx]=dict(position=buffer(vertices,5126,3,'f'),normal=buffer(normals,5126,3,'f'),
                         uv=None,indices=buffer(indices,5125,1,'I'),box=(scaled(lo),scaled(hi)))
        color=(.15,.7,.93,1) if 'nozzle' in name or name=='Bridge' else (.35,.49,.65,1)
        draws.append(dict(part=idx,matrix=IDENTITY,mesh=idx,color=color,metal=.38,rough=.55,blend=False,textures={}))
    return dict(parts=[n for n,_ in pieces],meshes=meshes,draws=draws,images={},triangles=triangles,
                low=tuple(-v/2 for v in extents),high=tuple(v/2 for v in extents),schematic=True)
