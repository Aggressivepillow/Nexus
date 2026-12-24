"""Mining helpers: refinery work-order timers and a rock value estimate.

Everything here is typed by the player. Nothing reads the game: refinery times come from the in-game
work-order screen, and the rock calculator uses the mass (or SCU) and composition from the ship scanner. Prices are
the player's own (/ore-set) or else the downloaded UEX sell prices; kg per SCU is only ever the player's own.
Results are estimates, not quotes.
"""
import json
import math
import re
import sqlite3
import time
import uuid
from pathlib import Path
from .operations import label,number

HELP=('/refinery-add location | time left (e.g. 2h 15m) | optional ores or note; /refinery; /refinery-done ID or all-ready; '
      '/rock mass kg (or rock size like 12 scu) | ore percent, ore percent ... | optional refinery yield percent; '
      '/ore-set ore | refined aUEC per SCU | kg of raw ore per SCU; /ore-values; /ore-remove ore')
FORMAT='nexus-mining-v1'
MAX_JOBS=20; MAX_ORES=40; MAX_BYTES=65536
MAX_SECONDS=14*86400
REMINDER_MIN=10; REMINDER_MAX=24*3600  # range timed_reminders accepts
INERT=('inert','inert material','inert materials')
UNIT={'d':86400,'h':3600,'m':60,'s':1}


def path(data=None):
    if data is None:from .core import DATA as data
    return Path(data)/'mining.json'


def empty():
    return {'format':FORMAT,'jobs':[],'ores':{}}


def load(file=None):
    """Read the register; any damaged or oversized file is treated as empty rather than trusted. ValueError when another program
    holds the file: every change saves the whole register, which would then replace it with almost nothing."""
    file=Path(file or path())
    try:
        with file.open('rb') as stream:raw=stream.read(MAX_BYTES+1)
    except FileNotFoundError:return empty()
    except OSError:raise ValueError('Your refinery register is in use by another program. Try again in a moment.') from None
    if len(raw)>MAX_BYTES:return empty()
    try:
        from .core import strict_small_json
        data=strict_small_json(raw.decode('utf-8'))
    except (ValueError,UnicodeDecodeError):return empty()
    if not isinstance(data,dict) or data.get('format')!=FORMAT:return empty()
    jobs=[];ores={}
    for j in data.get('jobs') if isinstance(data.get('jobs'),list) else []:
        try:
            if not isinstance(j,dict) or not re.fullmatch(r'[0-9a-f]{6}',str(j.get('id',''))):continue
            ready=float(j['ready']);created=float(j['created'])
            if not (math.isfinite(ready) and math.isfinite(created)):continue
            jobs.append({'id':j['id'],'location':label(str(j['location'])),'note':str(j.get('note',''))[:200],
                         'ready':ready,'created':created,'reminder':j.get('reminder') if type(j.get('reminder')) is int and j.get('reminder')>0 else None})
        except (KeyError,TypeError,ValueError):continue
    for name,v in (data.get('ores') if isinstance(data.get('ores'),dict) else {}).items():
        try:
            if isinstance(v,dict):ores[ore_key(name)]={'name':label(str(v['name'])),'price':number(v['price'],0,1e7),'kg':number(v['kg'],0.001,1e6)}
        except (KeyError,TypeError,ValueError):continue
    return {'format':FORMAT,'jobs':jobs[:MAX_JOBS],'ores':dict(list(ores.items())[:MAX_ORES])}


def save(data,file=None):
    from .safe_store import write
    write(file or path(),json.dumps(data,indent=1,sort_keys=True),format=FORMAT,limit=MAX_BYTES)


def ore_key(name):
    return re.sub(r'[^a-z0-9]','',str(name).casefold().replace('(raw)','').replace('(ore)',''))


def duration(text):
    """'2h 15m', '1d 3h', '1:30:00', '45:00' (mm:ss is not used; two parts mean h:mm) or bare minutes."""
    text=str(text).strip().casefold()
    if re.fullmatch(r'\d+(?:\.\d+)?',text):seconds=float(text)*60
    elif re.fullmatch(r'\d{1,3}:\d{2}(?::\d{2})?',text):
        parts=[int(p) for p in text.split(':')]
        if any(p>59 for p in parts[1:]):raise ValueError('Minutes and seconds must be 0 to 59.')
        seconds=parts[0]*3600+parts[1]*60+(parts[2] if len(parts)==3 else 0)
    else:
        found=re.findall(r'(\d+(?:\.\d+)?)\s*([dhms])[a-z]*',text)
        if not found or re.sub(r'(\d+(?:\.\d+)?)\s*([dhms])[a-z]*|[\s,]','',text):raise ValueError('Time left like 2h 15m, 1:30:00 or 90 (minutes).')
        seconds=sum(float(n)*UNIT[u] for n,u in found)
    if not 1<=seconds<=MAX_SECONDS:raise ValueError('Time left must be between 1 second and 14 days.')
    return seconds


def clock(seconds):
    seconds=max(0,int(round(seconds)));d,rest=divmod(seconds,86400);h,rest=divmod(rest,3600);m,s=divmod(rest,60)
    if d:return f'{d}d {h}h {m}m'
    if h:return f'{h}h {m:02d}m'
    return f'{m}m {s:02d}s'


def add_job(data,location,left,note='',*,now=None):
    now=time.time() if now is None else now
    location=label(location);note=str(note).strip()
    if len(note)>200 or any(ord(c)<32 for c in note):raise ValueError('Note must be up to 200 printable characters.')
    if len(data['jobs'])>=MAX_JOBS:raise ValueError(f'Up to {MAX_JOBS} refinery jobs; clear collected ones with /refinery-done.')
    ids={j['id'] for j in data['jobs']}
    ident=next(i for i in iter(lambda:uuid.uuid4().hex[:6],None) if i not in ids)
    job={'id':ident,'location':location,'note':note,'ready':now+duration(left),'created':now,'reminder':None}
    data['jobs'].append(job);return job


def remove_job(data,ident,*,now=None):
    now=time.time() if now is None else now
    ident=str(ident).strip().casefold()
    if ident in ('all-ready','ready'):
        gone=[j for j in data['jobs'] if j['ready']<=now]
    else:gone=[j for j in data['jobs'] if j['id']==ident]
    if not gone:raise ValueError('No matching refinery job; /refinery lists the IDs.' if ident not in ('all-ready','ready') else 'No refinery job is ready yet.')
    data['jobs']=[j for j in data['jobs'] if j not in gone];return gone


def board(data,*,now=None):
    now=time.time() if now is None else now
    jobs=sorted(data['jobs'],key=lambda j:j['ready'])
    if not jobs:return 'No refinery jobs. Add one with /refinery-add location | time left | optional ores.'
    lines=['Refinery jobs (times you entered from the work-order screen; check the terminal in game):']
    for j in jobs:
        left=j['ready']-now
        state='READY to collect' if left<=0 else clock(left)+' left'
        lines.append(f"{j['id']}  {j['location']}: {state}"+(f" ({j['note']})" if j['note'] else '')+f" — ready {time.strftime('%H:%M',time.localtime(j['ready']))}")
    return '\n'.join(lines)


def reminder_book():
    """The app-wide timed reminder book (spoken when due), or None when this build has none."""
    try:from .timed_reminders import shared
    except ImportError:return None
    return shared()


def schedule(job,book,*,now=None):
    """Ask the shared reminder book to announce the job; keeps the reminder id so /refinery-done can cancel it."""
    if book is None:return False
    now=time.time() if now is None else now
    note=f": {job['note']}" if job['note'] else ''
    left=job['ready']-now
    if left>REMINDER_MAX:return False  # the reminder book only looks 24 hours ahead; /refinery still lists the job
    try:reminder=book.add(max(REMINDER_MIN,left),f"Job at {job['location']} is ready to collect{note}.",kind='refinery')
    except ValueError:return False  # e.g. the reminder book is full
    ident=getattr(reminder,'id',None);job['reminder']=ident if type(ident) is int else None;return True


def cancel(jobs,book):
    for j in jobs:
        if book is not None and j.get('reminder') is not None:book.cancel(j['reminder'],due=j['ready'])


def set_ore(data,name,price,kg):
    name=label(name);key=ore_key(name)
    if not key:raise ValueError('Ore name needs letters or digits.')
    if key in (ore_key(i) for i in INERT):raise ValueError('Inert material has no value; it is skipped automatically.')
    if key not in data['ores'] and len(data['ores'])>=MAX_ORES:raise ValueError(f'Up to {MAX_ORES} saved ores.')
    data['ores'][key]={'name':name,'price':number(price,0,1e7),'kg':number(kg,0.001,1e6)}
    return data['ores'][key]


def ore_table(data):
    if not data['ores']:return ('No ore values saved. Add each ore once with /ore-set ore | refined aUEC per SCU | kg of raw ore per SCU. '
                                'Take the price from a recent sell terminal or /prices, and kg per SCU from your own haul: mined kg divided by the SCU shown in cargo.')
    return 'Saved ore values (your entries):\n'+'\n'.join(f"{v['name']}: {v['price']:,.0f} aUEC per refined SCU; {v['kg']:g} kg per raw SCU" for v in sorted(data['ores'].values(),key=lambda v:v['name'].casefold()))


def composition(text):
    """'quantainium 18.5, agricium 12%, inert 69.5' -> [(name, percent)]."""
    parts=[p.strip() for p in re.split(r'[,;]',str(text)) if p.strip()]
    if not 1<=len(parts)<=12:raise ValueError('List 1 to 12 ores as: ore percent, ore percent.')
    out=[];seen=set()
    for p in parts:
        if m:=re.fullmatch(r'(.*?[^\d\s:=].*?)\s*[:=]?\s*(\d+(?:\.\d+)?)\s*%?',p):name,pct=m.groups()
        elif m:=re.fullmatch(r'(\d+(?:\.\d+)?)\s*%?\s+(.+)',p):pct,name=m.groups()
        else:raise ValueError(f'Could not read "{p[:40]}"; use ore percent, like quantainium 18.5.')
        name=label(name);pct=number(pct,0,100)
        if ore_key(name) in seen:raise ValueError(f'{name} is listed twice.')
        seen.add(ore_key(name));out.append((name,pct))
    if sum(p for _,p in out)>100.5:raise ValueError('Percentages add up to more than 100.')
    return out


def market_prices(kb):
    """{ore key: (best downloaded sell price per refined SCU, when fetched)} from the saved UEX commodity prices."""
    from .item_value import commodity_rows
    out={}
    try:
        with kb.connect() as db:rows=commodity_rows(db)
        for name,(fetched,raw) in rows.items():
            sells=[r['price_sell'] for r in json.loads(raw) if isinstance(r,dict) and type(r.get('price_sell')) in (int,float) and 0<r['price_sell']<=1e7]
            if sells:out[ore_key(name)]=(max(sells),fetched)
    except (sqlite3.Error,ValueError,TypeError,AttributeError):pass   # no saved prices: only the player's own are used
    return out


def rock(data,mass,parts,yield_pct=100,prices=None,*,now=None):
    """Value of a rock given as its mass in kg, or as the SCU the scan shows ("12 scu"). Your own saved price wins over a
    downloaded one; turning kg into SCU needs your saved weight, because no downloaded figure for it can be trusted."""
    scu=re.fullmatch(r'\s*(\d+(?:\.\d+)?)\s*scu\s*',str(mass),re.I)
    size=number(scu[1],0.001,1e6) if scu else number(mass,1,1e9)
    yield_pct=number(yield_pct,0,100);parts=composition(parts);prices=prices or {}
    rows=[];unknown=[];unweighed=[];used=[];total=0.0;refined_total=0.0
    for name,pct in parts:
        share=size*pct/100
        if ore_key(name) in (ore_key(i) for i in INERT):continue
        saved=data['ores'].get(ore_key(name));market=prices.get(ore_key(name))
        price=saved['price'] if saved else market[0] if market else None
        amount=f'{share:,.2f} SCU' if scu else f'{share:,.0f} kg'
        if price is None:unknown.append(f'{name} {amount}');continue
        if not scu and saved is None:unweighed.append(f'{name} {amount}, which sells for about {price:,.0f} aUEC per SCU');continue
        raw=share if scu else share/saved['kg'];refined=raw*yield_pct/100;value=refined*price;total+=value;refined_total+=refined
        if saved is None:used.append(market[1])
        label_=saved['name'] if saved else name
        rows.append((value,f"{label_}: {amount}, "+('' if scu else f'{raw:,.2f} raw SCU, ')+f'{refined:,.2f} refined SCU, about {value:,.0f} aUEC'))
    head=f'{size:g} SCU rock' if scu else f'{size:,.0f} kg'
    lines=[f'Rock estimate: {head} at {yield_pct:g}% refinery yield: about {total:,.0f} aUEC from {refined_total:,.2f} refined SCU.']
    lines+=[r for _,r in sorted(rows,reverse=True)]
    if unknown:lines.append('No saved value for: '+'; '.join(unknown)+'. Add them with /ore-set to include them.')
    if unweighed:lines.append('Not counted, weight per SCU unknown: '+'; '.join(unweighed)+'. Give the rock as SCU ("/rock 12 scu | ...") or save the weight with /ore-set.')
    if used:
        days=max(0,int(((time.time() if now is None else now)-min(used))//86400))
        lines.append('Downloaded sell prices, '+('from today' if not days else f'up to {days} day{"s" if days!=1 else ""} old')+'; the best terminal, which may not take it all.')
    lines.append('Estimate; assumes the whole rock is collected. Not a refinery quote.')
    return '\n'.join(lines)


def command(kb,verb,args,*,file=None,now=None,book=None):
    """Slash commands; returns None for verbs this module does not own."""
    if verb not in ('/refinery','/refinery-add','/refinery-done','/rock','/ore-set','/ore-values','/ore-remove'):return None
    data=load(file)
    if verb=='/refinery':return board(data,now=now)
    if verb=='/ore-values':return ore_table(data)
    if verb=='/rock':
        if len(args) not in (2,3):raise ValueError('Use /rock mass kg or rock SCU | ore percent, ore percent | optional yield percent.')
        return rock(data,*args,prices=market_prices(kb),now=now)
    if verb=='/refinery-add':
        if len(args) not in (2,3):raise ValueError('Use /refinery-add location | time left | optional ores or note.')
        job=add_job(data,*args,now=now)
        book=reminder_book() if book is None else book
        spoken=schedule(job,book,now=now)
        save(data,file)
        return (f"Refinery job {job['id']} at {job['location']} saved: ready in {clock(job['ready']-(time.time() if now is None else now))}. "
                +('Nexus will say when it is ready while it is running.' if spoken else ('No spoken reminder: Nexus announces jobs up to 24 hours ahead; check /refinery.' if job['ready']-(time.time() if now is None else now)>REMINDER_MAX else 'No spoken reminder could be set (none available or the reminder list is full); check /refinery.')))
    if verb=='/refinery-done':
        if len(args)!=1:raise ValueError('Use /refinery-done ID or /refinery-done all-ready.')
        gone=remove_job(data,args[0],now=now);save(data,file)
        cancel(gone,reminder_book() if book is None else book)
        return f"Removed {len(gone)} refinery job{'s' if len(gone)!=1 else ''}: "+', '.join(f"{j['id']} {j['location']}" for j in gone)+'.'
    if verb=='/ore-set':
        if len(args)!=3:raise ValueError('Use /ore-set ore | refined aUEC per SCU | kg of raw ore per SCU.')
        ore=set_ore(data,*args);save(data,file)
        return f"Saved {ore['name']}: {ore['price']:,.0f} aUEC per refined SCU, {ore['kg']:g} kg per raw SCU."
    if len(args)!=1:raise ValueError('Use /ore-remove ore.')
    ore=data['ores'].pop(ore_key(args[0]),None)
    if ore is None:raise ValueError('That ore is not saved; /ore-values lists them.')
    save(data,file);return f"Removed {ore['name']} from saved ore values."
