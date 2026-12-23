"""Plain facts about a ship the player names: "how much cargo does a C2 hold", "how fast is the Gladius".

The raw ship record is a large JSON text, and a search excerpt of it rarely holds the number that was asked for (answer
check 2026-12-21: cargo, crew, speed and maker questions got lore, paints or missions as evidence). picks() reads the
record instead and writes one short line, the asked-about facts first. Read-only local snapshot data.
"""
import re
from .item_value import money,quotes,where
from . import ready_records
from .ship_catalog import number,ships
from .ship_pick import EDITION,STARTER,STARTER_PRICE,hull_of,nested,newest_of

# Ship names that are ordinary words: they only count when written with a capital inside the sentence.
COMMON=frozenset(('arrow','basher','blade','clipper','command','cutter','defender','eclipse','fury','galaxy','guardian','hawk','herald','hurricane','intrepid',
                  'liberator','lynx','mantis','marauder','meteor','mole','moth','mule','nomad','nova','paladin','pulse','raft','razor','salvation','scorpius',
                  'shiv','storm','talon','vulture','wolf','golem','prowler','stinger','buccaneer','gladiator','javelin','pitbull','ghost','tracker','mercury',
                  'alpha','spirit','lightning','hull','reliant','fortune'))
# Words shared by many names, or by other things: never enough on their own to mean a ship.
FILLER=frozenset(('vanduul','starlifter','mk','i','ii','iv','v','ship','ships','special','edition','exec','executive','limited','best','in','show','star','max','alliance','module','cargo',
                  'personnel','tractor','medic','rescue','expedition','super','color','metal','cool','orange','line','black','red','blue','steel','wikelo','misc',
                  'work','war','sneak','speedy','savior','runner','fighter','destroyer','interceptor','utility','scout','force','velocity','assault','pirate',
                  'citizencon','jump','argo','a','b','c','m','p','s','r','aa','ex','lx','es','cl','mx','rn','rc','tr','mt','kue','force','touring','rad','ox'))
SHIP_TALK=re.compile(r"\b(?:ship|fly|flying|pilot|hangar|cargo|scu|crew|seats?|dogfight|missiles?|shields?|hull|quantum|pledge|loadout|speed|fast)\b",re.I)
OTHER=re.compile(r"\b(?:paints?|liver(?:y|ies)|skins?|posters?|plush\w*|missions?|contracts?|lore|history|backstory|shirt|hat|blueprints?)\b",re.I)
MAX_SHIPS=4


def tokens(text):
    # "Idris-M" is an Idris: a one-letter variant is its own token.
    return [part for word in re.findall(r"[a-z0-9]+(?:[-'][a-z0-9]+)*",text.casefold().replace('\u2019',"'")) for part in re.sub(r'-([a-z])$',r' \1',word).split()]


def capital(question,word):
    """Written with a capital and not merely as the first word of the sentence."""
    return any(m[0][:1].isupper() and m.start()>0 for m in re.finditer(r'(?<!\w)'+re.escape(word)+r'(?!\w)',question,re.I))


def named(names,question):
    """Ship names the question means, best match first; more than one when it names a family ("Cutlass"). Pure."""
    if not isinstance(question,str) or len(question)>400:return []
    q=question.replace('\u2019',"'");spans=[];low=q.lower() if q.isascii() else None
    for name in sorted(names,key=len,reverse=True):
        short=re.sub(r'^(?:MISC|Argo) ','',name)
        for form in dict.fromkeys((name,short)):
            if low is not None and form.lower() not in low:continue      # a pattern per ship name is slow to build, and hardly any name is in there
            for m in re.finditer(r'(?<!\w)'+re.escape(form)+r"(?:'s|s)?(?!\w)",q,re.I):
                if any(m.start()<e and m.end()>s for s,e,_ in spans):continue
                if form.casefold() in COMMON and not capital(q,form) and not SHIP_TALK.search(q):continue
                spans.append((m.start(),m.end(),name))
    if spans:return list(dict.fromkeys(name for _,_,name in sorted(spans)))
    asked=set(tokens(re.sub(r"'s\b",'',q)));scored=[]
    for name in names:
        words=[w for w in tokens(name)];shared=[w for w in words if w in asked]
        strong=[w for w in shared if w not in FILLER and (w not in COMMON or capital(q,w))]
        if strong:scored.append((-len(shared),bool(EDITION.search(name)),len(words),name))
    if not scored:return []
    scored.sort();best=scored[0][0]
    return [name for score,_,_,name in scored if score==best][:MAX_SHIPS]


def ship_list(kb):
    with kb.connect() as db:
        if ready_records.loaded(db):return {n for _,n,_,_ in ready_records.entries(db,'ships') if isinstance(n,str) and 0<len(n)<=200}
        return {n for n, in db.execute("SELECT DISTINCT name FROM records WHERE category='ships' LIMIT 10001") if isinstance(n,str) and 0<len(n)<=200}


def weapon_line(row):
    guns=row.get('weaponry');guns=guns.get('fixed_weapons') if isinstance(guns,dict) else None
    listed=guns.get('weapons') if isinstance(guns,dict) else None
    if not isinstance(listed,list):return None
    count={}
    for gun in listed[:40]:
        if not isinstance(gun,dict) or not isinstance(gun.get('name'),str):continue
        size=re.search(r'_S(\d{1,2})\b',str(gun.get('class_name') or ''))
        label=(f'size {int(size[1])} ' if size else '')+gun['name'][:60];count[label]=count.get(label,0)+1
    return 'pilot guns '+', '.join(f'{n} x {label}' for label,n in list(count.items())[:5]) if count else None


def has_part(row,kinds):
    from .planning import ports
    from .ship_ports import kinds as port_kinds
    return any(port_kinds(p)&kinds for p in ports(row))


def fields(row):
    """[(words that ask for it, text)] in the order a pilot would want them. Unknown values are left out."""
    out=[]
    def add(ask,text):
        if text:out.append((ask,text))
    role=row.get('role');status=row.get('production_status');status=status.get('en_EN') if isinstance(status,dict) else status
    add(r'good for|role|what is|about|type|kind|better|use',isinstance(role,str) and 'role '+role[:60])
    maker=row.get('manufacturer');maker=maker.get('name') if isinstance(maker,dict) else maker
    add(r'who (?:makes|made|builds|built)|manufactur|brand|company',isinstance(maker,str) and 'made by '+maker[:60])
    cargo=number(row.get('cargo_capacity'))
    add(r'cargo|scu|haul|fit',cargo is not None and f'cargo {cargo:,g} SCU')
    low,high=nested(row,'crew','min'),nested(row,'crew','max')
    add(r'crew|people|seats?|alone|solo|multi',low and (f'crew {low:g} to {high:g}' if high and high>low else f'crew {low:g}'))
    scm,top=nested(row,'speed','scm'),nested(row,'speed','max')
    add(r'fast|speed|quick|slow',scm and (f'top speed {top:,.0f} m/s in NAV mode, ' if top else '')+f'combat speed {scm:,.0f} m/s in SCM mode')
    (hull,dated),shield=hull_of(row),number(row.get('shield_hp'))
    add(r'tough|hull|shields?|hp|armor|armour|tank|better',hull and f'hull {hull:,.0f} HP'+(f' (figure from {dated})' if dated else '')+(f', shields {shield:,.0f} HP' if shield else ''))
    dps=nested(row,'weaponry','pilot_sustained_dps')
    add(r'damage|dps|fire ?power|better|combat|fight',dps and f'pilot sustained damage {dps:,.0f} per second')
    add(r'guns?|weapons?|armed|size',weapon_line(row))
    missiles=nested(row,'weaponry','missiles','count');harm=nested(row,'weaponry','total_missile_damage')
    add(r'missiles?|torpedo\w*|bombs?|weapons?',missiles and f'{missiles:,.0f} missiles, torpedoes or bombs'+(f' ({harm:,.0f} damage in total)' if harm else ''))
    size=row.get('sizes') if isinstance(row.get('sizes'),dict) else {}
    length,beam,height=(number(size.get(k)) for k in ('length','beam','height'))
    add(r'big|size|long|length|large|small|wide|tall|dimensions?|fit',length and beam and height and f'{length:g} m long, {beam:g} m wide, {height:g} m high')
    beds=nested(row,'seating','beds');add(r'beds?|sleep|log ?out|live in',beds and f'{beds:g} bed'+('s' if beds!=1 else ''))
    tier=row.get('max_medical_tier');add(r'medical|heal|med ?bay|clinic|respawn',isinstance(tier,str) and re.fullmatch(r'T[1-3]',tier) and 'medical beds up to '+tier)
    if row.get('inner_ports') is True:
        add(r'tractor','has a tractor beam mount' if has_part(row,{'TractorBeam','TowingBeam'}) else 'no tractor beam listed')
    reach=nested(row,'quantum','quantum_range');spool=nested(row,'quantum','quantum_spool_time')
    add(r'range|quantum|far|jump|fuel',reach and f'quantum range {reach/1e9:,.0f} Gm'+(f', spool {spool:g} s' if spool else ''))
    hydrogen,qt=nested(row,'fuel','capacity'),nested(row,'quantum','quantum_fuel_capacity')
    add(r'fuel|tank|hydrogen',hydrogen and f'hydrogen tank {hydrogen:g} SCU'+(f', quantum fuel tank {qt:g} SCU' if qt else ''))
    price=number(row.get('msrp'));buys,_=quotes(row,'price_buy');rents,_=quotes(row,'price_rent')
    add(r'cost|price|buy|worth|how much (?:is|are|for)',buys and f'shop price {money(buys[0][0])} at {where(buys[0][1],buys[0][2])}')
    add(r'rent\w*|cost',rents and f'rental from {money(rents[0][0])} at {where(rents[0][1],rents[0][2])}')
    add(r'pledge|real money|dollars|\$',price and f'pledge price ${price:,g}')
    add(r'flyable|released|ready|out yet|available|when',isinstance(status,str) and 'status '+status[:40])
    return out


def starter(row):
    """Whether Nexus's own starter rule fits this ship (the same rule ship_pick lists starters by), or None when nothing is known."""
    price=number(row.get('msrp'));role=row.get('role') if isinstance(row.get('role'),str) else ''
    if 'starter' in role.casefold():return 'counts as a starter ship: its role says Starter'
    if not price:return None
    fits=price<=STARTER_PRICE
    return ('counts as a starter ship' if fits else 'not a starter ship')+f': pledge price ${price:,g}, starters go up to ${STARTER_PRICE}'


def facts(row,question=''):
    parts=fields(row);asked=[t for ask,t in parts if re.search(r'\b(?:'+ask+r')\b',question,re.I)]
    if not asked and re.search(r'\b(?:hold|carry|carries|holds)\b',question,re.I):asked=[t for ask,t in parts if ask.startswith('cargo')]
    if STARTER.search(question):asked=[t for t in (starter(row),) if t]+asked
    text='; '.join(asked+[t for _,t in parts if t not in asked and not t.startswith('no ')])      # what it lacks only when asked: it became the point of an answer about cargo
    about=row.get('description');about=about.get('en_EN') if isinstance(about,dict) else about
    if isinstance(about,str) and re.search(r'\b(?:about|what is|what\'s|good for|purpose)\b',question,re.I):text+='. '+' '.join(about.split())[:260]
    return text[:1].upper()+text[1:]+'.'


def picks(kb,question,*,version=None,limit=MAX_SHIPS):
    """(rows shaped like Knowledge.search, how they were chosen) for a question about named ships, else None."""
    if not isinstance(question,str) or len(question)>400 or OTHER.search(question):return None
    found=named(ship_list(kb),question)[:limit]
    if not found:return None
    by_name={row['name']:row for row in newest_of([row for row in ships(kb,found) if version is None or row.get('version')==version])}
    found=[name for name in found if name in by_name]
    if not found:return None
    from .import_boundary import record_fields
    rows=[]
    for name in found:
        _,_,source,recorded=record_fields(by_name[name]);rows.append(('ships',name,facts(by_name[name],question),source,recorded))
    note='Evidence selection: the local records of the ships named in the question, with their stock equipment. Give only the facts the question asks for, with these exact numbers; leave the rest out. No opinion and no guess about handling or upgrades. Only when the answer itself is missing, say you do not know it.'
    asked=question.casefold()
    if len(found)>1 and not all(re.sub(r'^MISC ','',n).casefold() in asked for n in found):note+=' The question names a ship family: give the figure per version, or ask which one.'
    return rows,note
