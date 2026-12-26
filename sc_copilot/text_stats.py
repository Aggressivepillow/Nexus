"""Extra facts for the StarStrings text pack: damage, shield, power, speed and other figures in the game's own item and ship
descriptions, what an item is crafted from, and how many blueprints use a material.

The figures come from the player's saved knowledge records (Star Citizen Wiki), which carry the game's class name. That name is also in
the text file's keys (item_DescBEHR_LaserCannon_S3), so nothing is matched by a guess. A block names the game version its figures are from,
because the records can be older than the game. Ship parts that StarStrings leaves without a "Mil/1/A" label get one in the same form.
Pure text work on the bytes about to be installed: no network, and only the lines of known items change.
"""
import json
import math
import re
from collections import Counter

from . import text_fill
from .starstrings import load_state

CATEGORIES=('ships','items_WeaponGun','items_WeaponPersonal','items_Missile','items_Shield','items_PowerPlant','items_Cooler','items_QuantumDrive','items_Radar','items_FPS_Consumable')
PARTS=frozenset(('items_Shield','items_PowerPlant','items_Cooler','items_QuantumDrive','items_Radar'))
CLASSES={'military':'Mil','civilian':'Civ','competition':'Cmp','industrial':'Ind','stealth':'Sth'}
CLASS=re.compile(r'[A-Za-z0-9_-]{3,100}\Z')
HEADER=re.compile(r'[^:]{2,40}: ?\S')
LABEL=re.compile(r'\w{3}/\d+/\w ')
RATE=re.compile(r'Rate Of Fire: ?((?:(?!\\n).)*)',re.I)
TAGS=re.compile(r'</?EM\d>')
MATERIAL='items_commodities_'
MATERIAL_TEXT=re.compile(r'(items_commodities_.+?)(?:_ore|_raw)?_?desc\Z')
MAX_ROWS=20000


def number(value):
    return value if type(value) in (int,float) and math.isfinite(value) and value>0 else None


def at(row,path):
    for part in path.split('.'):
        row=row.get(part) if isinstance(row,dict) else None
    return row


def figure(row,path,unit='',scale=1):
    value=number(at(row,path))
    if value is None:return None
    value*=scale
    return f'{value:,.0f}{unit}' if value>=100 else f'{value:,.1f}'.removesuffix('.0')+unit


def patch(version):
    return [int(p) for p in re.findall(r'\d+',version if isinstance(version,str) else '')[:6]]


def _lines(pairs):return [f'{name}: {value}' for name,value in pairs if value]


def facts(category,row,text=''):
    """The lines to add for one record. `text` is the game's own description: a figure that disagrees with it is left out."""
    f=lambda path,unit='',scale=1:figure(row,path,unit,scale)
    if category=='ships':
        scm,top,least,most=f('speed.scm'),f('speed.max'),f('crew.min'),f('crew.max')
        return _lines((('Shield',f('shield_hp',' HP')),('Hull',f('health',' HP')),('Speed',scm and top and f'{scm} m/s in combat, {top} m/s top'),
                       ('Cargo',f('cargo_capacity',' SCU')),('Crew',most and (most if least in (None,most) else f'{least} to {most}'))))
    if category=='items_WeaponGun':
        return _lines((('Damage per second',_gun_dps(row)),('Damage per shot',f('vehicle_weapon.damage_per_shot')),
                       ('Rate of fire',f('vehicle_weapon.rpm',' rpm')),('Range',f('vehicle_weapon.range',' m')),('Ammo',f('vehicle_weapon.capacity'))))
    if category=='items_WeaponPersonal':
        rate=RATE.search(text);own=number(at(row,'personal_weapon.rpm'))
        agrees=not rate or own is not None and any(abs(own-int(n))<=1 for n in re.findall(r'\d+',rate[1].replace(',','')))
        rounds=number(at(row,'personal_weapon.magazine_size')) or 0
        return _lines((('Damage per shot',f('personal_weapon.damage.alpha_total')),('Damage per second',f('personal_weapon.damage.dps_total') if agrees and rounds>1 else None)))
    if category=='items_Missile':
        return _lines((('Damage',f('missile.damage_total')),('Speed',f('missile.speed',' m/s')),('Lock time',f('missile.lock_time',' s')),
                       ('Lock range',f('missile.lock_range_max',' km',.001))))
    if category=='items_Shield':
        return _lines((('Shield',f('shield.max_health',' HP')),('Recharge',f('shield.regen_rate',' HP/s')),('Wait after a hit',f('shield.regen_delay.damage',' s'))))
    if category=='items_PowerPlant':return _lines((('Power',f('power_plant.power_segment_generation',' segments')),))
    if category=='items_Cooler':return _lines((('Cooling',f('cooler.coolant_segment_generation',' segments')),))
    if category=='items_QuantumDrive':
        return _lines((('Quantum speed',f('quantum_drive.standard_jump.drive_speed',' km/s',.001)),('Spool time',f('quantum_drive.standard_jump.spool_up_time',' s')),
                       ('Cooldown',f('quantum_drive.standard_jump.cooldown_time',' s'))))
    if category=='items_Radar':
        near,far=f('radar.aim_assist.distance_min_assignment'),f('radar.aim_assist.distance_max_assignment')
        return _lines((('Aim assist',near and far and f'{near} to {far} m'),))
    if category=='items_FPS_Consumable':return _lines((('Blood drug level',f('medical.nutrition.blood_drug_level')),))
    return []


def _gun_dps(row):
    modes=at(row,'vehicle_weapon.modes')
    best=[v for m in modes if isinstance(m,dict) and (v:=number(m.get('damage_per_second')))] if isinstance(modes,list) else []
    return figure({'v':max(best)},'v') if best else figure(row,'vehicle_weapon.damage.burst')   # a stats file states one mode only


def newest(kb):
    """{class name: (category, record)} with the newest saved version of each."""
    found={}
    with kb.connect() as db:
        for category in CATEGORIES:
            for (body,) in db.execute('SELECT body FROM records WHERE category=? LIMIT ?',(category,MAX_ROWS)):
                try:row=json.loads(body)
                except ValueError:continue
                name=row.get('class_name') if isinstance(row,dict) else None
                if not isinstance(name,str) or not CLASS.match(name):continue
                key=name.casefold();old=found.get(key)
                if old is None or patch(row.get('version'))>patch(old[1].get('version')):found[key]=(category,row)
    return found


def ingredient(entry):
    title=entry.get('name') if isinstance(entry,dict) else None
    if not isinstance(title,str) or not 0<len(title)<=60 or not title.isprintable() or '\\' in title:return None
    scu,count=number(entry.get('quantity_scu')),number(entry.get('quantity'))
    if scu:return title,f'{scu:g} SCU {title}'
    return (title,f'{count:g} {title}') if count else None


def recipes(kb):
    """({item class: "0.36 SCU Agricium, 7 Hadanite"}, {material: Counter of what kinds of things it is used for}, version), newest version only."""
    rows=[]
    with kb.connect() as db:
        for (body,) in db.execute("SELECT body FROM records WHERE category='blueprints_index' LIMIT ?",(MAX_ROWS,)):
            try:row=json.loads(body)
            except ValueError:continue
            if isinstance(row,dict) and patch(row.get('version')):rows.append(row)
    latest=max((patch(r['version']) for r in rows),default=[]);made={};uses={}
    for row in rows:
        output=row.get('output');parts=row.get('ingredients')
        if patch(row['version'])!=latest or not isinstance(output,dict) or not isinstance(parts,list) or not parts:continue
        parts=[ingredient(p) for p in parts[:20]]
        if None in parts:continue
        kind=output.get('type_label');kind=re.sub(r' \(Armor\)\Z','',kind) if isinstance(kind,str) else ''
        kind='armor' if kind!=output.get('type_label') else kind.lower().replace('fps','personal').replace('weapon gun','ship gun')
        for title in {p[0] for p in parts}:uses.setdefault(title.casefold(),Counter())[kind if re.fullmatch('[a-z ]{3,30}',kind) else 'other']+=1
        if isinstance(output.get('class'),str) and CLASS.match(output['class']):made.setdefault(output['class'].casefold(),set()).add(', '.join(p[1] for p in parts))
    return {k:next(iter(v)) for k,v in made.items() if len(v)==1},uses,'.'.join(map(str,latest[:3]))   # two different recipes: neither is shown


def used_for(counter):
    top=', '.join(f'{kind} {n}' for kind,n in sorted(counter.items(),key=lambda e:(-e[1],e[0]))[:4])
    return f'Used in {counter.total()} blueprints: {top}' if counter.total()>1 else f'Used in 1 blueprint: {top.rsplit(" ",1)[0]}'


def described(text,lines,version,title='Stats'):
    """The description with a block of figures behind its first paragraph of "Name: value" lines, or in front when it has none."""
    block='\\n'.join([f'{title} ({version}):' if version else title+':',*lines])
    head,gap,rest=text.partition('\\n\\n')
    if all(HEADER.match(line) for line in head.split('\\n')):return head+'\\n\\n'+block+(gap+rest if rest else '')
    return block+'\\n\\n'+text if text else block


def label(row):
    kind=CLASSES.get(str(row.get('class') or '').casefold());size,grade=row.get('size'),row.get('grade')
    if not kind or type(size) is not int or not 0<=size<=12 or not isinstance(grade,str) or not re.fullmatch('[A-D]',grade):return ''
    return f'{kind}/{size}/{grade} '


def _names(key):
    """Class names a text key may stand for: some keys have an extra underscore, some lack the _SCItem ending."""
    base=key[1:] if key.startswith('_') else key
    return (base,base+'_scitem') if not base.endswith('_scitem') else (base,base[:-7])


def add(data,kb):
    """(the text file with the extra facts, a line for the player). Unknown lines and the file's shape stay as they are."""
    known=newest(kb);made,uses,crafting=recipes(kb)
    if not known and not made:return data,'No extra facts added: Nexus has no saved ship and item records yet. Download knowledge, then install again.'
    rows=[line.removesuffix('\r').partition('=') for line in data.decode('utf-8-sig').split('\n')]
    ends=['\r' if line.endswith('\r') else '' for line in data.decode('utf-8-sig').split('\n')]
    materials={key.split(',')[0].casefold():plain for key,_,text in rows if key.casefold().startswith(MATERIAL) and (plain:=TAGS.sub('',text).strip().casefold()) in uses}
    out=[];done=Counter();versions=set()
    for (key,mark,text),ending in zip(rows,ends):
        name=key.split(',')[0].casefold();kind=next((k for k in ('item_desc','item_name','vehicle_desc') if name.startswith(k)),None)
        if mark and kind=='item_name':
            category,row=next((known[n] for n in _names(name[len(kind):]) if n in known),(None,None))
            if category in PARTS and text and not LABEL.match(text) and (tag:=label(row)):text=tag+text;done['labels']+=1
        elif mark and kind:
            category,row=next((known[n] for n in _names(name[len(kind):]) if n in known),(None,None))
            lines=facts(category,row,text) if category and (category=='ships')==(kind=='vehicle_desc') else []
            recipe=next((made[n] for n in _names(name[len(kind):]) if n in made),None) if kind=='item_desc' else None
            if recipe:text=described(text,['Crafted from: '+recipe],crafting,'Crafting');done['recipes']+=1
            if lines:
                version='.'.join(map(str,patch(row.get('version'))[:3]));versions.add(version)
                text=described(text,lines,version);done['stats']+=1
        elif mark and text and (hit:=MATERIAL_TEXT.match(name)) and hit[1] in materials:
            text=described(text,[used_for(uses[materials[hit[1]]])],crafting,'Crafting');done['materials']+=1
        out.append(key+mark+text+ending)
    bom=b'\xef\xbb\xbf' if data.startswith(b'\xef\xbb\xbf') else b''
    oldest,latest=min(versions|{crafting}-{''},key=patch,default=''),max(versions|{crafting},key=patch,default='')
    return bom+'\n'.join(out).encode('utf-8'),(f'Nexus added stats to {done["stats"]:,} descriptions, recipes to {done["recipes"]:,} items, uses to {done["materials"]} materials '
        f'and labels to {done["labels"]} more ship parts. The figures are from game version {latest if latest==oldest else oldest+" to "+latest}.')


def chosen(data_dir,kb,op=None):
    """What install_latest runs on the downloaded pack, or None when the player turned the extra facts off (on by default).
    Nexus's own facts first, from the saved records; then the labels the other packs have for names that are still bare."""
    if kb is None or not load_state(data_dir).get('add_stats',True):return None
    def extras(data):
        data,note=add(data,kb)
        data,more=text_fill.add(data,op)
        return data,note+'\n'+more
    return extras
