"""Trade from where you are: cached UEX reports filtered to buy terminals at or near your location.

The location comes from the official telemetry (or is typed). Reported prices, not live quotes or a route.
"""
import json
import math
import re
import time
from .community_cache import CACHE_LIMIT,TTL
from .mission_tools import spread_candidates
from .operations import label,number

HELP='/trade-here exact patch | cargo SCU | budget or balance | fees | maximum source age minutes | location (system > planet > moon > place, or one name; filled from telemetry when left out)'
LOCAL=('space_station_name','city_name','outpost_name')
BODY=('moon_name','orbit_name','planet_name')
TIERS=('At your location','Same planet or moon','Same system')
PER_TIER=5
MAX_PAIR_WORK=2_000_000

def key(value):
    return re.sub(r'[^a-z0-9]','',value.casefold()) if isinstance(value,str) else ''

def levels(location):
    names=[label(part) for part in str(location).split('>') if part.strip()]
    if not 1<=len(names)<=8:raise ValueError('Location needs 1 to 8 names separated by >.')
    return names

def closeness(row,names):
    """0 at the location, 1 same planet or moon, 2 same system, None elsewhere or unknown."""
    folded=[key(n) for n in names]
    terminal=key(row.get('terminal_name'))
    place=folded[-1]
    if place and (place in {key(row.get(f)) for f in LOCAL} or (len(place)>=4 and place in terminal)):return 0
    bodies={key(row.get(f)) for f in BODY}-{''}
    # Outermost level is the system when more than one level is known; the rest are bodies and places.
    for name in (folded[1:] if len(folded)>1 else folded):
        if name in bodies:return 1
    if len(folded)>1 and folded[0] and folded[0]==key(row.get('star_system_name')):return 2
    return None

def cached(kb,now,ttl=TTL):
    """([(commodity, fetched, rows)] saved within ttl seconds, count skipped as older), or (None, 0) with no cache table."""
    with kb.connect() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='market_cache'").fetchone():return None,0
        records=db.execute('SELECT commodity,fetched,body FROM market_cache ORDER BY commodity LIMIT ?',(CACHE_LIMIT+1,)).fetchall()
    if len(records)>CACHE_LIMIT:raise ValueError('Cache exceeds supported commodity limit.')
    kept=[];skipped=0
    for commodity,fetched,body in records:
        if type(fetched) not in (int,float) or not 0<=now-fetched<=ttl:skipped+=1;continue
        rows=json.loads(body)
        if not isinstance(rows,list) or len(rows)>500:raise ValueError('Invalid cached report set.')
        kept.append((commodity,fetched,rows))
    return kept,skipped

def search(records,patch,capacity,budget,fees,max_age_seconds,names,now):
    """(found, terminal rows, rows with location names). Each found entry: (tier, -net, commodity, buy terminal, sell terminal,
    SCU, net, buy age text, sell age text, other system or None, cache fetched time, buy row, sell row)."""
    found=[];work=0;placed=0;total=0
    for commodity,fetched,rows in records:
        work+=len(rows)**2
        if work>MAX_PAIR_WORK:raise ValueError('Market cache too large for this search; clear old commodities.')
        by_terminal={}
        for r in rows:
            if isinstance(r,dict) and isinstance(r.get('terminal_name'),str):
                by_terminal.setdefault(r['terminal_name'].strip().casefold(),r);total+=1
                placed+=any(isinstance(r.get(f),str) for f in LOCAL+BODY)
        tier=lambda r:closeness(r,names)
        results,_=spread_candidates(rows,commodity,patch,capacity,budget,fees,now=now,max_age=max_age_seconds,origin=lambda r:tier(r) is not None,limit=50)
        for net,buy,sell,units,buy_age,sell_age in results:
            origin=by_terminal.get(buy.strip().casefold(),{});target=by_terminal.get(sell.strip().casefold(),{})
            far=origin.get('star_system_name') and target.get('star_system_name') and key(origin['star_system_name'])!=key(target['star_system_name'])
            found.append((tier(origin),-net,commodity,buy,sell,units,net,buy_age,sell_age,target.get('star_system_name') if far else None,fetched,origin,target))
    return found,total,placed

def report(kb,patch,capacity,budget,fees,max_age_minutes,location,*,now=None):
    if not isinstance(patch,str) or not patch.strip() or len(patch)>120 or patch.casefold()=='unknown':raise ValueError('Exact known game patch required.')
    if any(type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=1e12 for v in (capacity,budget,fees)) or fees>budget or capacity<=0:raise ValueError('Invalid cargo, budget or fees.')
    if type(max_age_minutes) not in (int,float) or not 1<=max_age_minutes<=1440:raise ValueError('Source age limit must be 1 to 1440 minutes.')
    names=levels(location);now=time.time() if now is None else now
    records,skipped=cached(kb,now)
    if records is None:return 'No cached market reports; refresh UEX prices first (/market-cache commodity).'
    found,total,placed=search(records,patch,capacity,budget,fees,max_age_minutes*60,names,now)
    illegal=sum(bool(f[-1].get('illegal') or f[-2].get('illegal')) for f in found)
    found=[f[:10] for f in found if not (f[-1].get('illegal') or f[-2].get('illegal'))]
    lines=[f'Trade from {" > ".join(names)} [{patch}]: cached UEX reports up to {max_age_minutes:g} min old, {capacity:g} SCU, budget {budget:,.0f} aUEC.']
    if skipped:lines.append(f'{skipped} commodity caches older than an hour skipped; refresh them for better results.')
    if total and not placed:lines.append('These caches have no UEX location names (fetched before this version), so only terminal names were matched. Refresh prices for planet and system matching.')
    found.sort()
    for index,title in enumerate(TIERS):
        rows=[f for f in found if f[0]==index][:PER_TIER]
        if not rows:continue
        lines.append(title+':')
        for _,_,commodity,buy,sell,units,net,buy_age,sell_age,system in rows:
            lines.append(f'- {commodity}: buy at {buy}, sell at {sell}'+(f' (in {system}: jump needed)' if system else '')+f'; {units} SCU, about {net:,.0f} aUEC net. Report ages: buy {buy_age}, sell {sell_age}.')
    if not found:lines.append('No profitable buys reported at or near this location. Try a longer source age, or refresh prices for more commodities.')
    if illegal:lines.append(f'Left out {illegal} runs carrying illegal goods.')
    lines.append('Each line is a separate single trip. Check actual prices, stock, legality and travel time in game before buying.')
    return '\n'.join(lines)

def fill(text,values):
    """'/trade-here patch | SCU | budget | fees | age' gets the telemetry location appended; budget 'balance' uses
    the reported aUEC balance. Without fresh telemetry the text is returned unchanged and the command explains."""
    verb,_,rest=text.partition(' ')
    args=[a.strip() for a in rest.split('|')] if rest.strip() else []
    if verb!='/trade-here' or len(args) not in (5,6):return text
    balance=values.get('actor_uec_balance')
    if args[2].casefold()=='balance' and type(balance) is int and balance>=0:args[2]=str(balance)
    names=values.get('location_names')
    if len(args)==5 and isinstance(names,tuple) and names:args.append(' > '.join(names))
    return verb+' '+' | '.join(args)

def command(kb,verb,args):
    if verb!='/trade-here':return None
    if len(args)==5:raise ValueError('No location yet: connect official telemetry and stand somewhere the star map names, or type the location as the sixth field.')
    if len(args)!=6:raise ValueError('Use '+HELP)
    if args[2].strip().casefold()=='balance':raise ValueError('Budget "balance" needs official telemetry connected; type a number instead.')
    return report(kb,args[0].strip(),number(args[1],1,1e6),number(args[2],0,1e12),number(args[3],0,1e12),number(args[4],1,1440),args[5])
