"""Best ship part in plain words: "best quantum drive", "best size 3 gun", "best shield for my Cutlass Black".

Answered from the saved item records without the model, so the names and numbers are the records'. A named ship (or
"my ship" with a saved one) gives the size of its slots and the part fitted from the factory. Before this, "best quantum
drive" gave the model a lore article and "/rank" read web addresses aloud (answer check 2026-12-21). Read-only.
"""
import re
from . import ready_records
from .gameplay import at
from .item_value import money,quotes,source_line,where
from .ship_catalog import number
from .voice_request import folded

LIMIT=3
# kind -> (words, item category, record path, unit text, what it is ranked by)
PARTS=(('quantum drive',r'(?:quantum|qt|q) ?drives?','QuantumDrive',('quantum_drive','standard_jump','drive_speed'),lambda v:f'{v/1e6:,.0f} Mm/s','travel speed'),
       ('shield',r'shields?(?: generators?)?','Shield',('shield','max_health'),lambda v:f'{v:,.0f} HP','shield health'),
       ('power plant',r'(?:power ?plants?|reactors?|generators?)','PowerPlant',('power_plant','power_segment_generation'),lambda v:f'{v:g} power segments','power output'),
       ('cooler',r'coolers?','Cooler',('cooler','coolant_segment_generation'),lambda v:f'{v:g} coolant segments','cooling output'),
       ('mining laser',r'mining (?:lasers?|heads?)','WeaponMining',('mining_laser','laser_power','maximum'),lambda v:f'{v:,.0f} laser power','laser power'),
       ('ship gun',r'(?:(?:ship|pilot) )?(?:guns?|weapons?|cannons?|repeaters?|gatlings?)','WeaponGun',('vehicle_weapon','damage','sustained_60s'),lambda v:f'{v:,.0f} damage per second','sustained damage'))
BEST=r'(?:best|strongest|fastest|highest|top|good|better|recommended)'
SIZE=re.compile(r'\b(?:size|s) ?([1-9]|10|one|two|three|four|five|six)\b')
NUMBERS={'one':1,'two':2,'three':3,'four':4,'five':5,'six':6}
FPS=re.compile(r'\b(?:fps|personal|hand|pistols?|rifles?|smgs?|shotguns?|snipers?|lmgs?|armou?r|scopes?|racks?|lockers?|missiles?|against|fight(?:ing|s)?|missions?|route|regen\w*|stealth)\b')
KIND_WORDS=(('cannon',re.compile(r'\bcannons?\b')),('repeater',re.compile(r'\brepeaters?\b')),('gatling',re.compile(r'\bgatlings?\b')))


def parse(text):
    """{'part': index in PARTS, 'size': int|None, 'mine': bool, 'gun': word|None} for a best-part question, else None. Pure."""
    t,_=folded(text)
    if not t or len(t)>160 or t.startswith('/') or FPS.search(t):return None
    size=SIZE.search(t);number_=int(size[1]) if size and size[1].isdigit() else NUMBERS[size[1]] if size else None
    plain=' '.join(SIZE.sub(' ',t).split())
    mine=bool(re.search(r'\bmy (?:ship|fighter|vehicle)\b',t))
    for i,(name,words,*_) in enumerate(PARTS):
        found=re.search(r'\b'+BEST+r' (?:(?!ship\b|fighter\b|for\b)[\w-]+ ){0,2}?'+words+r'\b(?! (?:mission|contract|ship|for (?:a |the )?(?:pistol|rifle)))',plain) \
            or re.search(r'\b(?:what|which) '+words+r' (?:should|do|would|can) (?:i|you)\b',plain) \
            or re.search(r'\b(?:what|which) '+words+r' (?:is|are) (?:the )?'+BEST+r'\b',plain)
        if not found:continue
        # "best gun" alone is about the gun in the player's hands (gun_ask); a size or a ship makes it a ship gun.
        gun=next((w for w,p in KIND_WORDS if p.search(plain)),None)
        return {'part':i,'size':number_,'mine':mine,'gun':gun,'loose':name=='ship gun' and number_ is None and not mine and not re.search(r'\b(?:ship|pilot) (?:gun|weapon)',plain)}
    return None


def slots(ship,category):
    """{size: (count, factory part name or None)} for the ship's player-changeable slots of one kind."""
    from .planning import ports
    from .ship_ports import kinds
    out={}
    for port in ports(ship):
        if category not in kinds(port) or port.get('editable') is not True:continue
        high=number(at(port,'sizes','max'))
        # A gimbal mount and the gun slot inside it are one gun position.
        if category=='WeaponGun' and 'Turret' in kinds(port):
            inner=[p for p in port.get('ports') or [] if isinstance(p,dict) and 'WeaponGun' in kinds(p)]
            if inner:continue
        if not high:continue
        item=port.get('equipped_item');name=item.get('name') if isinstance(item,dict) and item.get('type')==category else None
        count,old=out.get(int(high),(0,None));out[int(high)]=(count+1,old or name)
    return out


def ranked(kb,part,size,gun=None):
    """[(value, record)] best first: newest patch only, no ship-only parts, one entry per name."""
    from .ship_pick import patch
    _,_,category,path,_,_=PARTS[part];rows=[]
    with kb.connect() as db:
        for row in ready_records.rows(db,'items_'+category,5000):
            if not isinstance(row.get('name'),str) or set(row.get('required_tags') or ())-{'miningMount'}:continue   # tied to one ship
            value=number(at(row,*path));here=number(row.get('size'))
            if not value or not here or size is not None and here!=size:continue
            if category=='WeaponGun' and (re.search(r'\b(?:tractor|mining|salvage)\b',row['name'],re.I) or gun and gun not in str(at(row,'vehicle_weapon','type')).casefold()):continue
            rows.append((value,row))
    if not rows:return []
    newest=max((patch(r.get('version')) for _,r in rows));out={}
    for value,row in sorted(rows,key=lambda v:(-v[0],v[1]['name'])):
        if patch(row.get('version'))==newest:out.setdefault(row['name'],(value,row))
    return list(out.values())


def line(part,value,row):
    unit=PARTS[part][4];bits=[unit(value)]
    if row.get('grade') and row.get('class'):bits.append(f'grade {row["grade"]} {str(row["class"]).lower()}'[:40])
    if PARTS[part][2]=='WeaponGun' and isinstance(at(row,'vehicle_weapon','type'),str):bits.append(at(row,'vehicle_weapon','type')[:40].lower())
    if 'Not verified' in str(at(row,'vehicle_weapon','rate_note')):bits.append('fire rate not verified')   # stats_file.py: the files state two
    buys,_=quotes(row,'price_buy')
    if buys:bits.append(f'from {money(buys[0][0])} at {buys[0][1]}')
    return f'{row["name"]} ('+', '.join(bits)+')'


PRICE=re.compile(r"(?:how much (?:is|are|does|do|for)|what (?:is|are) the (?:price|cost)s? (?:of|for)|what (?:does|do)) (?:an? |the |some )?(?P<x>[a-z0-9 ]{3,40}?)(?: cost)?")


def price_reply(kb,text):
    """What a size of part costs ("how much is a size 3 shield"), or None. A named part stays with item_value."""
    t,_=folded(text)
    m=PRICE.fullmatch(re.sub(r"\bwhat's\b",'what is',t).rstrip('?.! ')) if t and len(t)<=160 else None
    size=SIZE.search(m['x']) if m else None
    if size is None:return None
    rest=' '.join(SIZE.sub(' ',m['x']).split());number_=int(size[1]) if size[1].isdigit() else NUMBERS[size[1]]
    part=next((i for i,p in enumerate(PARTS) if re.fullmatch(p[1],rest)),None)
    if part is None:return None
    label=PARTS[part][0];found=ranked(kb,part,number_)
    if not found:return f'I have no size {number_} {label} in my records.'
    sold=[];info=None
    for _,row in found:
        buys,seen=quotes(row,'price_buy')
        if buys:sold.append((buys[0][0],row['name'],where(buys[0][1],buys[0][2])));info=max(filter(None,(info,seen)))
    if not sold:return f'No shop is reported to sell a size {number_} {label}.'
    sold.sort();low,high=sold[0],sold[-1]
    if len(sold)==1:return f'The only size {number_} {label} reported in a shop is the {low[1]}, {money(low[0])} at {low[2]}.\n'+source_line(info)
    return f'A size {number_} {label} costs from {money(low[0])} ({low[1]} at {low[2]}) to {money(high[0])} ({high[1]} at {high[2]}). {len(sold)} are reported in shops.\n'+source_line(info)


def reply(kb,text,profile=None):
    """The answer, or None when this is not a best-part question (or a bare "best gun", which means a hand weapon)."""
    asked=parse(text)
    if asked is None:return None
    from .gameplay import named as record
    from .ship_facts import named,ship_list
    part=asked['part'];name,_,category,_,_,measure=PARTS[part];ship=None
    names=named(ship_list(kb),text)
    if not names and asked['mine'] and (profile or {}).get('ship'):names=[profile['ship']]
    if names:
        try:ship=record(kb,'ships',names[0])
        except ValueError:ship=None
    # "What mining head should I use?" follows on from the ship just talked about: the model gets that, this does not.
    if ship is None and (asked['loose'] or asked['size'] is None and not re.search(r'\b'+BEST+r'\b',text,re.I)):return None
    fits=slots(ship,category) if ship is not None else {}
    if ship is not None and not fits:return f'My records list no {name} slot you can change on the {ship["name"]}.'
    sizes=[asked['size']] if asked['size'] is not None else sorted(fits,reverse=True)[:3] if fits else [1,2,3]
    label=(asked['gun'] or name);lines=[]
    for size in sizes:
        best=ranked(kb,part,size,asked['gun'])[:LIMIT]
        if not best:continue
        head=f'Best size {size} {label}'
        if size in fits:head+=f' for the {ship["name"]}, which has {fits[size][0]}'
        first=line(part,*best[0]);rest='; '.join(line(part,*b) for b in best[1:])
        tie=len(best)>1 and best[0][0]==best[1][0]
        lines.append(f'{head}: {first}'+(('. Level with it: ' if tie else '. Next: ')+rest if rest else '')+'.')
        if size in fits and fits[size][1]:lines.append(f'It comes with the {fits[size][1]}.')
    if ship is not None and asked['size'] is not None and asked['size'] not in fits:
        lines.append(f'The {ship["name"]} takes size '+' and '.join(str(s) for s in sorted(fits))+f', so size {asked["size"]} will not fit it.')
    if not lines:return f'I have no {label} with a recorded {measure}'+(f' in size {asked["size"]}' if asked['size'] else '')+'.'
    if len(sizes)>1 and not fits:lines.append('A part has to match your ship\'s slot size, so name your ship for the right one.')
    return '\n'.join(lines)+f'\nRanked by {measure} only; power draw, heat and signature are not weighed.'
