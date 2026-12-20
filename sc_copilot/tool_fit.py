"""Mining lasers, mining modules, mining gadgets, salvage heads, salvage modules and tractor beams for the Live displays Tools tab.

Where the parts come from, best first:
1. "game": names the official telemetry reports in its weapons list that match a knowledge-base tool item. Whether the
   game lists mining or salvage heads there is not yet verified in play; when it does, they win.
2. "yours": the fit you saved for that ship in the Tools tab (tool_fits.json in the data folder).
3. "stock": the default loadout in the knowledge-base ship record (Star Citizen Wiki API), which may differ from yours.
Stats come from knowledge-base item records. Combined mining figures (laser power with modules, summed modifiers) are
simple estimates, not the game's exact stacking rules, and are labelled as such.
Mining gadgets (BoreMax, OptiMax, ...) are placed by hand on the rock, not fitted to the ship. You pick the one you placed
in the Tools tab; its modifiers are added to each mining laser's estimate. Only one gadget per rock: the game warns that more
can make the deposit explode.
"""
import json
import math
import os
import re
import sqlite3
import tempfile
from dataclasses import dataclass,field

TOOL_TYPES=('WeaponMining','SalvageHead','TractorBeam')
MODULE_TYPES={'WeaponMining':'MiningModifier','SalvageHead':'SalvageModifier'}
GADGET_TYPE='Gadget'
KIND_LABEL={'WeaponMining':'Mining laser','SalvageHead':'Salvage head','TractorBeam':'Tractor beam'}
MODIFIER_LABEL={'resistance':'Resistance','laser_instability':'Instability','optimal_charge_window_size':'Charge window',
                'optimal_charge_rate':'Charge rate','all_charge_rates':'All charge rates','inert_materials':'Inert materials',
                'shatter_damage':'Shatter damage','overcharge_rate':'Overcharge rate','cluster_modifier':'Clustering','cluster_factor':'Clustering',
                'extraction_throughput':'Extraction'}
NAME=re.compile(r'[^\x00-\x1f\x7f]{1,100}\Z')
MAX_FITS=200
MAX_BYTES=256*1024
MAX_DEPTH=6


def number(value,high=1e12,low=-1e12):
    try:value=float(value.strip().rstrip('%').replace('+','')) if isinstance(value,str) else value
    except ValueError:return None
    return value if type(value) in (int,float) and math.isfinite(value) and low<=value<=high else None


def name_ok(value):
    return isinstance(value,str) and NAME.match(value) is not None and value==value.strip()


@dataclass(frozen=True)
class Part:
    """One tool or module with the stats the Tools tab draws."""
    kind:str
    name:str
    size:int|None=None
    stats:dict=field(default_factory=dict)
    modifiers:dict=field(default_factory=dict)

    @property
    def active(self):return self.stats.get('mode')=='Active'


def modifier_map(raw):
    out={}
    if isinstance(raw,dict):
        for key,value in list(raw.items())[:20]:
            value=number(value,1000,-1000)
            if isinstance(key,str) and re.fullmatch(r'[a-z_]{1,40}',key) and value is not None and value!=0:out[key]=value
    return out


def part(kind,item):
    """Normalize a knowledge-base item record (any of the tool or module types) into a Part, or None."""
    if not isinstance(item,dict) or not name_ok(item.get('name')):return None
    size=item.get('size') if type(item.get('size')) is int and 0<=item.get('size')<=12 else None
    stats={};mods={}
    if kind=='WeaponMining':
        ml=item.get('mining_laser') if isinstance(item.get('mining_laser'),dict) else {}
        power=ml.get('laser_power') if isinstance(ml.get('laser_power'),dict) else {}
        for key,value in (('power_min',power.get('min')),('power_max',power.get('max')),('optimal_range',ml.get('optimal_range')),
                          ('max_range',ml.get('maximum_range')),('extraction',ml.get('extraction_throughput')),('slots',ml.get('module_slots'))):
            value=number(value,1e7,0)
            if value is not None:stats[key]=value
        mods=modifier_map(ml.get('modifier_map'))
    elif kind=='MiningModifier':
        mm=item.get('mining_modifier') if isinstance(item.get('mining_modifier'),dict) else {}
        if mm.get('type') in ('Active','Passive'):stats['mode']=mm['type']
        for key in ('charges','duration'):
            value=number(mm.get(key),1e4,0)
            if value is not None and (key!='charges' or mm.get('type')=='Active'):stats[key]=value
        pm=number(mm.get('power_modifier'),10,-1)
        if pm:stats['power_modifier']=pm
        mods=modifier_map(mm.get('modifier_map'))
    elif kind==GADGET_TYPE:
        if not is_mining_gadget(item):return None
        mm=item.get('mining_modifier') if isinstance(item.get('mining_modifier'),dict) else {}
        mods=modifier_map(mm.get('modifier_map'))
    elif kind=='SalvageHead':
        vw=item.get('vehicle_weapon') if isinstance(item.get('vehicle_weapon'),dict) else {}
        value=number(vw.get('range'),1e5,0)
        if value is not None:stats['range']=value
    elif kind=='SalvageModifier':
        wm=item.get('weapon_modifier') if isinstance(item.get('weapon_modifier'),dict) else {}
        salvage=wm.get('salvage') if isinstance(wm.get('salvage'),dict) else {}
        for key,src in (('speed','salvage_speed_multiplier'),('radius','radius_multiplier'),('efficiency','extraction_efficiency')):
            value=number(salvage.get(src),100,0)
            if value is not None:stats[key]=value
    elif kind=='TractorBeam':
        tb=item.get('tractor_beam') if isinstance(item.get('tractor_beam'),dict) else {}
        rng=tb.get('range') if isinstance(tb.get('range'),dict) else {}
        force=tb.get('force') if isinstance(tb.get('force'),dict) else {}
        for key,value in (('range',rng.get('max')),('full_strength',rng.get('full_strength_distance')),('force_max',force.get('max'))):
            value=number(value,1e9,0)
            if value is not None:stats[key]=value
    else:return None
    return Part(kind,item['name'],size,stats,mods)


def is_mining_gadget(item):
    """The Wiki's Gadget type also holds decorative chess pieces; mining gadgets are classified Mining.Gadget."""
    mm=item.get('mining_modifier') if isinstance(item.get('mining_modifier'),dict) else {}
    return item.get('classification')=='Mining.Gadget' or mm.get('item_type')=='Gadget'


@dataclass(frozen=True)
class Slot:
    name:str
    kind:str            # MiningModifier or SalvageModifier
    stock:dict|None     # knowledge-base item record equipped by default, if any


@dataclass(frozen=True)
class Mount:
    path:str            # port names from the ship root, joined with '/'
    kind:str            # WeaponMining, SalvageHead or TractorBeam
    size:int|None
    stock:dict|None
    slots:tuple

    @property
    def label(self):
        low=self.path.lower();side=' (left)' if 'left' in low else ' (right)' if 'right' in low else ''
        return KIND_LABEL[self.kind]+side


def port_types(port):
    kinds={port.get('type')} if isinstance(port.get('type'),str) else set()
    for t in port.get('compatible_types') or ():
        if isinstance(t,dict) and isinstance(t.get('type'),str):kinds.add(t['type'])
    return kinds


def mounts(ship):
    """Tool mounts in a knowledge-base ship record, each with its module slots, in port order."""
    found=[]
    def walk(ports,prefix,depth):
        if depth>MAX_DEPTH or not isinstance(ports,list):return
        for port in ports[:256]:
            if not isinstance(port,dict) or not isinstance(port.get('name'),str):continue
            path=prefix+'/'+port['name'] if prefix else port['name']
            kinds=port_types(port);kind=next((k for k in TOOL_TYPES if k in kinds),None)
            if kind:
                slots=[]
                module=MODULE_TYPES.get(kind)
                for child in port.get('ports') or ():
                    if isinstance(child,dict) and module in port_types(child) and isinstance(child.get('name'),str):
                        eq=child.get('equipped_item');slots.append(Slot(child['name'],module,eq if isinstance(eq,dict) else None))
                eq=port.get('equipped_item');size=at_size(port)
                found.append(Mount(path,kind,size,eq if isinstance(eq,dict) and eq.get('type')==kind else None,tuple(slots[:8])))
                if len(found)>=16:return
                continue
            walk(port.get('ports'),path,depth+1)
    walk(ship.get('ports') if isinstance(ship,dict) else None,'',0)
    return found


def at_size(port):
    sizes=port.get('sizes') if isinstance(port.get('sizes'),dict) else {}
    value=sizes.get('max')
    return value if type(value) is int and 0<=value<=12 else None


class Catalog:
    """Knowledge-base item lookups by exact name, cached per type."""
    def __init__(self,kb):self.kb=kb;self.cache={}

    def items(self,kind):
        if kind not in self.cache:
            rows=[]
            if self.kb is not None:
                try:
                    with self.kb.connect() as db:
                        for (body,) in db.execute('SELECT body FROM records WHERE category=?',('items_'+kind,)):
                            try:row=json.loads(body)
                            except ValueError:continue
                            if isinstance(row,dict) and name_ok(row.get('name')):rows.append(row)
                except sqlite3.Error:rows=[]   # A missing or locked database only hides the stats.
            self.cache[kind]=rows
        return self.cache[kind]

    def find(self,kind,name):
        """The record with this exact name (case-insensitive) that carries data, else any record with the name."""
        if not name_ok(name):return None
        want=name.casefold();loose=None
        for row in self.items(kind):
            if row['name'].casefold()!=want:continue
            if part(kind,row) and part(kind,row).stats:return row
            loose=loose or row
        return loose

    def gadgets(self):
        """Mining gadgets in the knowledge base, by name, one per name (the record that carries modifiers wins)."""
        out={}
        for row in self.items(GADGET_TYPE):
            g=part(GADGET_TYPE,row)
            if g and (g.name.casefold() not in out or (g.modifiers and not out[g.name.casefold()].modifiers)):out[g.name.casefold()]=g
        return sorted(out.values(),key=lambda g:g.name.casefold())[:50]

    def choices(self,kind,size=None):
        names=sorted({r['name'] for r in self.items(kind) if size is None or r.get('size') in (None,size)},key=str.casefold)
        return names[:300]


@dataclass(frozen=True)
class Fitted:
    mount:Mount
    tool:Part|None
    modules:tuple       # Part or None per slot
    source:str          # game, yours or stock

    def combined(self,gadget=None):
        """Estimated totals: laser power times each module's power change; modifiers summed, with the placed gadget's
        for a mining laser. Not the game's exact rules."""
        out={'modifiers':dict(self.tool.modifiers) if self.tool else {}}
        if self.tool is None:return out
        power=self.tool.stats.get('power_max')
        extra=(gadget,) if gadget is not None and self.tool.kind=='WeaponMining' else ()
        for m in self.modules+extra:
            if m is None:continue
            for key,value in m.modifiers.items():out['modifiers'][key]=round(out['modifiers'].get(key,0)+value,2)
            if power is not None and m.stats.get('power_modifier'):power*=1+m.stats['power_modifier']
        if power is not None:out['power_max']=round(power)
        # Salvage modules are separate scraper modes you switch between, so they are shown one by one, never combined.
        return out


class Fits:
    """Your saved tool fits per ship class, in tool_fits.json: {class: {mount path: {"item": name, "modules": [name|null]}}}."""
    def __init__(self,path):self.path=path;self.data=self.load()

    def load(self):
        try:
            if os.path.getsize(self.path)>MAX_BYTES:return {}
            with open(self.path,encoding='utf-8') as f:raw=json.load(f)
        except (OSError,ValueError):return {}
        return clean(raw)

    def get(self,ship_class):return self.data.get(ship_class,{}) if isinstance(ship_class,str) else {}

    def set(self,ship_class,fit):
        if not isinstance(ship_class,str) or not re.fullmatch(r'[A-Za-z0-9_./-]{1,100}',ship_class):raise ValueError('Unknown ship class.')
        data=dict(self.data);fit=clean({ship_class:fit}).get(ship_class)
        if fit:data[ship_class]=fit
        else:data.pop(ship_class,None)
        if len(data)>MAX_FITS:raise ValueError('Too many saved fits.')
        text=json.dumps(data,indent=1,sort_keys=True)
        if len(text.encode())>MAX_BYTES:raise ValueError('Saved fits too large.')
        folder=os.path.dirname(self.path) or '.';os.makedirs(folder,exist_ok=True)
        fd,tmp=tempfile.mkstemp(dir=folder,prefix='.tool_fits.',suffix='.tmp')
        try:
            with os.fdopen(fd,'w',encoding='utf-8') as f:f.write(text)
            os.replace(tmp,self.path)
        except OSError:
            try:os.unlink(tmp)
            except OSError:pass
            raise
        self.data=data


def clean(raw):
    out={}
    if not isinstance(raw,dict):return out
    for ship,fit in list(raw.items())[:MAX_FITS]:
        if not isinstance(ship,str) or not re.fullmatch(r'[A-Za-z0-9_./-]{1,100}',ship) or not isinstance(fit,dict):continue
        mounts_out={}
        for path,entry in list(fit.items())[:16]:
            if not isinstance(path,str) or not re.fullmatch(r'[A-Za-z0-9_./-]{1,300}',path) or not isinstance(entry,dict):continue
            item=entry.get('item') if name_ok(entry.get('item')) else None
            mods=[m if name_ok(m) else None for m in (entry.get('modules') or [])[:8]] if isinstance(entry.get('modules'),list) else []
            if item or any(mods):mounts_out[path]=({'item':item} if item else {})|({'modules':mods} if mods else {})
        if mounts_out:out[ship]=mounts_out
    return out


def resolve(catalog,ship,saved=None,live_names=()):
    """Fitted tools for a knowledge-base ship record. live_names are weapon names the game reported this frame."""
    saved=saved or {};live=[n for n in live_names if name_ok(n)]
    result=[];used=set()
    for mount in mounts(ship):
        source='stock';record=mount.stock
        for i,name in enumerate(live):
            if i in used:continue
            found=catalog.find(mount.kind,name)
            if found is not None:record=found;source='game';used.add(i);break
        mine=saved.get(mount.path,{})
        if source!='game' and mine.get('item'):
            found=catalog.find(mount.kind,mine['item'])
            if found is not None:record=found;source='yours'
        if record is not None and source=='stock':   # Stock records inside the ship can be thin; prefer the item record.
            record=catalog.find(mount.kind,record.get('name')) or record
        tool=part(mount.kind,record) if record else None
        modules=[];picks=mine.get('modules') if isinstance(mine.get('modules'),list) else None
        for i,slot in enumerate(mount.slots):
            if picks is not None and i<len(picks):   # Your saved choice, including an emptied slot.
                rec=catalog.find(slot.kind,picks[i]) if picks[i] else None
                if source=='stock':source='yours'
            elif slot.stock is not None:rec=catalog.find(slot.kind,slot.stock.get('name')) or slot.stock
            else:rec=None
            modules.append(part(slot.kind,rec) if rec else None)
        result.append(Fitted(mount,tool,tuple(modules),source))
    return result


def beam_color(name):
    """A stable hue per tool name, so each laser or head has its own beam colour."""
    if not isinstance(name,str):return (255,196,107)
    h=sum((i+1)*ord(c) for i,c in enumerate(name))%360
    import colorsys
    r,g,b=colorsys.hsv_to_rgb(h/360,0.55,1.0)
    return (int(r*255),int(g*255),int(b*255))


def modifier_text(key,value):
    label=MODIFIER_LABEL.get(key,key.replace('_',' ').capitalize())
    return f'{label} {value:+g}%'


def gadget_text(gadget):
    """One line for a mining gadget, e.g. 'BoreMax: Instability -70%, Clustering +30%, Resistance +10%'."""
    mods=', '.join(modifier_text(k,v) for k,v in sorted(gadget.modifiers.items(),key=lambda kv:MODIFIER_LABEL.get(kv[0],kv[0])))
    return gadget.name+': '+(mods or 'no recorded modifiers')


def describe(fitted,gadget=None):
    """Plain text lines for the voice/chat answer and the tooltip."""
    lines=[]
    for f in fitted:
        name=f.tool.name if f.tool else 'unknown'
        lines.append(f'{f.mount.label}: {name} ({f.source})')
        for m in f.modules:lines.append('  module: '+(m.name if m else 'empty'))
    if gadget is not None:lines.append('Gadget on the rock: '+gadget_text(gadget))
    return lines
