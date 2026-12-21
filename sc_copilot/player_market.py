"""Trading with other players: your own deals, what players ask on UEX, and planning a money transfer (owner request 2026-12-21).

The game has no player market or price list, so this uses the two honest sources there are: the deals you record, and
UEX's marketplace averages, which are asking prices from player listings. UEX is asked only when you type /player-price
(one public GET without an account, same host as /prices) and the answer is kept for later offline questions. The send
limits come from player reports after Alpha 4.8.1 (June 2026); CIG published no figures, and the reply says so.
"""
import json
import math
import re
import statistics
import time
import urllib.request
from urllib.parse import urlencode

from .player_tools import label

HELP='/deal-add sold or bought | item | quantity | total aUEC | optional player or note; /deals [item]; /deal-remove number; /player-price item (internet); /transfer-plan amount'
URL='https://api.uexcorp.uk/2.0/marketplace_prices_averages'
MAX_DEALS=5000;SAFE_TRANSFER=995_000;DAILY=20_000_000
TIERS=('no quality','quality 1 to 499','quality 500 to 599','quality 600 to 699','quality 700 to 799','quality 800 to 899','quality 900 to 949','quality 950 to 1000')
AMOUNT=r"(?P<amount>\d[\d,. ]*\d|\d)\s*(?P<scale>k|thousand|grand|m|mil|million)?\s*(?:a?uec|credits?)?"
SOLD=re.compile(r"^(?:i )?(?:just |have )?(?P<side>sold|bought) (?P<item>.{2,80}?) (?:to|from) (?P<who>(?:a|an|another|some) (?:other )?(?:player|guy|org ?mate|friend)|my (?:friend|org ?mate)|player [\w-]{2,40}) for (?:a total of |about )?"+AMOUNT+r"\W*$",re.I)
ASKS=re.compile(r"\b(?:what|how much) (?:do|would|should|can|could|are) (?:other )?(?:players?|people|i|you) (?:usually )?(?:charge|charging|ask(?:ing)?|pay(?:ing)?|sell|buy|get|want) (?:(?:other )?players? |people )?(?:for )?(?P<item>.{2,80}?)(?: (?:to|from) (?:another |other |a )?players?)?\W*$|\bplayer (?:market )?price (?:of|for|on) (?P<item2>.{2,80}?)\W*$",re.I)
PLAYERS=re.compile(r"\b(?:players?|people)\b",re.I)
SEND=re.compile(r"\b(?:send|transfer|give|pay)\b.{0,40}?\b"+AMOUNT+r"(?: .{0,40})?\b(?:player|friend|org ?mate|someone|crew|limit|transfers?)\b",re.I)
LIMIT=re.compile(r"\b(?:limit|cap|maximum|max|most)\b.{0,40}\b(?:transfer|send|sending)\b|\b(?:transfer|send(?:ing)?)\b.{0,30}\b(?:limit|cap|maximum|max)\b",re.I)
MONEY=re.compile(r"\b(?:a?uec|credits?|money|players?)\b",re.I)


def amount(number,scale=''):
    text=str(number).strip().replace(' ','')
    text=text.replace(',','') if re.fullmatch(r'\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?',text) else ''
    if not text:raise ValueError('I could not read that amount.')
    value=float(text)*{'k':1e3,'t':1e3,'g':1e3,'m':1e6}.get((scale or '')[:1].lower(),1)
    if not math.isfinite(value) or not 0<value<=1e12:raise ValueError('Amounts must be above zero and at most 1,000,000,000,000 aUEC.')
    return round(value)


def typed_amount(text):
    match=re.fullmatch(AMOUNT,str(text).strip(),re.I)
    if not match:raise ValueError('Write the amount as a number, for example 250000 or 250k.')
    return amount(match['amount'],match['scale'])


def parse(text):
    """('deal', …) to save a deal, ('price', item), ('send', aUEC or None) or None. Pure."""
    if not isinstance(text,str) or not 3<=len(text.strip())<=200 or text.strip().startswith('/'):return None
    t=' '.join(text.replace('\u2019',"'").split());match=SOLD.match(t)
    if match:
        item=match['item'];count=re.match(r'(\d{1,6}) (?:x )?(.+)',item)
        quantity=int(count[1]) if count else 1;item=re.sub(r'^(?:an?|the|my|some|scu of|units? of) ','',count[2] if count else item,flags=re.I)
        try:return ('deal',{'side':match['side'].casefold(),'item':item,'quantity':quantity,'total':amount(match['amount'],match['scale'])}) if quantity else None
        except ValueError:return None
    match=ASKS.search(t)
    if match and PLAYERS.search(t):return 'price',re.sub(r'^(?:an?|the|my|this) ','',match['item'] or match['item2'],flags=re.I)
    if LIMIT.search(t) and (MONEY.search(t) or re.search(r"\b(?:the|a|daily|player) transfer (?:limit|cap)\b",t,re.I)):return 'send',None
    match=SEND.search(t)
    if match and re.search(r"\bhow\b|\bcan i\b",t,re.I):
        try:return 'send',amount(match['amount'],match['scale'])
        except ValueError:return None
    return None


def tables(db):
    db.execute('CREATE TABLE IF NOT EXISTS player_deals (id INTEGER PRIMARY KEY AUTOINCREMENT, side TEXT NOT NULL, item TEXT NOT NULL COLLATE NOCASE, quantity INTEGER NOT NULL, total INTEGER NOT NULL, note TEXT NOT NULL, at REAL NOT NULL)')
    db.execute('CREATE TABLE IF NOT EXISTS player_quotes (item TEXT PRIMARY KEY COLLATE NOCASE, fetched REAL NOT NULL, body TEXT NOT NULL)')


def record(kb,name):
    """(official item name, record) for the player's words from the saved knowledge, or (None, None)."""
    from .item_value import body,find_name,item_names
    with kb.connect() as db:
        found=item_names(db,name);best,_=find_name(found,name)
        if not best or len(best)>1:return None,None
        return best[0],body(db,found[best[0]][0]) or {}


def add(kb,side,item,quantity,total,note='',now=None):
    if side not in ('sold','bought'):raise ValueError('Start with sold or bought.')
    if type(quantity) is not int or not 1<=quantity<=1_000_000:raise ValueError('Quantity must be from 1 to 1,000,000.')
    item=label(item);item=record(kb,item)[0] or item;note=label(note) if str(note).strip() else ''
    with kb.connect() as db:
        tables(db)
        if db.execute('SELECT count(*) FROM player_deals').fetchone()[0]>=MAX_DEALS:raise ValueError(f'{MAX_DEALS:,} deals is the limit. Remove old ones first.')
        ident=db.execute('INSERT INTO player_deals(side,item,quantity,total,note,at) VALUES (?,?,?,?,?,?)',(side,item,quantity,total,note,time.time() if now is None else now)).lastrowid
    each=f' ({total/quantity:,.0f} each)' if quantity>1 else ''
    return f'Saved deal {ident}: {side} {quantity} {item} for {total:,} aUEC{each}. Undo with /deal-remove {ident}.'


def mine(kb,item=None):
    with kb.connect() as db:
        tables(db)
        return db.execute('SELECT id,side,item,quantity,total,note,at FROM player_deals'+(' WHERE item=?' if item else '')+' ORDER BY at DESC,id DESC LIMIT ?',((item,) if item else ())+(MAX_DEALS,)).fetchall()


def deals(kb,item=''):
    name=(record(kb,item)[0] or label(item)) if item else None;rows=mine(kb,name)
    if not rows:return 'No player deals saved'+(f' for {name}' if name else '')+'. Add one: /deal-add sold | item | quantity | total aUEC, or say "I sold a P4-AR to a player for 12k".'
    totals={s:sum(r[4] for r in rows if r[1]==s) for s in ('sold','bought')}
    lines=[f"Player deals{' for '+name if name else ''}: sold {totals['sold']:,} aUEC, bought {totals['bought']:,} aUEC, difference {totals['sold']-totals['bought']:+,} aUEC."]
    if not name:
        items={}
        for r in rows:items.setdefault(r[2].casefold(),[r[2],0,0,0,0]);v=items[r[2].casefold()];k=1 if r[1]=='sold' else 3;v[k]+=r[3];v[k+1]+=r[4]
        for n,sq,st,bq,bt in sorted(items.values(),key=lambda v:-(v[2]+v[4]))[:10]:
            lines.append(f'  {n}: '+', '.join(p for p in (f'sold {sq} at {st/sq:,.0f} each' if sq else '',f'bought {bq} at {bt/bq:,.0f} each' if bq else '') if p))
    lines.append('Latest:')
    lines.extend(f"  {i}. {time.strftime('%Y-%m-%d',time.localtime(at))} {side} {q} {n} for {total:,} aUEC"+(f' ({note})' if note else '') for i,side,n,q,total,note,at in rows[:15])
    return '\n'.join(lines+['Your own records, not a market price.'])


def clean(rows):
    """Validated UEX average rows in aUEC, or ValueError for the wrong shape."""
    if not isinstance(rows,list) or len(rows)>5000:raise ValueError('Unexpected marketplace response.')
    good=lambda v:type(v) in (int,float) and math.isfinite(v) and 0<v<=1e12
    out=[]
    for r in rows:
        if not isinstance(r,dict) or r.get('operation') not in ('sell','buy') or str(r.get('currency')).upper() not in ('UEC','AUEC'):continue
        price=next((r[k] for k in ('price_avg_month','price_avg') if good(r.get(k))),None);tier=r.get('quality_tier')
        name=r.get('item_name')
        if price is None or not isinstance(name,str) or not name.strip():continue
        out.append({'name':' '.join(name.split())[:120],'operation':r['operation'],'price':price,'week':r['price_avg_week'] if good(r.get('price_avg_week')) else None,
                    'tier':tier if type(tier) is int and 0<=tier<len(TIERS) else None,'listings':r['listings_count'] if type(r.get('listings_count')) is int and 0<=r['listings_count']<=1e6 else 0,
                    'unit':r['unit'][:20] if isinstance(r.get('unit'),str) else '','version':str(r.get('game_version') or 'unknown')[:40]})
    return out


def fetch(name,uuid=None,*,opener=None,retry=None):
    from .core import NoRedirect,strict_small_json
    from .provider_retry import RetryBudget
    request=urllib.request.Request(URL+'?'+urlencode({'item_uuid':uuid} if uuid else {'item_name':name}),headers={'Accept':'application/json','User-Agent':'SC-CoPilot/0.2'})
    opener=opener or urllib.request.build_opener(NoRedirect(),urllib.request.ProxyHandler({}))
    raw=(retry or RetryBudget()).read(opener,request,timeout=15,limit=4*1024*1024)
    payload=strict_small_json(raw.decode('utf-8'))
    if not isinstance(payload,dict) or payload.get('status')!='ok':raise ValueError('Unexpected marketplace response.')
    return clean(payload.get('data') or [])


def fetched_price(kb,name,*,fetcher=fetch,now=None):
    """/player-price: ask UEX for one item, keep the answer, and show it."""
    name=label(name);official,item=record(kb,name);uuid=(item or {}).get('uuid')
    uuid=uuid if isinstance(uuid,str) and re.fullmatch(r'[0-9a-fA-F-]{36}',uuid) else None
    try:rows=fetcher(official or name,uuid)
    except (OSError,ValueError) as exc:return f'UEX marketplace unavailable ({type(exc).__name__}). Nothing changed.'
    if not rows:return f'No player listings for {official or name} on UEX in the last 30 days.'
    with kb.connect() as db:
        tables(db);db.execute('INSERT OR REPLACE INTO player_quotes VALUES (?,?,?)',(official or rows[0]['name'],time.time() if now is None else now,json.dumps(rows[:100])))
        db.execute('DELETE FROM player_quotes WHERE item NOT IN (SELECT item FROM player_quotes ORDER BY fetched DESC LIMIT 500)')
    return price(kb,official or rows[0]['name'],now=now)


def quote_lines(rows):
    names={r['name'].casefold() for r in rows};lines=[]
    for r in sorted(rows,key=lambda r:(r['operation']!='sell',r['name'].casefold(),r['tier'] or 0))[:12]:
        title=(r['name']+', ' if len(names)>1 else '')+(TIERS[r['tier']] if r['tier'] else 'any quality')
        lines.append(f"  {'Sellers ask' if r['operation']=='sell' else 'Buyers offer'} about {r['price']:,.0f} aUEC{' per '+r['unit'] if r['unit'] else ''} ({title}; {r['listings']} active listing{'s' if r['listings']!=1 else ''}, patch {r['version']})")
    return lines


def price(kb,name,*,spoken=False,now=None):
    """What an item goes for between players, from your deals, the last UEX answer and the shop price."""
    from .item_value import quotes
    now=time.time() if now is None else now
    official,item=record(kb,name);name=official or label(name)
    sold=[r[4]/r[3] for r in mine(kb,name) if r[1]=='sold']
    with kb.connect() as db:saved=db.execute('SELECT fetched,body FROM player_quotes WHERE item=?',(name,)).fetchone()
    try:rows=json.loads(saved[1]) if saved else []
    except ValueError:rows=[]
    asks=sorted((r for r in rows if r['operation']=='sell'),key=lambda r:(r['tier'] or 0));shop=[q[0] for q in quotes(item or {},'price_buy')[0]] if item else []
    parts=[]
    if asks:parts.append(f"players on UEX ask about {asks[0]['price']:,.0f} aUEC")
    if sold:parts.append(f"you sold {len(sold)} time{'s' if len(sold)!=1 else ''}, usually around {statistics.median(sold):,.0f} each")
    if shop:parts.append(f'shops sell it for {min(shop):,.0f}')
    if not asks and not sold:
        return (f'I have no player prices for {name} yet.'+(f' Shops sell it for {min(shop):,.0f} aUEC.' if shop else '')+f' Type /player-price {name} to ask UEX.')
    text=f'{name}: '+'; '.join(parts)+'.'
    if spoken:return text
    if rows:
        days=int(max(0,now-saved[0])//86400)
        text+='\n'+'\n'.join(quote_lines(rows))+f"\nUEX marketplace averages, saved {'today' if days==0 else f'{days} days ago'}. These are asking prices from player listings, not completed sales."
    return text


def transfer(total=None,*,spoken=False):
    note='Players reported these limits after Alpha 4.8.1 (June 2026); CIG published no figures, and they can change.'
    if total is None:return f'About 1 million aUEC per transfer including the fee, and 20 million a day. '+('That is from player reports.' if spoken else note+' Both players must be online and the other player has to accept.')
    count=math.ceil(total/SAFE_TRANSFER);days=math.ceil(total/DAILY);last=total-SAFE_TRANSFER*(count-1)
    text=f'{total:,} aUEC needs {count} transfer'+('s' if count!=1 else '')
    if count>1:text+=f': {count-1} of {SAFE_TRANSFER:,} and one of {last:,}'
    if days>1:text+=f', spread over at least {days} days'
    return text+'.'+('' if spoken else f' {note} The game adds its own fee. Both players must be online and the other player has to accept each one.')


def reply(kb,ask,values=None,*,spoken=False):
    kind,data=ask
    if kind=='deal':return add(kb,data['side'],data['item'],data['quantity'],data['total'])
    if kind=='price':return price(kb,data,spoken=spoken)
    return transfer(data,spoken=spoken)


def command(kb,verb,args):
    args=[] if args==[''] else args
    if verb=='/deal-add':
        if len(args) not in (4,5) or not args[2].strip().isdecimal() or len(args[2].strip())>7:raise ValueError('Use /deal-add sold | item | quantity | total aUEC | optional note.')
        return add(kb,args[0].strip().casefold(),args[1],int(args[2]),typed_amount(args[3]),args[4] if len(args)==5 else '')
    if verb=='/deals' and len(args)<=1:return deals(kb,args[0] if args else '')
    if verb=='/deal-remove':
        if len(args)!=1 or not args[0].strip().isdecimal() or len(args[0].strip())>9:raise ValueError('Use /deal-remove number. See /deals.')
        with kb.connect() as db:tables(db);gone=db.execute('DELETE FROM player_deals WHERE id=?',(int(args[0]),)).rowcount
        return 'Deal removed.' if gone else 'No deal with that number. See /deals.'
    if verb=='/player-price':
        if len(args)!=1:raise ValueError('Use /player-price item.')
        return fetched_price(kb,args[0])
    if verb=='/transfer-plan':
        if len(args)!=1:raise ValueError('Use /transfer-plan amount, for example 3.5m.')
        return transfer(typed_amount(args[0]))
    return None
