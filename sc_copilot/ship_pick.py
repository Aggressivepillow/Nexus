"""Ship recommendations from ship records: evidence for "what is a good starter ship for cargo".

Plain text search ranks missions and lore that merely mention cargo (play-test P33). For a starter or cargo ship
question, picks() filters and ranks the local ship records instead; core.answer gives them to the model as numbered
sources. Other questions return None and keep the normal search. Read-only, snapshot data, never live availability.
"""
import re
from .item_value import money,quotes,where
from .ship_catalog import number,ships

STARTER_PRICE=65   # USD pledge price up to which a ship counts as a starter without the Wiki's "Starter" role
SHIP=r'(?:(?:space)?ships?|haulers?|freighters?|starters?)\b'
# "best ship weapon" and "good ship for this mission" style nouns after the ship are not ship recommendations.
PART=r'(?! (?:weapon|shield|component|part|gun|cooler|mission|contract|route|loadout|power|quantum|name|mining|salvage head)s?\b)'
ASK=re.compile(r"\b(?:good|best|better|great|decent|recommend(?:ed)?|suggest|starter|starting|beginner|first|cheap|cheapest|budget|biggest|largest) "
               r"(?:(?!my\b|this\b|that\b|for\b|in\b|on\b|to\b)[\w'-]+ ){0,4}?"+SHIP+PART
               +r"|\b(?:which|what) (?:(?!my\b|this\b|that\b|is\b|are\b|for\b|in\b|on\b|to\b)[\w'-]+ ){0,3}?"+SHIP+r" (?:should|would|do you|is (?:good|best)|are (?:good|best)|can i (?:buy|get))",re.I)
# The player's own ship, their hangar, or a route or loadout is a different question.
OTHER=re.compile(r"\b(?:my|this|that) (?:[\w'-]+ ){0,2}?"+SHIP+r"|\b(?:hangar|routes?|loadouts?)\b",re.I)
STARTER=re.compile(r"\b(?:starters?|starting|beginners?|first|cheap|cheapest|budget|new players?)\b",re.I)
CARGO=re.compile(r"\b(?:cargo|haul(?:ing|ers?)?|freight(?:ers?)?|trad(?:e|ing)|scu)\b",re.I)
JOBS=(('mining',re.compile(r"\bmin(?:e|ing|ers?)\b",re.I),re.compile('mining',re.I)),
      ('salvage',re.compile(r"\bsalvag(?:e|ing)\b",re.I),re.compile('salvage',re.I)),
      ('combat',re.compile(r"\b(?:combat|fight(?:ing|ers?)?|bount(?:y|ies)|pvp|pve)\b",re.I),re.compile('fighter|interceptor',re.I)),
      ('exploration',re.compile(r"\bexplor(?:e|ing|ation)\b",re.I),re.compile('pathfinder|expedition',re.I)),
      ('medical',re.compile(r"\b(?:medical|medic|rescue)\b",re.I),re.compile('medical',re.I)),
      ('racing',re.compile(r"\brac(?:e|ing)\b",re.I),re.compile('racing',re.I)))


def want(question):
    """(starter, cargo, job) for a starter or cargo ship recommendation question, else None. Pure."""
    if not isinstance(question,str) or len(question)>400 or not ASK.search(question) or OTHER.search(question):return None
    starter=bool(STARTER.search(question));cargo=bool(CARGO.search(question))
    job=next((j for j in JOBS if j[1].search(question)),None)
    # A non-starter "best fighter" needs a combat ranking these fields do not support.
    if not (starter or cargo) or (job and not starter):return None
    return starter,cargo,job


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


def picks(kb,question,*,version=None,limit=4):
    """(rows shaped like Knowledge.search, how they were chosen) or None when this is not such a question or nothing fits."""
    asked=want(question)
    if asked is None:return None
    starter,cargo,job=asked;newest={}
    for row in ships(kb):
        if version is not None and row.get('version')!=version:continue
        if not flyable(row):continue
        role=row.get('role') if isinstance(row.get('role'),str) else ''
        price=number(row.get('msrp'))
        if starter and 'starter' not in role.casefold() and not (price and price<=STARTER_PRICE):continue
        if cargo and not number(row.get('cargo_capacity')):continue
        if job and not job[2].search(role):continue
        old=newest.get(row['name'].casefold())
        if old is None or patch(row.get('version'))>patch(old.get('version')):newest[row['name'].casefold()]=row
    if not newest:return None
    def order(row):
        price=number(row.get('msrp'))
        hauler='freight' in str(row.get('role')).casefold()
        by_price=(price is None,price or 0,row['name'])
        return (-(number(row.get('cargo_capacity')) or 0),not hauler,*by_price) if cargo else by_price
    from .import_boundary import record_fields
    rows=[]
    for row in sorted(newest.values(),key=order)[:limit]:
        name,_,source,record_version=record_fields(row)
        rows.append(('ships',name,facts(row),source,record_version))
    chosen='flight-ready ships with a quantum drive'
    if starter:chosen+=f', labelled Starter or with a pledge price up to ${STARTER_PRICE}'
    if job:chosen+=f', with a {job[0]} role'
    chosen+=', ranked by '+('cargo capacity' if cargo else 'pledge price, lowest first')
    return rows,f'Evidence selection: local ship records; {chosen}. Recommend only from these ships.'
