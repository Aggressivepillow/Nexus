"""Places in plain words: "what moons does Hurston have", "where can I mine Quantanium", "what can I mine on Daymar",
"where is the Cubby Blast".

The saved location records name each planet's moons, stations and cities, and the planet and moon texts list what can be mined
or picked up there. Before this, these questions got lore articles and mission posters as evidence (answer check 2026-12-23).
Read-only local records, no model. The lists cover planets and moons only, never asteroid fields, and hold no distances.
"""
from .superseded import CURRENT
import json
import re
import sqlite3

from . import ready_records
from .item_value import LEAD,clean,commodity_rows,money,positive

SYSTEMS=('Stanton','Pyro','Nyx')
STATION=re.compile(r'\b(?:station|harbor|tressler|baijini point|grim hex|levski|checkmate|gaslight|endgame|patch city|rat\'s nest|orbituary|refueling|fuel|gateway|dudley)\b',re.I)
JUNK=re.compile(r'uninitialized|\bwip\b|_\d|\brelay\b|\bprobe\b|comm array|distress|clinic|breaker station|mission location',re.I)
CITIES={'Lorville','Area18','Orison','New Babbage'}
KINDS=(('planet',r'planets?'),('moon',r'moons?'),('station',r'(?:space ?|rest )?(?:stations?|stops?)'),('city',r'(?:cit(?:y|ies)|landing zones?)'))
NAME=r"(?P<at>[\w' -]{2,40}?)"
_IN=r'(?:in|at|on|around|near|orbiting|orbit(?:s)?|of|for)'
CHILDREN=[(kind,re.compile(p)) for kind,w in KINDS for p in (
    rf"(?:what|which)(?: are the)? {w}(?: are)?(?: there)? {_IN} (?:the )?{NAME}(?: system)?",
    rf"(?:what|which|how many) {w} (?:does|do) (?:the )?{NAME}(?: system)? have",
    rf"how many {w} (?:are )?(?:there )?{_IN} (?:the )?{NAME}(?: system)?",
    rf"(?:list|show|name)(?: me)?(?: all)?(?: the)? {w} {_IN} (?:the )?{NAME}(?: system)?",
    rf"what (?:is|are) (?:the )?{w} {_IN} (?:the )?{NAME}(?: system)?",
    rf"(?:list|show|name)(?: me)?(?: all)?(?: the)? (?P<at>[\w -]{{2,40}}?)(?:'s?)? {w}")]
PICK=r"(?:mine|find|gather|harvest|collect|pick|dig up|farm)"
FIND=re.compile(rf"(?:where|what (?:planets?|moons?|places?)|which (?:planets?|moons?|places?)) (?:(?:can|do|could|should|would|to)(?: (?:i|we|you))? (?:go to )?{PICK}|(?:has|have|is|are)(?: there)?) (?P<x>[\w' -]{{3,40}}?)")
WHAT=re.compile(rf"(?:what|which) (?:ores?|minerals?|gems?|can|could|resources?|metals?|creatures?|animals?|plants?)(?: (?:can|could|are|is|live|grow))?(?: (?:i|we|you|there))?(?: be)?(?: {PICK}(?:ed|d)?)? (?:on|at|in) {NAME}")
WORTH=re.compile(r"(?:what is |which is |what are )?(?:the )?(?:most (?:valuable|expensive|profitable)|best(?: paying)?|highest paying) (?:ores?|minerals?|thing to mine|metals?)(?: to (?:mine|sell))?|what (?:ore )?should i mine|what is the best (?:thing|stuff) to mine")
ONE_WORTH=re.compile(r"is (?P<x>[\w' -]{3,40}?) worth (?:mining|it to mine)|should i mine (?P<y>[\w' -]{3,40})")
SHOP=re.compile(r"(?:where is|where are|where can i find|how do i (?:find|get to)) (?:the |a )?(?P<x>[\w'& -]{3,40}?)(?: (?:shop|store))?")
FAR=re.compile(r"how far (?:away )?(?:is|are) (?:it )?(?:from )?(?P<a>[\w' -]{3,40}?)(?: away)? (?:from|to) (?P<b>[\w' -]{3,40})|(?:what is )?(?:the )?distance (?:from|between) (?P<c>[\w' -]{3,40}?) (?:to|and) (?P<d>[\w' -]{3,40})")
LISTED=14
METHODS=(('Ship','with a mining ship'),('Ground Vehicle','with a ground vehicle'),('Hand','by hand'))
SPELL={'quantanium':'quantainium','quantinium':'quantainium','quantaniam':'quantainium','hadenite':'hadanite','aluminium':'aluminum'}


def fold(text):
    words=re.sub(r"[^a-z0-9' ]+",' ',str(text).casefold()).split()
    return ' '.join(SPELL.get(w,w) for w in words if w not in ('ore','raw','the','gems','gem','crystals'))


def squash(text):return re.sub(r'[^0-9a-z]','',str(text).casefold())


def join(items):return items[0] if len(items)==1 else ', '.join(items[:-1])+' and '+items[-1]


def _name(value):return value.get('name') if isinstance(value,dict) else value


def places(db):
    """Planets, moons, stations and cities of the newest saved patch: [{'name','kind','parent','system','text'}]."""
    from .ship_pick import patch
    rows=[];seen={}
    for row in ready_records.rows(db,'locations'):
        if isinstance(row.get('name'),str) and not JUNK.search(row['name']):rows.append(row)
    if not rows:return []
    newest=max(patch(r.get('version')) for r in rows)
    for row in rows:
        if patch(row.get('version'))!=newest:continue
        kind=str(_name(row.get('type')) or '');name=row['name'];system=str(row.get('system') or '').removesuffix(' System');parent=str(_name(row.get('parent')) or '')
        text=row.get('description') if isinstance(row.get('description'),str) else ''
        if kind in ('Planet','Moon'):
            if kind=='Planet' and name=='Pyro IV':parent='Pyro V'
            kind=kind.lower()
        elif kind=='LandingZone' and name in CITIES:kind='city'
        elif kind.startswith('Manmade') and STATION.search(name):kind='station'
        else:continue
        key=(system,str(row['designation']).casefold()) if kind in ('planet','moon') and row.get('designation') else (system,name)
        # A leftover planet "Green" carries microTech's number and lists nothing to find there: the fuller record is the real one.
        if key in seen and ('Potential' in seen[key]['text'],len(seen[key]['text']))>=('Potential' in text,len(text)):continue
        seen[key]={'name':name,'kind':kind,'parent':parent,'system':system,'text':text,'order':str(row.get('designation') or '')}
    return list(seen.values())


def sections(text):
    """{'Ship': [...], 'Ground Vehicle': [...], 'Hand': [...], 'Harvestables': [...], 'Creatures': [...]} from a location text. Pure."""
    out={};now=None
    for line in str(text).splitlines():
        line=line.strip()
        if (head:=re.match(r'Potential (.+?)(?: Mineables)?\s*:?$',line)):now=head[1];out.setdefault(now,[]);continue
        if not line:now=None if out.get(now) else now
        elif now and len(line)<=60:out[now].append(line)
    return out


def children_reply(rows,kind,at):
    want=squash(at);system=next((s for s in SYSTEMS if squash(s)==want or squash(s)+'system'==want),None)
    body=next((r for r in rows if r['kind'] in ('planet','moon') and squash(r['name'])==want),None)
    if system is None and body is None:return None
    plural={'city':'cities'}.get(kind,kind+'s')
    if body is not None:
        found=[r for r in rows if r['kind']==kind and r['parent']==body['name']]
        if kind=='planet':
            return None
        if kind=='station':   # Lagrange stations belong to the star in the records; their name or text says whose they are
            text=re.compile(r'(?:Lagrange point of|above|orbiting) '+re.escape(body['name'])+r'\b')
            found+=[r for r in rows if r['kind']=='station' and r not in found and text.search(r['text'])]
        where=body['name']
        if not found:return f'My records list no {plural} for {where}.'
    else:
        found=[r for r in rows if r['kind']==kind and r['system']==system];where=system
        if not found:return f'My records list no {plural} in {system}.'
    found.sort(key=lambda r:(r['order'].casefold() if kind in ('planet','moon') else '',r['name'].casefold()))
    count=len(found);label=plural if count!=1 else kind
    if kind=='moon' and body is None:
        groups={}
        for r in found:groups.setdefault(r['parent'],[]).append(r['name'])
        note=''
        if 'Pyro IV' in {r['name'] for r in rows if r['parent']=='Pyro V'} and system=='Pyro':note=' Pyro IV circles Pyro V too, but counts as a planet.'
        return f'{where} has {count} {label}. '+' '.join(f'Around {p}: {join(n)}.' for p,n in groups.items())+note
    names=[r['name'] for r in found]
    text=f'{where} has {count} {label}: {join(names[:LISTED])}'+(f', and {count-LISTED} more' if count>LISTED else '')+'.'
    if kind=='planet' and system=='Nyx':text+=' Not all of them can be visited yet.'
    if kind=='moon' and where=='Pyro V' and any(r['name']=='Pyro IV' for r in rows):text+=' The planet Pyro IV circles it as well.'
    return text


def spots(rows):
    """{folded name: (name, {section: [(place, caves only)]})} for everything the planet and moon texts list."""
    out={}
    for row in rows:
        if row['kind'] not in ('planet','moon'):continue
        for section,items in sections(row['text']).items():
            for item in items:
                name=re.sub(r'\s*\([^()]*\)$','',item).strip();caves='cave' in item.casefold()
                entry=out.setdefault(fold(name),(name,{}))
                entry[1].setdefault(section,[]).append((row['name'],row['system'],caves))
    return out


def match(found,words):
    want=fold(words)
    if not want:return None
    if want in found:return found[want]
    close=[v for k,v in found.items() if want in (k.rstrip('s'),k+'s') or len(want)>=5 and re.search(r'\b'+re.escape(want.rstrip('s'))+r's?\b',k)]
    return close[0] if len(close)==1 else None


def spot_reply(entry):
    name,by=entry;lines=[]
    ways=[(how,by[k]) for k,how in METHODS if k in by]+[('to pick up',by[k]) for k in ('Harvestables',) if k in by]+[('living there',by[k]) for k in ('Creatures',) if k in by]
    for how,where in ways:
        systems=[]
        for system in SYSTEMS:
            names=[p for p,s,_ in where if s==system]
            if names:systems.append(f'{join(names)} in {system}')
        lines.append(f'{name}, {how}: '+'; '.join(systems)+'.'+(' Look in caves.' if all(c for *_,c in where) else ''))
    if any(k in by for k in ('Ship','Ground Vehicle','Hand')):lines.append('That is what may turn up on planets and moons. Asteroid fields are not in my lists.')
    return '\n'.join(lines)


def at_reply(rows,at):
    body=next((r for r in rows if r['kind'] in ('planet','moon') and squash(r['name'])==squash(at)),None)
    if body is None:return None
    found=sections(body['text'])
    if not any(found.values()):return f"My records list nothing to mine or pick up on {body['name']}."
    lines=[f'On {body["name"]} you may find:']
    for key,label in (('Ship','With a mining ship'),('Ground Vehicle','With a ground vehicle'),('Hand','By hand'),('Harvestables','To pick up'),('Creatures','Creatures')):
        if found.get(key):lines.append(f'{label}: {join(list(dict.fromkeys(re.sub(r'\(caves(?: only)?\)','(in caves)',i,flags=re.I) for i in found[key])))}.')
    return '\n'.join(lines)


def prices(db,names):
    """[(best sell price, ore)] from the saved commodity prices, refined and raw apart. Empty when none were saved."""
    out=[]
    for commodity,(_,raw) in commodity_rows(db).items():
        if fold(re.sub(r'\([^()]*\)','',commodity)) not in names:continue
        try:rows=json.loads(raw)
        except ValueError:continue
        best=max((r['price_sell'] for r in rows if isinstance(r,dict) and positive(r.get('price_sell'))),default=None) if isinstance(rows,list) else None
        if best:out.append((best,commodity))
    return sorted(out,key=lambda r:(-r[0],r[1]))


def worth_reply(db,found,one=None):
    ores={k:v for k,v in found.items() if set(v[1])&{'Ship','Ground Vehicle','Hand'}}
    if one is not None and fold(one[0]) not in ores:return None
    ranked=prices(db,set(ores));missing="I don't have saved ore prices yet, so I can't rank what pays best. Knowledge sync fills them in over time, or type /prices with the ore's name."
    if one is not None:
        name=one[0];mine=[r for r in ranked if fold(re.sub(r'\([^()]*\)','',r[1]))==fold(name)]
        if not mine:return f"I don't have a saved price for {name} yet, so I can't say what it pays.\n"+spot_reply(one)
        place=ranked.index(mine[0])+1
        return f'{mine[0][1]} sells for up to {money(mine[0][0])} per SCU. That is number {place} of the {len(ranked)} ores I have prices for.\n'+spot_reply(one)
    if not ranked:return missing
    top=ranked[:4];first=ores[fold(re.sub(r'\([^()]*\)','',top[0][1]))]
    return ('By the best saved price per SCU: '+'; '.join(f'{n} {money(p)}' for p,n in top)+'. How rare and how hard to break the rocks are is not counted.\n'+spot_reply(first))


def shop_reply(db,words):
    """Where a shop with this name stands, from the item records' price reports."""
    want=squash(words)
    from .shop_ask import _patch,kind
    if len(want)<5 or kind(words):return None   # "armor" is a kind of gear: shop_ask's question
    from .item_value import source_line,text
    found={};latest=''
    sql="SELECT body FROM records WHERE category GLOB 'items_*' AND instr(lower(body),?)>0 AND "+CURRENT+" LIMIT 20000"
    first=max(re.findall(r"[a-z0-9]+",words.casefold()),key=len)
    def saved():
        ready=ready_records.group(db,'items_')
        if ready is not None:
            for _,_,_,row in ready[:20000]:yield row
            return
        for raw, in db.execute(sql,(first,)):
            if '"purchase"' not in raw:continue
            try:yield json.loads(raw)
            except ValueError:continue
    for row in saved():
        listed=row.get('uex_prices') if isinstance(row,dict) else None;listed=listed.get('purchase') if isinstance(listed,dict) else None
        for q in listed if isinstance(listed,list) else []:
            if not isinstance(q,dict):continue
            name=text(q.get('terminal_name'),200);place=q.get('starmap_location') if isinstance(q.get('starmap_location'),dict) else {}
            if not name or not squash(name.split(' - ')[0]).startswith(want):continue
            version=str(q.get('game_version') or '')
            if _patch(version)>_patch(latest):latest=version;found={}
            if version==latest and text(place.get('name')):found.setdefault((place['name'],text(place.get('star_system_name')) or ''),(name.split(' - ')[0].strip(),str(q.get('date_updated') or '')[:10]))
    if not found:
        # Saved price feeds can omit this Lorville shop. Its address says nothing about current stock.
        if want in ('tammanyandsons','tammanysons'):
            return "Tammany and Sons is in Lorville on Hurston. I have no current terminal listings to confirm its stock."
        return None
    shop=min((n for n,_ in found.values()),key=len)
    groups=[]
    for system in dict.fromkeys((*SYSTEMS,*(s for _,s in found))):
        names=sorted(p for p,s in found if s==system)
        if names:groups.append(join(names[:6]+([f'{len(names)-6} more'] if len(names)>6 else []))+(f' in {system}' if system else ''))
    return f'{shop} is at '+'; '.join(groups)+'.\n'+source_line((latest,max(d for _,d in found.values()))).replace('Prices are','From').replace(' Check the terminal in game.','').strip()


def parse(question):
    """The kind of place question and its words, or None. Pure."""
    t=clean(question)
    if not t or t.startswith('/') or len(t)>160:return None
    t=re.sub(r'\s+(?:please|right now|again|nexus)$','',LEAD.sub('',t,count=1).strip(' ,'))
    for kind,pattern in CHILDREN:
        if m:=pattern.fullmatch(t):return 'children',kind,m['at'].strip()
    if m:=FAR.fullmatch(t):return 'far',(m['a'] or m['c']).strip(),(m['b'] or m['d']).strip()
    if WORTH.fullmatch(t):return 'worth',None,None
    if m:=ONE_WORTH.fullmatch(t):return 'worth',(m['x'] or m['y']).strip(),None
    if m:=WHAT.fullmatch(t):return 'at',m['at'].strip(),None
    if m:=FIND.fullmatch(t):return 'find',re.sub(r'^(?:the|an?|some|any) ','',m['x'].strip()),t
    if m:=SHOP.fullmatch(t):return 'shop',m['x'].strip(),None
    return None


def reply(kb,question):
    """The answer, or None when text is no such question or names nothing the records know."""
    ask=parse(question)
    if ask is None:return None
    what,a,b=ask
    try:
        with kb.connect() as db:
            if what=='shop':   # "how do i get to Hurston" means the planet, not a shop with its name in it
                return None if any(squash(r['name'])==squash(a) for r in places(db)) else shop_reply(db,a)
            rows=places(db)
            if not rows:return None
            if what=='children':return children_reply(rows,a,b)
            if what=='at':
                answer=at_reply(rows,a)
                if answer is None and squash(a)=='green' and any(r['name']=='microTech' and r['order']=='Stanton IV' for r in rows):
                    return "Green shares the Stanton IV designation with microTech in older data. I can't verify a separate mining list for Green. Did you mean microTech?"
                return answer
            if what=='far':
                known=[next((r['name'] for r in rows if squash(r['name'])==squash(x)),None) for x in (a,b)]
                return f"I have no distance between {known[0]} and {known[1]} in my records. Set one as your destination in the starmap to see it." if all(known) else None
            found=spots(rows)
            if what=='worth':
                one=match(found,a) if a else None
                return None if a and one is None else worth_reply(db,found,one)
            entry=match(found,a)
            return spot_reply(entry) if entry else shop_reply(db,a) if b.startswith('where') else None
    except (sqlite3.Error,ValueError,TypeError,KeyError,AttributeError) as exc:   # damaged local data must not break the conversation
        return f'I could not read the saved locations ({type(exc).__name__}). Try refreshing knowledge in Diagnostics.'
