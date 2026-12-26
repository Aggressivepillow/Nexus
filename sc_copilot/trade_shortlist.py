"""Local reported-price opportunities, not a navigable route or guaranteed earnings."""
import json
import math
import time
from .community_cache import CACHE_LIMIT,TTL
from .mission_tools import spread_candidates

MAX_PAIR_WORK=2_000_000

def ranked_candidates(kb,patch,capacity,budget,fees,max_age_minutes,*,now=None):
    if not isinstance(patch,str) or not patch.strip() or len(patch)>120 or patch.casefold()=='unknown':raise ValueError('Exact known game patch required.')
    if any(type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=1e12 for v in (capacity,budget,fees)) or fees>budget or capacity<=0:raise ValueError('Invalid cargo, budget or fees.')
    if type(max_age_minutes) not in (int,float) or not math.isfinite(max_age_minutes) or not 1<=max_age_minutes<=1440:raise ValueError('Source age limit must be 1–1440 minutes.')
    now=time.time() if now is None else now
    if type(now) not in (int,float) or not math.isfinite(now) or now<=0:raise ValueError('Invalid clock.')
    with kb.connect() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='market_cache'").fetchone():return [],0,0,0,False
        records=db.execute('SELECT commodity,fetched,body FROM market_cache ORDER BY commodity LIMIT ?',(CACHE_LIMIT+1,)).fetchall()
    if len(records)>CACHE_LIMIT:raise ValueError('Cache exceeds supported commodity limit.')
    eligible=[];work=0;skipped=0
    for commodity,fetched,body in records:
        if type(fetched) not in (int,float) or not math.isfinite(fetched) or not 0<=now-fetched<=TTL:
            skipped+=1;continue
        data=json.loads(body)
        if not isinstance(data,list) or len(data)>500:raise ValueError('Invalid cached report set.')
        work+=len(data)**2
        if work>MAX_PAIR_WORK:raise ValueError('Market cache exceeds shortlist computation limit; review individual commodities.')
        if any(isinstance(r,dict) and r.get('illegal') for r in data):continue      # illegal goods stay out
        eligible.append((commodity,data))
    ranked=[];conflicts=0
    for commodity,data in eligible:
        candidates,excluded=spread_candidates(data,commodity,patch,capacity,budget,fees,now=now,max_age=max_age_minutes*60)
        conflicts+=excluded
        for net,buy,sell,units,buy_age,sell_age in candidates:
            ranked.append((net,commodity,buy,sell,units,buy_age,sell_age))
    ranked.sort(key=lambda r:(-r[0],r[1].casefold(),r[2].casefold(),r[3].casefold()))
    return ranked[:15],len(eligible),skipped,conflicts,True


def shortlist(kb,patch,capacity,budget,fees,max_age_minutes,*,now=None):
    ranked,eligible,skipped,conflicts,available=ranked_candidates(kb,patch,capacity,budget,fees,max_age_minutes,now=now)
    if not available:return 'No cached market reports; refresh UEX first.'
    lines=[f'Cached community market shortlist [{patch}], source age limit {max_age_minutes:g} min; not live prices or validated routes.',
           f'{eligible} retrieval-fresh commodity caches inspected; {skipped} expired/invalid retrievals skipped; {conflicts} conflicting terminal groups excluded.']
    if not ranked:lines.append('No profitable candidates with matching patch, recent source observations and positive stock/demand.')
    else:
        for net,commodity,buy,sell,units,buy_age,sell_age in ranked[:15]:
            lines.append(f'{commodity}: {buy} → {sell}, {units} SCU; estimated net {net:,.2f} aUEC; source ages: buy {buy_age}, sell {sell_age}')
    return '\n'.join(lines+['Independent single-trip alternatives; do not combine budgets, stock or profit. Verify legality, access, travel time and actual prices in game.'])
