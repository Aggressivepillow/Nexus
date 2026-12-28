"""Casual "can I sell this?" / "what is it worth?" answers from local data only (owner request 2026-12-20).

Read-only and offline: item and ship prices come from the UEX quotes stored inside Star Citizen Wiki records
(uex_prices), commodity prices from the local market cache that knowledge sync fills. Nothing is fetched here.
parse() recognises the question; reply() writes a short, speakable answer. Prices are community reports.
"""
from .superseded import CURRENT
import json
import math
import re
import sqlite3
import time

MAX_BYTES=16*1024*1024
FOLLOWUP_SECONDS=300
LAST={'name':None,'at':0.0}   # last item answered, in memory only, so "can I sell it?" works as a follow-up

LEAD=re.compile(r"^(?:(?:hey|hi|yo|ok|okay|so|um|uh|and|right|alright|quick question)\b[, ]*)*(?:(?:nexus|co-?pilot)\b[, ]*)?"
                r"(?:(?:hey|so|ok|okay)\b[, ]*)*(?:(?:do|would) you (?:happen to )?know |(?:can|could) you tell me |tell me |any idea |you know |i wonder )?")
# (mode, strong, pattern). Strong patterns always answer, even when nothing matches the name.
PATTERNS=tuple((m,s,re.compile(p)) for m,s,p in (
    ('sell',True,r"(?:can|could|should) (?:i|we) sell (?P<x>.+?)(?: (?:anywhere|here|somewhere|to (?:a )?shops?|to (?:a )?vendors?|for (?:money|cash|auec|credits)|in game))*"),
    ('sell',True,r"(?:where|who) (?:can|could|do|should|would) (?:i|we) sell (?P<x>.+?)(?: (?:at|to))?"),
    ('sell',True,r"(?:where|who) (?:buys|will buy|would buy|takes|will take) (?P<x>.+?)"),
    ('sell',True,r"(?:is|are) (?P<x>.+?) (?:sellable|worth selling)"),
    ('sell',True,r"can (?P<x>.+?) be sold(?: anywhere)?"),
    ('sell',True,r"(?:what is |where is )?(?:the )?best (?:place|spot|shop|terminal) to sell (?P<x>.+?)"),
    ('sell',True,r"(?:what is |where is )?(?:the )?best price (?:for|on) (?P<x>.+?)"),
    ('value',True,r"(?:what|how much) (?:is|are) (?P<x>.+?) worth(?: (?:now|these days|right now|today))?"),
    # Indirect word order after "do you know ...": "what this item is worth", "if I can sell it", "where I can sell it".
    ('value',True,r"(?:what|how much) (?!(?:is|are|does|do|will|would|can|could) )(?P<x>.+?) (?:is|are) (?:worth|going for|selling for)"),
    ('value',True,r"(?:what|how much) (?!(?:is|are|does|do|will|would|can|could) )(?P<x>.+?) (?:sells|sell|goes|go) for"),
    ('sell',True,r"(?:if|whether|where|who) (?:i|we) (?:can|could|should) sell (?P<x>.+?)(?: (?:anywhere|here|somewhere|at|to))?"),
    ('sell',True,r"(?:if|whether) (?P<x>.+?) (?:can be sold|is sellable|sells)"),
    ('value',True,r"(?:is|are) (?P<x>.+?) worth (?:anything|much|a lot|money|something)"),
    ('value',True,r"how much (?:does|do|will|would|can|could) (?P<x>.+?) (?:sell|go|fetch) for"),
    ('value',True,r"how much (?:can|could|will|would|do) (?:i|we) get for (?P<x>.+?)"),
    ('value',True,r"what (?:does|do|will|would|can) (?P<x>.+?) (?:sell|go) for"),
    ('value',True,r"what is (?:the )?(?:value|price|worth|cost) of (?P<x>.+?)"),
    ('value',True,r"(?:value|price) (?:of|for|check on) (?P<x>.+?)"),
    ('value',True,r"(?:value|price) check (?P<x>.+?)"),
    ('buy',True,r"how much (?:does|do|would|will) (?P<x>.+?) cost"),
    ('buy',True,r"what (?:does|do|would) (?P<x>.+?) cost"),
    ('rent',False,r"how much (?:does it cost|is it|would it cost|do i pay)? ?to rent (?P<x>.+?)"),
    ('rent',False,r"(?:where|how) (?:can|could|do|should) (?:i|we) rent (?P<x>.+?)"),
    ('buy',False,r"how much (?:does it cost|is it|would it cost)? ?to buy (?P<x>.+?)"),
    ('buy',False,r"(?:where|how) (?:can|could|do|should) (?:i|we) buy (?P<x>.+?)"),
    ('buy',False,r"where (?:do|can) (?:they|you) sell (?P<x>.+?)"),
    ('buy',False,r"(?:who sells|where (?:do|can) (?:i|we) get(?= the )) (?P<x>(?!.*blueprint).+?)"),
    ('value',False,r"how much (?:is|are) (?P<x>.+?)"),
))
ARTICLES=re.compile(r"^(?:(?:a|an|the|my|this|that|these|those|some|any|our|one|of|all)\s+)+")
TRAIL=re.compile(r"(?:\s+(?:here|then|now|again|right now|anymore|at all|in game|please|nexus|co-?pilot|i (?:just )?(?:found|looted|got|have|picked up)|i'm holding|i am holding|in my (?:hand|hands|inventory|backpack)))+$")
PRONOUNS={'it','this','that','them','they','these','those','item','this item','that item','thing','this thing','that thing','stuff','loot','one',
          'this one','that one','gun','this gun','weapon','this weapon','armor','this armor','these items','items','things'}


def clean(text):
    if not isinstance(text,str) or len(text)>300 or any(ord(c)<32 for c in text):return ''
    t=text.casefold().replace('\u2019',"'")
    t=re.sub(r"\bwhat's\b",'what is',t);t=re.sub(r"\bwhere's\b",'where is',t);t=re.sub(r"\bhow's\b",'how is',t)
    t=re.sub(r"\bwhats\b",'what is',t)
    return ' '.join(t.strip().rstrip('.?!').split())


def parse(text):
    """(mode, item words, strong) for a casual value/sell/buy question, else None. Item words '' mean 'this'/'it'."""
    t=clean(text)
    if not t or t.startswith('/'):return None
    t=LEAD.sub('',t,count=1).strip(' ,')
    for mode,strong,pattern in PATTERNS:
        m=pattern.fullmatch(t)
        if not m:continue
        x=TRAIL.sub('',ARTICLES.sub('',m['x'].strip(' ,"\''))).strip(' ,"\'')
        if x.endswith(' worth'):continue
        if not x or x in PRONOUNS:
            # "where can I buy armor" asks for a shop, not about the last item talked about.
            if x and mode in ('buy','rent') and x not in ('it','this','that','them','they') and not re.search(r'\b(?:this|that|these|those|my)\b',m['x']):return None
            return mode,'',strong
        if x in ('ship','ships','new ship','vehicle','vehicles','gem','gems','ore','ores','minerals'):return None   # a kind of thing, not the Starfarer Gemini or ship armor
        if len(x)>80 or re.search(r'\b(?:i|me|my ship|we|you|fuel|time|left|long|far)\b',x) and not strong:return None
        return mode,x,strong
    return None


# Records say Quantainium and pilots (and Whisper) say Quantanium; RMC and CMAT are how everyone says the salvage goods.
SPELLING={'quantanium':'quantainium','quantainum':'quantainium','quantinium':'quantainium'}
SHORT={'rmc':'recycled material composite','cmat':'construction materials','cmats':'construction materials'}
COMMODITIES=frozenset(('quantainium','gold','titanium','laranite','agricium','bexalite','taranite','borase','beryl','hephaestanite','copper','iron','tungsten','diamond',
                       'corundum','quartz','aluminum','recycled material composite','construction materials','medical supplies','stims','scrap','waste'))
# A query with one of these means the item, not the ship it is made for.
SHIP_ITEM=re.compile(r'\b(?:armou?r|paints?|liver(?:y|ies)|skins?|models?|posters?|plush\w*|turrets?|racks?|coolers?|shields?|thrusters?|tanks?|modules?)\b')


def words(text):
    return [SPELLING.get(w,w) for w in re.split(r'[^0-9a-z]+',text.casefold()) if w]


def plural(w):
    return w[:-1] if len(w)>3 and w.endswith('s') and not w.endswith('ss') else w


def match_score(query,name):
    """None when the name does not contain every query word, else a rank (lower is better)."""
    q=[plural(w) for w in words(query)];n=[plural(w) for w in words(name)]
    if not q or not all(w in n for w in q):return None
    joined=' '.join(n)
    return (0 if joined==' '.join(q) else 1, len(n)-len(q), len(name))


def find_name(names,query):
    """Best names for the query: ([best], others). Exact match wins; else every query word must appear."""
    scored=sorted((s,n) for n in names if (s:=match_score(query,n)) is not None)
    if not scored:return [],[]
    best=[n for s,n in scored if s[:2]==scored[0][0][:2]]
    return best,[n for s,n in scored if n not in best]


def like_terms(query):
    q=words(query)[:6]
    return ' AND '.join(['lower(name) LIKE ?']*len(q)),['%'+plural(w).replace('quantainium','quanta%nium')+'%' for w in q]


def item_names(db,query):
    where,params=like_terms(query)
    if not where:return {}
    out={}
    for rowid,name,category in db.execute(f"SELECT rowid,name,category FROM records WHERE category GLOB 'items_*' AND {where} AND {CURRENT} ORDER BY rowid DESC LIMIT 2000",params):
        if isinstance(name,str):out.setdefault(name,(rowid,category))   # newest stored record per name
    return out


def ship_names(db,query):
    where,params=like_terms(query)
    if not where:return {}
    out={}
    for rowid,name,category in db.execute(f"SELECT rowid,name,category FROM records WHERE category IN ('ships','vehicles') AND {where} AND {CURRENT} ORDER BY rowid DESC LIMIT 500",params):
        if isinstance(name,str):out.setdefault(name,(rowid,category))
    try:
        from .ship_aliases import resolve
        canonical=resolve(db,query)
        if canonical:
            rows=db.execute("SELECT rowid,category FROM records WHERE category IN ('ships','vehicles') AND name=? AND "+CURRENT+" ORDER BY rowid DESC LIMIT 20",(canonical,)).fetchall()
            if len(rows)>1:
                from .ship_catalog import standard
                found=[(r,b) for r in rows if (b:=body(db,r[0])) is not None];chosen=standard([b for _,b in found])
                rows=[r for r,b in found if b is chosen] or rows
            if rows:out={canonical:tuple(rows[0])}
    except ValueError:pass
    return out


def ship_family(db,query):
    from .ship_aliases import family,resolve
    try:
        if resolve(db,query):return []
    except ValueError:pass
    return family([n for n, in db.execute("SELECT DISTINCT name FROM records WHERE category='ships' LIMIT 10001")],query)


def commodity_rows(db):
    from .community_cache import tables
    tables(db)
    return {c:(f,b) for c,f,b in db.execute('SELECT commodity,fetched,body FROM market_cache LIMIT 600')}


def commodity_catalog(db):
    return {n for n, in db.execute("SELECT DISTINCT name FROM records WHERE category IN ('commodities','commodities_index','commodities_details') LIMIT 5000") if isinstance(n,str)}


def body(db,rowid):
    row=db.execute('SELECT body FROM records WHERE rowid=?',(rowid,)).fetchone()
    if not row or len(row[0].encode('utf-8'))>MAX_BYTES:return None
    try:value=json.loads(row[0])
    except ValueError:return None
    return value if isinstance(value,dict) else None


def item_body(db,name,rowid,category):
    """The stored record for an item name. Some names are stored twice, once without any price: the priced one answers."""
    first=body(db,rowid)
    if first is None or first.get('uex_prices') and any(quotes(first,k)[0] for k in ('price_buy','price_sell')):return first
    for other, in db.execute('SELECT rowid FROM records WHERE category=? AND name=? AND rowid<>? AND '+CURRENT+' ORDER BY rowid DESC LIMIT 8',(category,name,rowid)):
        record=body(db,other)
        if record is not None and any(quotes(record,k)[0] for k in ('price_buy','price_sell')):return record
    return first


def money(v):
    return f'{v:,.2f} aUEC' if v<1000 and v!=int(v) else f'{v:,.0f} aUEC'


def positive(v):
    return type(v) in (int,float) and math.isfinite(v) and 0<v<=1e12


def text(v,limit=100):
    return v.strip() if isinstance(v,str) and 1<=len(v.strip())<=limit and not any(ord(c)<32 for c in v) else None


def place(q):
    loc=q.get('starmap_location') if isinstance(q.get('starmap_location'),dict) else {}
    system=text(loc.get('star_system_name'))
    return text(q.get('terminal_name'),200) or 'unknown terminal',system


def quotes(record,key):
    """Positive UEX quotes for record[key] ('price_buy'/'price_sell'/'price_rent') on the newest reported patch."""
    raw=record.get('uex_prices')
    if not isinstance(raw,dict):return [],None
    rows=[q for part in ('purchase','rental','sell') for q in (raw.get(part) if isinstance(raw.get(part),list) else [])[:2000] if isinstance(q,dict)]
    versions=sorted({q['game_version'] for q in rows if text(q.get('game_version'),64)})
    if not versions:return [],None
    newest=max(versions,key=lambda v:[int(p) if p.isdigit() else 0 for p in re.split(r'[^0-9]+',v) if p])
    seen={};dates=[]
    for q in rows:
        if q.get('game_version')!=newest or not positive(q.get(key)):continue
        terminal,system=place(q);seen.setdefault((terminal,system),q[key])
        if text(q.get('date_updated'),64):dates.append(q['date_updated'][:10])
    return sorted(((p,t,s) for (t,s),p in seen.items()),key=lambda r:(r[0],r[1])),(newest,max(dates) if dates else None)


def where(t,s):
    return f'{t} ({s})' if s and s.casefold() not in t.casefold() else t


def source_line(info,what='UEX community reports'):
    if not info:return ''
    patch,date=info
    return f'Prices are {what} for patch {patch.split("-")[0]}'+(f', last seen {date}' if date else '')+'. Check the terminal in game.'


def item_reply(mode,name,record):
    sells,info=quotes(record,'price_sell');buys,binfo=quotes(record,'price_buy')
    info=info or binfo;lines=[]
    if mode=='sell' or sells:
        if sells:
            best=sorted(sells,key=lambda r:-r[0])
            lines.append((f'Yes, shops buy the {name}. Best reported price is ' if mode=='sell' else f'The {name} sells for up to ')+f'{money(best[0][0])} at {where(best[0][1],best[0][2])}.')
            if len(best)>1:lines.append('Also: '+'; '.join(f'{where(t,s)} {money(p)}' for p,t,s in best[1:3])+'.')
        else:
            lines.append(f'No shop is reported to buy the {name} back, so you would have to trade it to another player.')
    if buys:
        low,high=buys[0][0],max(p for p,_,_ in buys)
        cost=f'{money(low)}' if low==high else f'{money(low)} to {money(high)}'
        if mode=='buy':lines.insert(0,f'The {name} costs {cost} new. Cheapest is {where(buys[0][1],buys[0][2])}.')
        else:lines.append(f'New in shops it costs {cost}'+(f', cheapest at {where(buys[0][1],buys[0][2])}.' if len(buys)>1 else f' at {where(buys[0][1],buys[0][2])}.'))
    if not sells and not buys:
        loot=' It shows up as loot.' if record.get('is_lootable') is True else ''
        craft=' It can be crafted.' if record.get('is_craftable') is True else ''
        lines=[f"I don't have any shop price for the {name}. No terminal reports buying or selling it, so it's likely loot, a reward or a pledge item.{loot}{craft}"]
        if mode!='sell':lines.append('Players set the price in trades, so ask around.')
        return '\n'.join(lines)
    return '\n'.join(lines+[source_line(info)])


def ship_reply(mode,name,record):
    buys,info=quotes(record,'price_buy');rents,rinfo=quotes(record,'price_rent');lines=[]
    if mode=='sell':lines.append(f"You can't sell the {name} for aUEC in game. Ships can only be melted on the RSI website for store credit.")
    if mode=='rent' and not rents:lines.append(f'No terminal reports renting out the {name}.')
    if buys:lines.append(f'{"To buy, it" if mode=="rent" else f"The {name}" if not lines else "In game it"} costs {money(buys[0][0])}'+(f' at {where(buys[0][1],buys[0][2])}.' if len(buys)<=1 else f', cheapest at {where(buys[0][1],buys[0][2])}.'))
    elif mode!='sell':lines.append(f'No shop reports selling the {name} for aUEC right now.')
    if rents:lines.insert(0 if mode=='rent' else len(lines),(f'You can rent the {name} from' if mode=='rent' else 'Rental from')+f' {money(rents[0][0])} at {where(rents[0][1],rents[0][2])}.')
    msrp=record.get('msrp')
    if positive(msrp):lines.append(f'Pledge price is ${msrp:,.2f} on RSI.')
    tail=source_line(info or rinfo)
    return '\n'.join(lines+([tail] if tail else []))


def commodity_reply(mode,name,fetched,raw,now):
    try:rows=json.loads(raw)
    except ValueError:rows=[]
    rows=[r for r in rows if isinstance(r,dict)] if isinstance(rows,list) else []
    sells=sorted(((r['price_sell'],text(r.get('terminal_name'),200) or 'unknown terminal',text(r.get('star_system_name'))) for r in rows if positive(r.get('price_sell'))),key=lambda r:-r[0])
    buys=sorted(((r['price_buy'],text(r.get('terminal_name'),200) or 'unknown terminal',text(r.get('star_system_name'))) for r in rows if positive(r.get('price_buy'))))
    lines=[]
    if mode in ('sell','value'):
        if sells:
            lines.append((f'Yes, {name} sells. Best reported price is ' if mode=='sell' else f'{name} sells for up to ')+f'{money(sells[0][0])} per SCU at {where(sells[0][1],sells[0][2])}.')
            if len(sells)>1:lines.append('Also: '+'; '.join(f'{where(t,s)} {money(p)}' for p,t,s in sells[1:3])+'.')
        else:lines.append(f'No terminal in my saved prices buys {name}.')
    if buys and (mode=='buy' or not sells):lines.append(f'You can buy it for {money(buys[0][0])} per SCU at {where(buys[0][1],buys[0][2])}.')
    age=max(0,now-fetched) if type(fetched) in (int,float) and math.isfinite(fetched) else None
    ago='' if age is None else f' saved {age/60:.0f} minutes ago' if age<5400 else f' saved {age/3600:.0f} hours ago' if age<172800 else f' saved {age/86400:.0f} days ago'
    patches=sorted({r['game_version'] for r in rows if text(r.get('game_version'),64)})
    lines.append(f'UEX community prices{ago}'+(f', patch {patches[-1].split("-")[0]}' if patches else '')+'. Check stock and demand at the terminal.')
    return '\n'.join(lines)


CARGO=re.compile(r"(?:cargo|goods|commodit(?:y|ies)|trade goods)(?: (?:in|at|on|near|around) (?:the )?(?P<at>[\w' .-]{2,40}))?")


def cargo_reply(cache,at):
    """Where cargo in general sells: the terminals that buy the most different goods, from the saved commodity prices."""
    want=re.sub(r'[^0-9a-z]','',(at or '').casefold()).removesuffix('system');found={}
    for name,(_,raw) in cache.items():
        try:rows=json.loads(raw)
        except ValueError:continue
        for r in rows if isinstance(rows,list) else []:
            if not isinstance(r,dict) or not positive(r.get('price_sell')):continue
            terminal,system=text(r.get('terminal_name'),200),text(r.get('star_system_name'))
            if not terminal or want and want!=(system or '').casefold() and (want in ('stanton','pyro','nyx') or want not in re.sub(r'[^0-9a-z]','',terminal.casefold())):continue
            found.setdefault((terminal,system),set()).add(name)
    if not found:return ('No saved price shows a terminal that buys cargo'+(f' at {at.title()}' if at else '')+'. ' if cache else "I don't have saved cargo prices yet. ")+'Name the goods and I can look for a buyer, for example: where can I sell titanium.'
    best=sorted(found.items(),key=lambda f:(-len(f[1]),f[0][0]))[:4]
    return 'These terminals buy the most kinds of cargo: '+'; '.join(f'{where(t,s)} ({len(n)})' for (t,s),n in best)+'.\nTell me what you carry and I can find who pays most. From saved UEX community prices.'


LOAD=re.compile(r'(?P<n>\d{1,3}(?:,\d{3})+|\d{1,6}(?:\.\d+)?) ?(?:scu|s c u)(?: of)? (?P<what>.{2,60})')


def load_reply(cache,what,count,now):
    """What a load would sell for: "what is 30 SCU of RMC worth". None when no saved price names the goods."""
    count=float(count.replace(',',''))
    best,_=find_name(cache,SHORT.get(what,what))
    if not best or match_score(SHORT.get(what,what),best[0])[0]:
        goods=SHORT.get(what,what)
        return f"I don't have a saved price for {goods} yet, so I can't value the load. Knowledge sync fills them in over time." if ' '.join(words(goods)) in COMMODITIES else None
    if not count>0:return None
    name=best[0];fetched,raw=cache[name];rows=json.loads(raw)
    sells=sorted(((r['price_sell'],text(r.get('terminal_name'),200) or 'unknown terminal',text(r.get('star_system_name'))) for r in (rows if isinstance(rows,list) else []) if isinstance(r,dict) and positive(r.get('price_sell'))),key=lambda r:-r[0])
    if not sells:return f'No terminal in my saved prices buys {name}.'
    price,terminal,system=sells[0];tail=commodity_reply('value',name,fetched,raw,now).splitlines()[-1]
    return f'{count:g} SCU of {name} would sell for about {money(price*count)} at {where(terminal,system)}, at {money(price)} per SCU. The terminal may not take it all.\n{tail}'


def lookup(kb,mode,query,*,now=None):
    """(reply, matched name) or (None, None) when nothing local matches the words."""
    now=time.time() if now is None else now;query=SHORT.get(query,query)
    with kb.connect() as db:
        cache=commodity_rows(db)
        best,_=find_name(cache,query)
        if best and match_score(query,best[0])[0]==0:
            fetched,raw=cache[best[0]];return commodity_reply(mode,best[0],fetched,raw,now),best[0]
        items=item_names(db,query);ibest,iothers=find_name(items,query)
        # "What's Quantanium worth" is about the ore, not the water bottle or crate named after it.
        if ' '.join(words(query)) in COMMODITIES and ibest and match_score(query,ibest[0])[0]:ibest,iothers=[],[]
        if ibest and match_score(query,ibest[0])[0]==0:
            record=item_body(db,ibest[0],*items[ibest[0]])
            if record is not None:return item_reply(mode,ibest[0],record),ibest[0]
        if mode in ('buy','value') and not SHIP_ITEM.search(query) and (kin:=ship_family(db,query)):   # "how much is a Cutlass", not its paints
            return 'Which one: '+', '.join(kin[:8])+'?',None
        ships=ship_names(db,query);sbest,_=find_name(ships,query)
        if len(ships)==1 and not sbest:sbest=list(ships)
        # The ship's own name means the ship, not its armor plates or paint ("how much does an Avenger Titan cost").
        from .ship_aliases import stem
        whole=bool(sbest) and not SHIP_ITEM.search(query) and any((match_score(said,query) or (1,))[0]==0 for said in (re.sub(r'^misc ','',sbest[0].casefold()),stem(sbest[0])))
        if mode=='rent' and not sbest:return None,None   # only ships are rented
        if sbest and (len(sbest)==1 or match_score(query,sbest[0])[0]==0) and (whole or not ibest):
            record=body(db,ships[sbest[0]][0])
            if record is not None:return ship_reply(mode,sbest[0],record),sbest[0]
        if best:
            fetched,raw=cache[best[0]];return commodity_reply(mode,best[0],fetched,raw,now),best[0]
        if ibest:
            if len(ibest)>1:
                options=ibest[:3]
                return 'Which one? '+(', '.join(options[:-1])+' or '+options[-1])+'?',None
            record=item_body(db,ibest[0],*items[ibest[0]])
            if record is not None:
                reply=item_reply(mode,ibest[0],record)
                if iothers:reply+=f'\n{len(iothers)} other variant'+('s' if len(iothers)!=1 else '')+' share that name; say the full name for a different one.'
                return reply,ibest[0]
        catalog=commodity_catalog(db)|{c.capitalize() for c in COMMODITIES};cbest,_=find_name(catalog,query)
        if cbest:
            return (f"{cbest[0]} is a trade commodity, but I don't have saved prices for it yet. Knowledge sync fills them in over time, "
                    f'or type /prices {cbest[0]} to look it up now.'),cbest[0]
    return None,None


def reply(kb,text,*,now=None):
    """The answer to a casual value question, or None when text is not one (or a weak one with no local match)."""
    from .shop_ask import reply as shops   # a kind of gear or a place: "where can I buy armor", "what can I buy at Area18"
    listed=shops(kb,text)
    if listed is not None:return listed
    parsed=parse(text)
    if parsed is None:return None
    mode,query,strong=parsed
    now=time.time() if now is None else now
    if not query:
        if LAST['name'] and 0<=now-LAST['at']<=FOLLOWUP_SECONDS:query=LAST['name']
        else:return ("Which item? I can't see what you're holding, so say its name, "
                     "for example: what's a P4-AR worth, or can I sell Quantanium.")
    if mode=='sell' and (cargo:=CARGO.fullmatch(query)):
        try:
            with kb.connect() as db:return cargo_reply(commodity_rows(db),cargo['at'])
        except (sqlite3.Error,ValueError,TypeError,KeyError) as exc:return f'I could not read the local price data ({type(exc).__name__}). Try refreshing knowledge in Diagnostics.'
    if mode in ('sell','value') and (load:=LOAD.fullmatch(query)):
        try:
            with kb.connect() as db:found=load_reply(commodity_rows(db),load['what'],load['n'],now)
        except (sqlite3.Error,ValueError,TypeError,KeyError) as exc:return f'I could not read the local price data ({type(exc).__name__}). Try refreshing knowledge in Diagnostics.'
        if found is not None:return found
    try:answer,name=lookup(kb,mode,query,now=now)
    except (sqlite3.Error,ValueError,TypeError,KeyError) as exc:   # damaged local data must not break the conversation
        return f'I could not read the local price data ({type(exc).__name__}). Try refreshing knowledge in Diagnostics.'
    if answer is None:
        if not strong:return None
        return (f"I don't know an item called {query} yet. Check the name, or refresh knowledge in Diagnostics if it's new this patch.")
    if name:LAST.update(name=name,at=now)
    return answer
