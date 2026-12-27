"""Any saved figure of a ship or item, read like a spreadsheet cell (owner request 2026-12-23).

"what is the pitch rate of the Gladius", "stats on the FR-76 shield", "how much protection does the Morozov core give".
The thing named is the row, the figure asked about is the column. The answer is the number in the saved record: no
model, no network. A sentence that doesn't name exactly one saved thing, or a column its record has, is left to the
other advisors and the ordinary answer.
"""
from .superseded import CURRENT
import re

from . import ready_records
from .ship_catalog import number

MAX_TEXT=200
MAX_COLUMNS=400
VERSION=re.compile(r'\d+')
# Fields that are addresses, ids, shop rows or text rather than figures of the thing.
SKIP=re.compile(r'(?:^|\.)(?:uuid|id|slug|link|web_url|type_web_url|class_name|images|thumbnail_url|uex_prices|shops|description|game_description|'
                r'manufacturer_description|manufacturer|updated_at|version|tags|required_tags|entity_tags|port_tags|ports|related_items|variants|base_variant|'
                r'name|game_name|shipmatrix_name|chassis_id|pledge_url|skus|curated_data|interactions|event_tags|parts|damage_limits|relay_network|'
                r'blueprint|loaner|inner_ports|event_source|license_note)(?:\.|$)|_formatted$|_change$|uuid$|_url$')
# column -> (label, unit, paths tried in order). The names a player uses are in ASKED below.
SHIP={'pitch':('pitch',' deg/s',('agility.pitch',)),'yaw':('yaw',' deg/s',('agility.yaw',)),'roll':('roll',' deg/s',('agility.roll',)),
      'pitch boosted':('boosted pitch',' deg/s',('agility.pitch_boosted',)),'yaw boosted':('boosted yaw',' deg/s',('agility.yaw_boosted',)),
      'roll boosted':('boosted roll',' deg/s',('agility.roll_boosted',)),
      'scm':('SCM speed',' m/s',('speed.scm',)),'boost':('boost speed',' m/s',('speed.boost_forward',)),'top':('NAV top speed',' m/s',('speed.max',)),
      'shield':('shields',' HP',('shield_hp',)),'hull':('hull',' HP',('health',)),'armor':('armor health','',('armor.health',)),
      'cargo':('cargo',' SCU',('cargo_capacity',)),'ore':('ore hold',' SCU',('ore_capacity',)),'min crew':('minimum crew','',('crew.min',)),
      'max crew':('maximum crew','',('crew.max',)),'fuel':('hydrogen fuel','',('fuel.capacity',)),'quantum fuel':('quantum fuel','',('quantum.quantum_fuel_capacity',)),
      'quantum speed':('quantum speed',' Mm/s',('quantum.quantum_speed',)),'spool':('quantum spool time',' s',('quantum.quantum_spool_time',)),
      'quantum range':('quantum range',' Gm',('quantum.quantum_range',)),'pilot dps':('pilot damage per second','',('weaponry.pilot_dps',)),
      'sustained':('pilot sustained damage per second','',('weaponry.pilot_sustained_dps',)),'missiles':('missiles carried','',('weaponry.missiles.count',)),
      'missile damage':('total missile damage','',('weaponry.total_missile_damage',)),'mass':('mass',' kg',('mass_total','mass'))}
ITEM={'health':('health',' HP',('durability.health',)),'mass':('mass',' kg',('mass',)),
      'damage per shot':('damage per shot','',('vehicle_weapon.damage_per_shot','personal_weapon.damage_per_shot','missile.damage_total')),
      'dps':('damage per second','',('vehicle_weapon.damage.burst','personal_weapon.damage.dps_total')),
      'sustained':('sustained damage per second','',('vehicle_weapon.damage.sustained_60s',)),
      'fire rate':('fire rate',' rounds a minute',('vehicle_weapon.rpm','personal_weapon.rpm')),
      'range':('range',' m',('vehicle_weapon.range','personal_weapon.range','missile.flight.range')),
      'magazine':('magazine',' rounds',('personal_weapon.magazine_size',)),'ammo speed':('round speed',' m/s',('vehicle_weapon.ammunition.speed','ammunition.speed')),
      'shield':('shield strength',' HP',('shield.max_health',)),'regen':('shield recharge',' HP/s',('shield.regen_rate',)),
      'delay damaged':('recharge delay after damage',' s',('shield.regen_delay.damage',)),'delay down':('recharge delay when down',' s',('shield.regen_delay.downed',)),
      'power':('power segments made','',('power_plant.power_segment_generation','power_plant.power_output')),
      'cooling':('cooling segments made','',('cooler.coolant_segment_generation','cooler.cooling_rate')),
      'quantum speed':('quantum speed',' Mm/s',('quantum_drive.standard_jump.drive_speed',)),'spool':('spool time',' s',('quantum_drive.standard_jump.spool_up_time',)),
      'cooldown':('cooldown',' s',('quantum_drive.standard_jump.cooldown_time','radar.cooldown')),'fuel use':('quantum fuel use','',('quantum_drive.quantum_fuel_requirement',)),
      'lock time':('lock time',' s',('missile.lock_time',)),'lock range':('lock range',' m',('missile.lock_range_max',)),'missile speed':('speed',' m/s',('missile.speed',)),
      'min power':('minimum laser power','',('mining_laser.laser_power.min',)),'max power':('maximum laser power','',('mining_laser.laser_power.max',)),
      'slots':('module slots','',('mining_laser.module_slots',)),
      'physical':('physical damage blocked','%',('suit_armor.damage_resistance.physical.multiplier',)),
      'energy':('energy damage blocked','%',('suit_armor.damage_resistance.energy.multiplier',)),
      'stun':('stun blocked','%',('suit_armor.damage_resistance.stun.multiplier',)),
      'coldest':('lowest temperature',' C',('temperature_resistance.min',)),'hottest':('highest temperature',' C',('temperature_resistance.max',)),
      'radiation':('radiation capacity','',('radiation_resistance.maximum_radiation_capacity',))}
# Stored in bigger units than players speak in.
SCALE={'quantum.quantum_speed':1e-6,'quantum_drive.standard_jump.drive_speed':1e-6,'quantum.quantum_range':1e-9}
# what the player says -> columns (ship first, then item); the longest wording that matches wins
ASKED={'turn rate':('pitch','yaw','roll'),'turning':('pitch','yaw','roll'),'turn':('pitch','yaw','roll'),'agility':('pitch','yaw','roll'),
       'maneuverability':('pitch','yaw','roll'),'handling':('pitch','yaw','roll'),'pitch':('pitch',),'yaw':('yaw',),'roll':('roll',),
       'boosted turn rate':('pitch boosted','yaw boosted','roll boosted'),'speed':('scm','boost','top','quantum speed','missile speed','ammo speed'),
       'top speed':('top','missile speed'),'scm':('scm',),'scm speed':('scm',),'boost':('boost',),'boost speed':('boost',),
       'shield':('shield',),'shields':('shield',),'shield health':('shield',),'shield hp':('shield',),'shield strength':('shield',),
       'recharge':('regen','delay damaged','delay down'),'regen':('regen','delay damaged','delay down'),'recharge rate':('regen',),
       'hull':('hull',),'hull health':('hull',),'health':('hull','health'),'hp':('hull','shield','health'),'armor':('armor','physical','energy','stun'),
       'protection':('armor','physical','energy','stun'),'damage reduction':('physical','energy','stun'),
       'cargo':('cargo',),'cargo capacity':('cargo',),'cargo space':('cargo',),'scu':('cargo',),'ore':('ore',),'crew':('min crew','max crew'),
       'fuel':('fuel','quantum fuel','fuel use'),'quantum':('quantum speed','spool','quantum range','quantum fuel','cooldown','fuel use'),
       'quantum speed':('quantum speed',),'quantum range':('quantum range',),'spool':('spool',),'spool time':('spool',),'cooldown':('cooldown',),
       'damage':('pilot dps','damage per shot','dps','sustained','missile damage'),'dps':('pilot dps','sustained','dps'),
       'damage per second':('pilot dps','sustained','dps'),'damage per shot':('damage per shot',),'sustained damage':('sustained',),
       'firepower':('pilot dps','sustained','missile damage'),'missiles':('missiles','missile damage'),'missile damage':('missile damage','damage per shot'),
       'fire rate':('fire rate',),'rate of fire':('fire rate',),'rpm':('fire rate',),'range':('range','quantum range','lock range'),
       'magazine':('magazine',),'magazine size':('magazine',),'mass':('mass',),'weight':('mass',),
       'power':('power','min power','max power'),'power output':('power',),'cooling':('cooling',),'lock time':('lock time',),'lock range':('lock range',),
       'mining power':('min power','max power'),'module slots':('slots',),'slots':('slots',),
       'temperature':('coldest','hottest'),'temperature rating':('coldest','hottest'),'radiation':('radiation',),'radiation protection':('radiation',)}
# a word after the name that says which shelf it is on
KINDS={'shield':('items_Shield',),'shield generator':('items_Shield',),'quantum drive':('items_QuantumDrive',),'drive':('items_QuantumDrive',),
       'power plant':('items_PowerPlant',),'cooler':('items_Cooler',),'radar':('items_Radar',),'missile':('items_Missile',),'torpedo':('items_Missile',),
       'mining laser':('items_WeaponMining',),'laser':('items_WeaponMining','items_WeaponGun'),'gun':('items_WeaponGun','items_WeaponPersonal'),
       'repeater':('items_WeaponGun',),'cannon':('items_WeaponGun',),'gatling':('items_WeaponGun',),'rifle':('items_WeaponPersonal',),
       'pistol':('items_WeaponPersonal',),'smg':('items_WeaponPersonal',),'shotgun':('items_WeaponPersonal',),
       'core':('items_Char_Armor_Torso',),'torso':('items_Char_Armor_Torso',),'helmet':('items_Char_Armor_Helmet',),'arms':('items_Char_Armor_Arms',),
       'legs':('items_Char_Armor_Legs',),'undersuit':('items_Char_Armor_Undersuit',),'backpack':('items_Char_Armor_Backpack',)}

_F=r"(?P<f>[a-z][a-z /-]{1,40}?)"
_X=r"(?:the |a |an |my )?(?P<x>[\w'\"][\w' .\"/&()-]{0,70}?)"
_EACH=r"(?:what (?:is|are) |tell me |show me |give me |list |read me |whats )?"
FORMS=tuple(re.compile(p) for p in (
    _EACH+r"(?P<all>all (?:of )?(?:the )?|(?:the )?full |every |the )?(?:stats?|statistics|specs?|specifications|numbers|figures|details) (?:of|for|on|about) "+_X,
    _EACH+r"(?P<all>all (?:of )?|every )?(?:the )?"+_X+r"(?:'s)? (?P<all2>full )?(?:stats|specs|specifications)",
    _EACH+r"(?:the )?"+_F+r" (?:of|for|on) "+_X,
    r"(?:what is |what are |whats )?(?:the )?"+_X+r"(?:'s)? (?P<f>(?:pitch|yaw|roll|turn|scm|top|boost|quantum|fire|shield|hull|cargo|magazine|power|lock|spool)(?: [a-z]{2,10}){0,2}|armor|shields|cargo|crew|mass|range|dps|damage)(?: rate| value)?",
    r"how much "+_F+r" (?:does|do|can|will) "+_X+r"(?: (?:have|carry|give|hold|do|deal|put out|make|take))?",
    r"how much (?:can|does) "+_X+r" (?P<f>carry|hold)",
    r"how many (?P<f>scu|missiles|crew) (?:does|do|can) "+_X+r" (?:have|carry|hold|take|need)",
    r"how (?:fast|quick) (?:does|can|is) "+_X+r"(?: (?:go|fly|travel))?(?P<f>)",
    r"how fast (?:does|can) "+_X+r" (?P<f>(?:pitch|yaw|roll|turn)(?:(?:,| and|, and) (?:pitch|yaw|roll|turn))*)",
    r"how long does "+_X+r" take to (?P<f>spool)(?: up)?",
))


def clean(text):
    t=re.sub(r'\s+',' ',text.casefold().replace('\u2019',"'").strip())
    t=re.sub(r"\b(what|how)'s\b",r'\1 is',t)
    return re.sub(r'^(?:(?:hey |ok |okay |and |so )?(?:nexus|copilot|co-pilot)[, ]+)?(?:please |can you |could you )*','',t,count=1).rstrip('?.! ')


def squash(value):return re.sub(r'[^0-9a-z]','',value.casefold())
def tokens(value):return [w for w in re.split(r'[^0-9a-z]+',value.casefold()) if w]
def patch(value):return [int(p) for p in VERSION.findall(value if isinstance(value,str) else '')[:6]]


def parse(text):
    """[(column words or None for the whole row, the name said, wants every column)] in the order to try. Pure."""
    if not isinstance(text,str) or not 3<=len(text.strip())<=MAX_TEXT:return []
    t=clean(text);found=[]
    if t.startswith('/'):return []
    for form in FORMS:
        m=form.fullmatch(t)
        if not m:continue
        got=m.groupdict();field=got.get('f')
        if field is not None:
            if field in ('carry','hold'):field='cargo'
            field=re.sub(r'\b(?:rate of the|rating|value)$','',field).strip()
            if field=='' :field='speed'
            elif re.fullmatch(r'(?:pitch|yaw|roll|turn)(?:(?:,| and|, and) (?:pitch|yaw|roll|turn))*',field):field=' and '.join(re.findall(r'pitch|yaw|roll|turn',field))
            else:field=re.sub(r'^(?:max(?:imum)? |the )','',field);field=re.sub(r'(?<!fire) rate$','',field) if field not in ASKED else field
        found.append((field,got['x'].strip(' "\''),bool((got.get('all') or '').strip() not in ('','the') or got.get('all2'))))
    return found


def best(rows):
    """The newest record; a loaded stats file sits beside the Wiki's older one."""
    return max(rows,key=lambda r:patch(r.get('version')))


def plainest(names):
    """The one name all others only add words to (a paint or edition), else None."""
    if not names:return None
    short=min(names,key=len)
    return short if all(set(tokens(short))<=set(tokens(n)) for n in names) else None


def ship(db,said):
    from .ship_aliases import family,resolve
    try:name=resolve(db,said)
    except ValueError:name=None      # two marks of one ship, or two makers: ask which, below
    rows=list(ready_records.rows(db,'ships'))
    if name is None and (kin:=family([r.get('name') for r in rows],said)):return kin
    if name is None:      # "C2 Hercules" for the Crusader C2 Hercules Starlifter: the words said, in order, in one name only
        words=tokens(said)
        if len(words)<2:return None
        named=sorted({r['name'] for r in rows if isinstance(r.get('name'),str) and ' '+' '.join(words)+' ' in ' '+' '.join(tokens(r['name']))+' '},key=len)
        name=plainest(named)
        if name is None:return named      # several different ships: the caller asks which
    rows=[r for r in rows if r.get('name')==name]
    return best(rows) if rows else None


def item(db,said):
    """(record, []) for one item, (None, names) when several fit a name with its kind, else (None, [])."""
    words=tokens(said);kinds=()
    for size in (2,1):
        tail=' '.join(words[-size:])
        if len(words)>size and tail in KINDS:kinds=KINDS[tail];words=words[:-size];break
    want=''.join(words)
    if len(want)<2:return None,[]
    where="category GLOB 'items_*'" if not kinds else 'category IN (%s)'%','.join('?'*len(kinds))
    longest=max(words,key=len)
    names={}
    for name,category in db.execute(f'SELECT name,category FROM records WHERE {where} AND lower(name) LIKE ? AND {CURRENT} LIMIT 4000',(*kinds,'%'+longest+'%')):
        if isinstance(name,str):names.setdefault(name,category)
    whole=squash(said)
    fit=[n for n in names if squash(n) in (want,whole)]
    if not fit:      # "Morozov core", "Omnisky III": the words said open the name or, with its kind, are all in it
        shelf={w for k,v in KINDS.items() if v==kinds for w in k.split()}
        fit=[n for n in names if squash(''.join(w for w in tokens(n) if w not in shelf))==want] if kinds else []
        fit=fit or [n for n in names if (set(words)<=set(tokens(n)) if kinds else len(words)>1 and tokens(n)[:len(words)]==words)]
    if not fit:return None,[]
    if len(fit)>1 and plainest(fit):fit=[plainest(fit)]
    if len(fit)>1:return None,sorted(fit,key=lambda n:(len(n),n)) if kinds else []
    category=names[fit[0]]
    rows=[r for r in ready_records.rows(db,category) if r.get('name')==fit[0]]
    return (best(rows),[]) if rows else (None,[])


def at(row,path):
    for name in path.split('.'):row=row.get(name) if isinstance(row,dict) else None
    return row


def show(value,unit=''):
    n=number(value)
    if n is None:return None
    text=f'{n:,.0f}' if abs(n)>=100 or n==int(n) else f'{n:,.3f}'.rstrip('0').rstrip('.')
    return text+unit


def cell(row,spec):
    """'label value' for one curated column, or None when the record doesn't have it."""
    label,unit,paths=spec
    for path in paths:
        value=number(at(row,path))
        if value is None:continue
        if not value and (path=='health' or 'damage' in label):continue
        if unit=='%':value=round((1-value)*100,1)
        elif path in SCALE:value=value*SCALE[path]
        if value>=1e30:return f'{label} unlimited'
        return f'{label} {show(value,unit)}'
    if paths==('health',):      # a loaded stats file has no hull health (stats_file.py)
        from .ship_pick import hull_of
        hull,old=hull_of(row)
        if hull:return f'hull {show(hull)} HP (figure from {old})' if old else f'hull {show(hull)} HP'
    return None


def columns(row,prefix=''):
    """Every stored figure of a record as (column name, text): the whole spreadsheet row."""
    out=[]
    for key,value in row.items():
        path=prefix+str(key)
        if SKIP.search(path) or path=='older':continue
        label=path.replace('.',' ').replace('_',' ')[:80]
        if isinstance(value,dict):out+=columns(value,path+'.')
        elif isinstance(value,list):
            for entry in value[:40]:      # "name: value" rows such as the game's own stat lines and laser modifiers
                if isinstance(entry,dict) and 'value' in entry:
                    name=entry.get('display_name') or entry.get('name')
                    if isinstance(name,str):out.append((name[:60],str(entry['value'])[:60]))
        elif isinstance(value,bool):out.append((label,'yes' if value else 'no'))
        elif number(value) is not None:out.append((label,'unlimited' if number(value)>=1e30 else show(value)))
        elif isinstance(value,str) and value.strip() and len(value)<=60:out.append((label,value.strip()))
    return out[:MAX_COLUMNS]


def version_note(row):
    version=str(row.get('version') or '').split('-')[0][:20]
    return f' (game version {version})' if version else ''


def answer(row,is_ship,field,every,*,spoken=False):
    table=SHIP if is_ship else ITEM;name=str(row.get('name'))[:100]
    if field is None:
        cells=[c for c in (cell(row,spec) for spec in table.values()) if c]
        if every and not spoken:
            full=columns(row)
            if full:return f'{name}{version_note(row)}, every saved figure:\n'+'\n'.join(f'- {k}: {v}' for k,v in full)
        if not cells:cells=[f'{k} {v}' for k,v in columns(row)[:20]]
        if not cells:return None      # nothing to read out: leave it to the other advisors
        if spoken:return f'{name}: '+', '.join(cells[:6])+'.'
        return f'{name}{version_note(row)}: '+', '.join(cells)+'.\nSay "all stats for the '+name+'" for every saved figure.'
    parts=[p for p in field.split(' and ')]
    keys=[];
    for part in parts:keys+=[k for k in ASKED.get(part,()) if k in table and k not in keys]
    cells=[c for c in (cell(row,table[k]) for k in keys) if c]
    if not cells and not keys:      # any other column, by the words of its own name; a named figure that isn't there stays unknown
        wanted=set(tokens(field))
        cells=[f'{k} {v}' for k,v in columns(row) if wanted and wanted<=set(tokens(k))][:8]
    if cells:return f'{name}: '+', '.join(cells)+version_note(row)+'.'
    return f'My records give no {field} figure for the {name}.' if field in ASKED else None


def reply(kb,question,*,spoken=False):
    """The saved figure asked for, or None when this isn't such a question."""
    asked=parse(question)
    if not asked:return None
    with kb.connect() as db:
        for field,said,every in asked:
            row=ship(db,said)
            if isinstance(row,list):
                if row and (field is None or field in ASKED):return 'Which one: '+', '.join(row[:8])+'?'
                if row:continue
                row=None
            if row is not None:
                text=answer(row,True,field,every,spoken=spoken)
            else:
                row,several=item(db,said)
                if row is None:
                    if several and (field is None or field in ASKED):return 'Which one: '+', '.join(several[:8])+'?'
                    continue
                text=answer(row,False,field,every,spoken=spoken)
            if text:return text
    return None
