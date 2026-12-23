"""Ship recommendations from ship records: evidence for "what is a good starter ship for cargo".

Plain text search ranks missions and lore that merely mention cargo (play-test P33). For a starter or cargo ship
question, picks() filters and ranks the local ship records instead; core.answer gives them to the model as numbered
sources. "Best fighter", "best mining ship" and "fastest ship" get a ranking (ranked()) by one stated measure from the
same records. Other questions return None and keep the normal search. Read-only, snapshot data, never live availability.
"""
import re
from .item_value import money,quotes,where
from .ship_catalog import number,ships

STARTER_PRICE=65   # USD pledge price up to which a ship counts as a starter without the Wiki's "Starter" role
SHIP=r'(?:(?:space)?ships?|haulers?|freighters?|starters?|fighters?|interceptors?|bombers?|gunships?|dropships?|racers?|explorers?)\b'
# "best ship weapon" and "good ship for this mission" style nouns after the ship are not ship recommendations.
PART=r'(?! (?:weapon|shield|component|part|gun|cooler|mission|contract|route|loadout|pilot|power|quantum|name|mining|salvage head)s?\b)'
ASK=re.compile(r"\b(?:good|best|better|great|decent|recommend(?:ed)?|suggest|starter|starting|beginner|first|cheap|cheapest|budget|biggest|largest) "
               r"(?:(?!my\b|this\b|that\b|for\b|in\b|on\b|to\b)[\w'-]+ ){0,4}?"+SHIP+PART
               +r"|\b(?:which|what) (?:(?!my\b|this\b|that\b|is\b|are\b|for\b|in\b|on\b|to\b)[\w'-]+ ){0,3}?"+SHIP+r" (?:should|would|do you|is (?:good|best)|are (?:good|best)|can i (?:buy|get))",re.I)
# The player's own ship, their hangar, or a route or loadout is a different question.
OTHER=re.compile(r"\b(?:my|this|that) (?:[\w'-]+ ){0,2}?"+SHIP+r"|\b(?:hangar|routes?|loadouts?)\b",re.I)
STARTER=re.compile(r"\b(?:starters?|starting|beginners?|first|cheap|cheapest|budget|new players?)\b",re.I)
CARGO=re.compile(r"\b(?:cargo|haul(?:ing|ers?)?|freight(?:ers?)?|trad(?:e|ing)|scu)\b",re.I)
JOBS=(('mining',re.compile(r"\bmin(?:e|ing|ers?)\b",re.I),re.compile('mining',re.I)),
      ('salvage',re.compile(r"\bsalvag(?:e|ing)\b",re.I),re.compile('salvage',re.I)),
      ('combat',re.compile(r"\b(?:combat|fight(?:ing|ers?)?|dogfight(?:ing|s|ers?)?|bount(?:y|ies)|pvp|pve)\b",re.I),re.compile('fighter|interceptor',re.I)),
      ('exploration',re.compile(r"\bexplor(?:e|ing|ation|ers?)\b",re.I),re.compile('pathfinder|expedition',re.I)),
      ('medical',re.compile(r"\b(?:medical|medic|rescue)\b",re.I),re.compile('medical',re.I)),
      ('racing',re.compile(r"\brac(?:e|ing|ers?)\b",re.I),re.compile('racing',re.I)),
      ('interception',re.compile(r"\binterceptors?\b",re.I),re.compile('interceptor',re.I)),
      ('refueling',re.compile(r"\brefuel(?:ing|ling|er)?\b",re.I),re.compile('refuel',re.I)),
      ('data running',re.compile(r"\b(?:data[- ]?run(?:ning|ner|s)?|info(?:rmation)?[- ]?run(?:ning|ner|s)?)\b",re.I),re.compile(r'\bdata\b',re.I)),
      ('bombing',re.compile(r"\bbomb(?:ing|ers?|s)?\b",re.I),re.compile('bomber',re.I)),
      ('gunship',re.compile(r"\bgun ?ships?\b",re.I),re.compile('gun ?ship',re.I)),
      ('troop transport and boarding',re.compile(r"\b(?:dropships?|troops?|boarding|marines?)\b",re.I),re.compile('dropship',re.I)))
# Paint, event and reward editions of a ship crowd out other ships in a short list.
EDITION=re.compile(r"\b(?:wikelo|pyam|best in show|bis|alliance|executive edition)\b",re.I)
SOLO=re.compile(r"\b(?:solo|single[- ]?(?:seat|pilot)(?:er)?|one[- ]?(?:man|person|player)|alone|on your own|by myself|on my own)\b",re.I)
WEIGHT=re.compile(r"\b(light|medium|heavy|stealth)\b",re.I)
CLASSES=('light fighter','medium fighter','heavy fighter','stealth fighter')


def want(question):
    """(starter, cargo, job) for a starter or cargo ship recommendation question, else None. Pure."""
    if not isinstance(question,str) or len(question)>400 or not ASK.search(question) or OTHER.search(question):return None
    starter=bool(STARTER.search(question));cargo=bool(CARGO.search(question))
    job=next((j for j in JOBS if j[1].search(question)),None)
    # A job without "starter" ("best fighter", "best mining ship") is a ranking: see rank_want.
    if not (starter or cargo) or (job and not starter):return None
    return starter,cargo,job


def nested(row,*path):
    for name in path:row=row.get(name) if isinstance(row,dict) else None
    return number(row)


def hull_of(row):
    """(hull health, '' or the older version it comes from): a loaded stats file has no hull health (stats_file.py)."""
    hull=number(row.get('health'));old=row.get('older')
    if hull or not isinstance(old,dict):return hull,''
    return number(old.get('health')),str(old.get('version') or 'an older version').split('-')[0][:40]


def toughness(row):
    hull,shield=hull_of(row)[0],number(row.get('shield_hp'))
    return None if hull is None else hull+(shield or 0)


def firepower(row):
    return nested(row,'weaponry','pilot_sustained_dps') or nested(row,'weaponry','pilot_dps')


def fight(row):
    guns,body=firepower(row),toughness(row)
    return guns*body if guns and body else None


def medical(row):
    tier=re.fullmatch(r'T([1-3])',str(row.get('max_medical_tier') or ''))
    if tier is None:return None
    seats=row.get('seating');beds=seats.get('medical_beds') if isinstance(seats,dict) else None
    return (4-int(tier[1]))*1000+(number(beds.get(tier[0])) or 0 if isinstance(beds,dict) else 0)


# measure -> (value of one row or None, how the list was ranked)
MEASURES={'fight':(fight,'the pilot\'s sustained weapon damage times hull plus shield health with the default loadout (missiles, turrets, handling and price are not in the ranking)'),
          'firepower':(firepower,'the pilot\'s sustained weapon damage with the default loadout (turrets and missiles not counted)'),
          'missiles':(lambda r:nested(r,'weaponry','total_missile_damage'),'total missile, torpedo and bomb damage carried'),
          'shield':(lambda r:number(r.get('shield_hp')),'shield health with the default loadout'),
          'hull':(lambda r:hull_of(r)[0],'hull health (armor not counted)'),
          'range':(lambda r:nested(r,'quantum','quantum_range'),'quantum travel range with the default drive'),
          'top speed':(lambda r:nested(r,'speed','max'),'maximum speed'),
          'scm':(lambda r:nested(r,'speed','scm'),'SCM speed (handling is listed, not ranked)'),
          'ore':(lambda r:number(r.get('ore_capacity')),'ore capacity'),
          'cargo':(lambda r:number(r.get('cargo_capacity')),'cargo capacity'),
          'size':(lambda r:nested(r,'sizes','length'),'length'),
          'medical':(medical,'best medical bed tier (T1 is the best), then the number of those beds')}
JOB_MEASURE={'mining':'ore','salvage':'cargo','combat':'fight','exploration':'range','medical':'medical','racing':'scm','interception':'top speed','refueling':'range',
             'data running':'top speed','bombing':'missiles','gunship':'fight','troop transport and boarding':'hull'}
# What the first ship is ahead in, in the words the answer should use (answer check 2026-12-23: "best by your measure, stock loadout data only").
AHEAD={'fight':'gun damage and how much damage it can take, taken together (handling and price are not counted)','firepower':'gun damage from the pilot seat','missiles':'missile, torpedo and bomb damage',
       'shield':'shields','hull':'hull strength','range':'quantum travel range','top speed':'top speed','scm':'combat speed (handling is not counted)','ore':'how much ore it holds',
       'cargo':'cargo space','size':'length','medical':'the level of its medical beds'}
FACTS_ONLY=' Say nothing about a ship that its line does not say: no guesses about handling, comfort, upgrades or value for money.'
MOST=r"(?:most|longest|highest|best|biggest|largest|strongest|greatest) "
SUPER=(('top speed',re.compile(r"\b(?:fastest|quickest) (?:(?:light|medium|heavy|stealth|solo|single seat) )?"+SHIP+r"|\bship\b.{0,20}\b"+MOST+r"(?:top |max(?:imum)? )?speed\b",re.I)),)+tuple(
    (name,re.compile(r"\b"+SHIP+r".{0,30}?\b"+MOST+words+r"\b",re.I)) for name,words in
    (('range',r"(?:quantum |jump |travel |qt )?range"),('shield',r"shields?(?: (?:hp|health|strength))?"),('hull',r"(?:hull|health|hp|hit points)"),
     ('missiles',r"(?:missiles?|torpedo(?:e?s)?|bombs?)(?: damage)?"),('firepower',r"(?:fire ?power|dps|gun damage|guns?|weapons?)"),
     ('cargo',r"(?:cargo(?: (?:space|capacity|hold))?|scu)")))


def rank_want(question):
    """(measure, job or None, weight class or '', solo) for "best fighter" or "fastest ship" questions, else None. Pure."""
    if not isinstance(question,str) or len(question)>400 or OTHER.search(question):return None
    measure=next((name for name,pattern in SUPER if pattern.search(question)),None)
    if measure is None and not ASK.search(question):return None
    job=next((j for j in reversed(JOBS) if j[1].search(question)),None)
    if measure is None and job is None and re.search(r'\b(?:biggest|largest) ',question,re.I):measure='size'
    if measure is None and job is None:return None
    weight=WEIGHT.search(question)
    return measure or JOB_MEASURE[job[0]],job,weight[1].casefold() if weight else '',bool(SOLO.search(question))


def flyable(row):
    """Released spaceship with its own quantum drive: no ground vehicles, snubs, tugs or concept ships."""
    status=row.get('production_status');status=status.get('en_EN') if isinstance(status,dict) else status
    quantum=row.get('quantum')
    return (row.get('is_spaceship') is True and status in (None,'flight-ready') and isinstance(quantum,dict)
            and bool(number(quantum.get('quantum_range'))))


def patch(value):
    return [int(p) for p in re.findall(r'\d+',value if isinstance(value,str) else '')[:6]]


def facts(row):
    """Short plain evidence line; the raw record's search excerpt rarely shows cargo, crew or price."""
    parts=[]
    cargo=number(row.get('cargo_capacity'))
    parts.append(f'Cargo {cargo:,g} SCU' if cargo is not None else 'Cargo unknown')
    if isinstance(row.get('role'),str):parts.append('role '+row['role'][:60])
    crew=row.get('crew');crew=number(crew.get('min')) if isinstance(crew,dict) else None
    if crew:parts.append(f'minimum crew {crew:g}')
    msrp=number(row.get('msrp'))
    if msrp:parts.append(f'pledge price ${msrp:,g}')
    buys,info=quotes(row,'price_buy')
    if buys:parts.append(f'in-game price {money(buys[0][0])} at {where(buys[0][1],buys[0][2])} (UEX reports, patch {info[0]})')
    return '; '.join(parts)+'.'


def newest_of(rows):
    newest={}
    for row in rows:
        old=newest.get(row['name'].casefold())
        # Showroom and event copies share the name and extend the class name, so the shorter class name is the ordinary ship.
        order=lambda r:(patch(r.get('version')),-len(str(r.get('class_name') or '')))
        if old is None or order(row)>order(old):newest[row['name'].casefold()]=row
    return list(newest.values())


def value_of(row,measure):
    return MEASURES[measure][0](row)


def rank_facts(row,measure):
    """Short evidence line for a ranking: the ranked numbers first, then what a pilot would weigh against them."""
    parts=[row['role'][:60]] if isinstance(row.get('role'),str) else []
    guns=firepower(row);(hull,dated),shield=hull_of(row),number(row.get('shield_hp'))
    if measure in ('fight','firepower') and guns:parts.append(f'pilot sustained damage {guns:,.0f} per second')
    if measure in ('fight','shield','hull'):parts+=[f'{label} {value:,.0f}' for label,value in ((f'hull (figure from {dated})' if dated else 'hull',hull),('shields',shield)) if value]
    missiles=nested(row,'weaponry','total_missile_damage')
    if measure in ('fight','missiles') and missiles:parts.append(f'missile damage {missiles:,.0f}')
    reach=nested(row,'quantum','quantum_range')
    if measure=='range' and reach:parts.append(f'quantum range {reach/1e9:,.0f} Gm')
    if measure=='size':parts.append(f'length {value_of(row,measure):,.0f} m')
    if measure=='ore' and number(row.get('ore_capacity')):parts.append(f'ore {row["ore_capacity"]:,g} SCU')
    if measure=='medical':
        beds=nested(row,'seating','medical_beds',row.get('max_medical_tier'));parts.append(f'medical beds {beds or "unknown count"} x {row.get("max_medical_tier")}')
    if measure in ('fight','top speed','scm','firepower'):
        parts+=[text.format(value) for text,value in (('SCM {:,.0f} m/s',nested(row,'speed','scm')),('NAV top speed {:,.0f} m/s',nested(row,'speed','max')),('pitch {:g} deg/s',nested(row,'agility','pitch'))) if value]
    cargo=number(row.get('cargo_capacity'))
    if cargo and measure not in ('fight','firepower','scm'):parts.append(f'cargo {cargo:,g} SCU')
    low,high=nested(row,'crew','min'),nested(row,'crew','max')
    if low and (not high or low<=high):parts.append(f'minimum crew {low:g}')
    price=number(row.get('msrp'));buys,_=quotes(row,'price_buy')
    if price:parts.append(f'pledge ${price:,g}')
    if buys:parts.append(f'in-game price {money(buys[0][0])}')
    return '; '.join(parts)+'.'


def cost(row):
    """Sort key: what a ship costs with real money, else with aUEC; unknown last."""
    price=number(row.get('msrp'));buys,_=quotes(row,'price_buy')
    return price is None,price or 0,buys[0][0] if buys else float('inf')


def tied(rows,value):
    """A line for the model when ships are equal in the number they are ranked by: without it "8 SCU" twice became "the least" (answer check 2026-12-23)."""
    groups={}
    for row in rows:groups.setdefault(value(row),[]).append(row['name'])
    same=[names for names in groups.values() if len(names)>1]
    return ''.join(' Exactly equal in this: '+' and '.join(names)+'; neither has more or less.' if len(names)==2 else ' Exactly equal in this: '+', '.join(names)+'.' for names in same)+(' Between equals, name the cheaper one first.' if same else '')


def with_solo(pool,limit):
    """(the ships to offer, a line for the model): when the first needs a crew, the best one to fly alone is offered and named too."""
    top=pool[:limit];crew=nested(top[0],'crew','min')
    alone=next((row for row in pool if nested(row,'crew','min')==1),None)
    if not crew or crew<2 or alone is None:return top,''
    if alone not in top:top=top[:limit-1]+[alone]
    return top,f' The {top[0]["name"]} needs a crew of at least {crew:g}, so also name the best one to fly alone: {alone["name"]}.'


def ranked(kb,question,*,version=None,limit=4):
    """picks() for "best fighter" and "fastest ship": one stated measure over the matching local ship records."""
    asked=rank_want(question)
    if asked is None:return None
    measure,job,weight,solo=asked;value,rule=MEASURES[measure]
    role=lambda row:row['role'].casefold() if isinstance(row.get('role'),str) else ''
    pool=newest_of([row for row in ships(kb) if (version is None or row.get('version')==version) and flyable(row) and value(row)
                    and not EDITION.search(row['name']) and (number(row.get('msrp')) or quotes(row,'price_buy')[0])   # NPC-only ships have no price
                    and (job is None or job[2].search(role(row))) and (weight+' fighter' if weight and job and job[0]=='combat' else weight) in role(row)
                    and (not solo or nested(row,'crew','min')==1)])
    if not pool:return None
    pool.sort(key=lambda row:(-value(row),*cost(row),row['name']))      # equally good: the cheaper one first
    chosen='flight-ready ships with a quantum drive'+(f', role: {weight+" " if weight else ""}{job[0]}' if job else f', role: {weight}' if weight else '')+(', flyable by one person' if solo else '')
    if measure=='fight' and job[0]=='combat' and not weight:
        # One list would only show the heaviest; a light fighter is a different job from a heavy one.
        best=[next((row for row in pool if name in role(row)),None) for name in CLASSES]
        found=[row for row in best if row is not None]
        if len(found)>1:pool=sorted((r for i,r in enumerate(found) if r not in found[:i]),key=lambda row:-value(row));chosen+=', the top one of each fighter class (light, medium, heavy, stealth)'
    pool,alone=with_solo(pool,limit)
    from .import_boundary import record_fields
    rows=[]
    for row in pool:
        name,_,source,record_version=record_fields(row);rows.append(('ships',name,rank_facts(row,measure),source,record_version))
    return rows,f'Evidence selection: local ship records; {chosen}, sorted by {rule}. Recommend only from these ships. The first one leads on {AHEAD[measure]}: say that in everyday words and leave out how the list was made.'+tied(pool,value)+alone+FACTS_ONLY


def picks(kb,question,*,version=None,limit=4):
    """(rows shaped like Knowledge.search, how they were chosen) or None when this is not such a question or nothing fits."""
    asked=want(question)
    if asked is None:return ranked(kb,question,version=version,limit=limit)
    starter,cargo,job=asked;fits=[];bed=bool(re.search(r'\bbeds?\b',question,re.I))
    for row in ships(kb):
        if version is not None and row.get('version')!=version:continue
        if not flyable(row):continue
        role=row.get('role') if isinstance(row.get('role'),str) else ''
        price=number(row.get('msrp'))
        if starter and 'starter' not in role.casefold() and not (price and price<=STARTER_PRICE):continue
        if cargo and not number(row.get('cargo_capacity')):continue
        if job and not job[2].search(role):continue
        if bed and not nested(row,'seating','beds'):continue
        fits.append(row)
    fits=newest_of(fits)
    if not fits:return None
    def order(row):
        price=number(row.get('msrp'))
        hauler='freight' in str(row.get('role')).casefold()
        by_price=(price is None,price or 0,row['name'])
        return (-(number(row.get('cargo_capacity')) or 0),not hauler,*by_price) if cargo else by_price
    from .import_boundary import record_fields
    rows=[]
    for row in sorted(fits,key=order)[:limit]:
        name,_,source,record_version=record_fields(row)
        rows.append(('ships',name,facts(row),source,record_version))
    chosen='flight-ready ships with a quantum drive'
    if starter:chosen+=f', labelled Starter or with a pledge price up to ${STARTER_PRICE}'
    if job:chosen+=f', with a {job[0]} role'
    if bed:chosen+=', with a bed'
    chosen+=', ranked by '+('cargo capacity' if cargo else 'pledge price, lowest first')
    return rows,f'Evidence selection: local ship records; {chosen}. Recommend only from these ships.'+(tied(sorted(fits,key=order)[:limit],lambda row:number(row.get('cargo_capacity'))) if cargo else '')+FACTS_ONLY
