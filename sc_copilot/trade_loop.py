"""Trade loops from where you are: an outbound trade, a return trade back home, sized to your cargo and quantum fuel.

Builds on /trade-here. The cached UEX reports have no distances, so quantum travel is counted in rough "jumps" from
the UEX location names (same place 0, same planet or moon 0.5, another body in the system 1, another system 3) and
turned into fuel with the player's own "QT fuel % per jump". Estimates only, never a navigation route.
"""
import json
import math
import time
from .community_cache import CACHE_LIMIT,TTL
from .fuel_advisor import LOW as RESERVE
from .mission_tools import spread_candidates
from .operations import number
from .trade_here import BODY,LOCAL,MAX_PAIR_WORK,closeness,key,levels

HELP='/trade-loop exact patch | cargo SCU or ship | budget or balance | fees per leg | maximum source age minutes | quantum fuel % or live | QT fuel % per jump | location (filled from telemetry when left out)'
TIER_JUMPS=(0,0.5,1)          # closeness() tier -> jumps from your location.
SYSTEM_JUMPS=3                # Another system: in-system legs to and from the jump point plus the tunnel.
OUTBOUND=60;RETURNS=20;SHOW=5;REFUEL_SHOW=2

def where(row):
    """(places, bodies, system) as folded name sets for one terminal row."""
    return ({key(row.get(f)) for f in LOCAL}-{''},{key(row.get(f)) for f in BODY}-{''},key(row.get('star_system_name')))

def hop(a,b):
    """(jumps, known) between two terminal rows."""
    pa,ba,sa=where(a);pb,bb,sb=where(b)
    if pa&pb:return 0,True
    if ba&bb:return 0.5,True
    if sa and sb:return (1 if sa==sb else SYSTEM_JUMPS),True
    return 1,False

def home(row,names):
    """(jumps, known) between your location and a terminal row."""
    tier=closeness(row,names)
    if tier is not None:return TIER_JUMPS[tier],True
    system=key(row.get('star_system_name'))
    if len(names)>1 and system and system!=key(names[0]):return SYSTEM_JUMPS,True
    return 1,False

def candidates(kb,patch,capacity,budget,fees,max_age_minutes,now):
    """All cached profitable single trips plus a terminal -> location row map; (trips, places, skipped, total, placed)."""
    with kb.connect() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='market_cache'").fetchone():return None
        records=db.execute('SELECT commodity,fetched,body FROM market_cache ORDER BY commodity LIMIT ?',(CACHE_LIMIT+1,)).fetchall()
    if len(records)>CACHE_LIMIT:raise ValueError('Cache exceeds supported commodity limit.')
    trips=[];places={};skipped=work=total=placed=0
    for commodity,fetched,body in records:
        if type(fetched) not in (int,float) or not 0<=now-fetched<=TTL:skipped+=1;continue
        rows=json.loads(body)
        if not isinstance(rows,list) or len(rows)>500:raise ValueError('Invalid cached report set.')
        work+=len(rows)**2
        if work>MAX_PAIR_WORK:raise ValueError('Market cache too large for this search; clear old commodities.')
        for r in rows:
            if isinstance(r,dict) and isinstance(r.get('terminal_name'),str) and r['terminal_name'].strip():
                name=r['terminal_name'].strip().casefold();total+=1
                located=any(isinstance(r.get(f),str) for f in LOCAL+BODY)
                placed+=located
                if located or name not in places:places[name]=r
        if any(isinstance(r,dict) and r.get('illegal') for r in rows):continue      # illegal goods stay out of loops
        results,_=spread_candidates(rows,commodity,patch,capacity,budget,fees,now=now,max_age=max_age_minutes*60,limit=200)
        trips.extend((net,commodity,buy,sell,units,buy_age,sell_age) for net,buy,sell,units,buy_age,sell_age in results)
    return trips,places,skipped,total,placed

def loops(trips,places,names):
    """Every outbound trip from near you, paired with the best return trip home or an empty run back."""
    spot=lambda name:places.get(name.strip().casefold(),{'terminal_name':name})
    outbound=sorted((t for t in trips if closeness(spot(t[2]),names) is not None),key=lambda t:-t[0])[:OUTBOUND]
    # Return trips sell at or next to your location (same place, planet or moon).
    returns=sorted((t for t in trips if (closeness(spot(t[3]),names) or 0)<=1 and closeness(spot(t[3]),names) is not None),key=lambda t:-t[0])
    found=[]
    for out in outbound:
        a,b=spot(out[2]),spot(out[3])
        start,k1=home(a,names);leg,k2=hop(a,b)
        back,k3=home(b,names)
        found.append((out[0],start+leg+back,k1 and k2 and k3,out,None))
        matches=0
        for ret in returns:
            c=spot(ret[2])
            if hop(b,c)!=(0,True) or ret[2]==out[2]:continue      # Buy the return cargo where you sold.
            z=spot(ret[3]);leg2,k4=hop(c,z);end,k5=home(z,names)
            found.append((out[0]+ret[0],start+leg+leg2+end,k1 and k2 and k4 and k5,out,ret))
            matches+=1
            if matches>=RETURNS:break
    return found

def report(kb,patch,capacity,budget,fees,max_age_minutes,fuel,per_jump,location,*,now=None):
    if not isinstance(patch,str) or not patch.strip() or len(patch)>120 or patch.casefold()=='unknown':raise ValueError('Exact known game patch required.')
    if any(type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=1e12 for v in (capacity,budget,fees)) or fees>budget or capacity<=0:raise ValueError('Invalid cargo, budget or fees.')
    if type(max_age_minutes) not in (int,float) or not 1<=max_age_minutes<=1440:raise ValueError('Source age limit must be 1 to 1440 minutes.')
    if type(fuel) not in (int,float) or not 0<=fuel<=100:raise ValueError('Quantum fuel must be 0 to 100 percent.')
    if type(per_jump) not in (int,float) or not 0.5<=per_jump<=100:raise ValueError('QT fuel per jump must be 0.5 to 100 percent.')
    names=levels(location);now=time.time() if now is None else now
    data=candidates(kb,patch,capacity,budget,fees,max_age_minutes,now)
    if data is None:return 'No cached market reports; refresh UEX prices first (/market-cache commodity).'
    trips,places,skipped,total,placed=data
    usable=max(0.0,fuel-RESERVE)
    scored=[]
    for net,jumps,known,out,ret in loops(trips,places,names):
        need=jumps*per_jump
        # Rough aUEC per hop: each jump plus one stop for loading stands in for travel time.
        scored.append((need<=usable,net/(jumps+1),net,jumps,need,known,out,ret))
    scored.sort(key=lambda s:(not s[0],-s[1],-s[2],s[6][1],s[6][2]))
    lines=[f'Trade loops from {" > ".join(names)} [{patch}]: {capacity:g} SCU, budget {budget:,.0f} aUEC, quantum fuel {fuel:g}% '
           f'(keeping a {RESERVE}% reserve), about {per_jump:g}% per jump; cached UEX reports up to {max_age_minutes:g} min old.']
    if skipped:lines.append(f'{skipped} commodity caches older than an hour skipped; refresh them for better results.')
    if total and not placed:lines.append('These caches have no UEX location names (fetched before this version), so jumps cannot be counted well. Refresh prices first.')
    def describe(index,s):
        _,rate,net,jumps,need,known,out,ret=s
        text=[f'{index}. About {net:,.0f} aUEC for the loop, {jumps:g} jumps, about {need:.0f}% QT fuel ({rate:,.0f} aUEC per jump and stop)'+('' if known else '; some locations unknown, jumps guessed')+'.',
              f'   Out: {out[1]}, buy at {out[2]}, sell at {out[3]}; {out[4]} SCU, about {out[0]:,.0f} net. Report ages {out[5]}, {out[6]}.']
        text.append(f'   Back: {ret[1]}, buy at {ret[2]}, sell at {ret[3]}; {ret[4]} SCU, about {ret[0]:,.0f} net. Report ages {ret[5]}, {ret[6]}.' if ret else '   Back: fly home empty; no profitable return cargo reported there.')
        return text
    fit=[s for s in scored if s[0]][:SHOW]
    if fit:
        lines.append('Best loops on your current fuel:')
        for i,s in enumerate(fit,1):lines.extend(describe(i,s))
    best=fit[0][2] if fit else 0
    refuel=[s for s in sorted((s for s in scored if not s[0]),key=lambda s:-s[2]) if s[2]>best][:REFUEL_SHOW]
    if refuel:
        lines.append('Worth more, but refuel first:' if fit else f'Nothing fits {usable:.0f}% usable quantum fuel. Refuel first for these:')
        for i,s in enumerate(refuel,len(fit)+1):lines.extend(describe(i,s))
    if not scored:lines.append('No profitable trips start at or near this location. Try a longer source age, or refresh prices for more commodities.')
    lines.append('Jumps are counted from UEX location names, not real distances; set QT fuel per jump from your own ship. '
                 'Budget is reused for the return leg. Check actual prices, stock, legality and fuel in game before buying.')
    return '\n'.join(lines)

def fill(text,values,cargo=None):
    """Fill 'ship' cargo, 'balance' budget, 'live' quantum fuel and the location from fresh telemetry. Text is returned
    unchanged when it is not /trade-loop or the values are missing; the command then explains."""
    verb,_,rest=text.partition(' ')
    args=[a.strip() for a in rest.split('|')] if rest.strip() else []
    if verb!='/trade-loop' or len(args) not in (7,8):return text
    if args[1].casefold()=='ship' and type(cargo) in (int,float) and math.isfinite(cargo) and 0<cargo<=1e6:args[1]=f'{cargo:g}'
    balance=values.get('actor_uec_balance')
    if args[2].casefold()=='balance' and type(balance) is int and balance>=0:args[2]=str(balance)
    qt=values.get('quantum_fuel_pct')
    if args[5].casefold()=='live' and type(qt) in (int,float) and math.isfinite(qt) and 0<=qt<=100:args[5]=f'{qt:.0f}'
    names=values.get('location_names')
    if len(args)==7 and isinstance(names,tuple) and names:args.append(' > '.join(names))
    return verb+' '+' | '.join(args)

def command(kb,verb,args):
    if verb!='/trade-loop':return None
    if len(args)==7:raise ValueError('No location yet: connect official telemetry and stand somewhere the star map names, or type the location as the eighth field.')
    if len(args)!=8:raise ValueError('Use '+HELP)
    for index,word,need in ((1,'ship','your ship from telemetry and ship knowledge'),(2,'balance','official telemetry'),(5,'live','official telemetry')):
        if args[index].strip().casefold()==word:raise ValueError(f'"{word}" needs {need}; type a number instead.')
    return report(kb,args[0].strip(),number(args[1],1,1e6),number(args[2],0,1e12),number(args[3],0,1e12),number(args[4],1,1440),
                  number(args[5],0,100),number(args[6],0.5,100),args[7])
