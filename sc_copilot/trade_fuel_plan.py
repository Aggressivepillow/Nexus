"""Read-only one-way trade planning over explicitly mapped, player-entered routes."""
import time
from .core import strict_small_json
from .operations import number
from .fuel_routes import solve,ticks
from .trade_shortlist import ranked_candidates

def mapping(raw):
    if len(raw)>8192:raise ValueError('Terminal mapping exceeds limit.')
    data=strict_small_json(raw)
    if not isinstance(data,dict) or len(data)>30:raise ValueError('Provide at most 30 exact terminal-to-location mappings.')
    if any(not isinstance(v,str) or not 1<=len(v)<=200 or not 1<=len(k)<=200 or not k.strip() or not v.strip() or any(ord(c)<32 for c in k+v) for k,v in data.items()):
        raise ValueError('Invalid terminal mapping.')
    return data

def plan(kb,patch,cargo,budget,fees,age,capacity,initial,reserve,handling,aliases=None,*,now=None):
    if not 0<=reserve<=initial<=capacity<=10000 or reserve==capacity:
        raise ValueError('Require reserve <= initial <= capacity and usable fuel above reserve.')
    handling=number(handling,0,10080)
    aliases={} if aliases is None else aliases
    now=time.time() if now is None else now
    candidates,eligible,skipped,conflicts,available=ranked_candidates(kb,patch,cargo,budget,fees,age,now=now)
    if not available:return 'No cached market reports; refresh UEX first.'
    with kb.connect() as db:
        db.execute('BEGIN')
        existing={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        edges=db.execute('SELECT origin,destination,minutes,fuel FROM fuel_edges LIMIT 1001').fetchall() if 'fuel_edges' in existing else []
        stops=dict(db.execute('SELECT location,minutes FROM refuel_stops LIMIT 201')) if 'refuel_stops' in existing else {}
    if len(edges)>1000 or len(stops)>200:raise ValueError('Network exceeds supported size.')
    nodes={a for a,b,_,_ in edges}|{b for a,b,_,_ in edges}
    if any(v not in nodes for v in aliases.values()):raise ValueError('Terminal mapping references an unknown recorded route location.')
    results=[];missing=unreachable=limited=0;routes={}
    for net,commodity,buy,sell,units,buy_age,sell_age in candidates:
        a,b=aliases.get(buy,buy),aliases.get(sell,sell)
        if a not in nodes or b not in nodes or a==b:
            missing+=1;continue
        key=(a,b)
        if key not in routes:
            try:routes[key]=solve(edges,stops,a,b,capacity,initial,reserve)
            except ValueError as exc:
                if not str(exc).startswith('Search limit reached'):raise
                routes[key]='limited'
        route=routes[key]
        if route=='limited':limited+=1;continue
        if route is None:unreachable+=1;continue
        elapsed,left,path=route
        total=elapsed+handling
        if total<=0:raise ValueError('Invalid estimated travel time.')
        results.append((net*60/total,net,commodity,buy,sell,units,buy_age,sell_age,total,left,path))
    results.sort(key=lambda r:(-r[0],-r[1],r[2],r[3],r[4]))
    lines=[f'One-way cached trade + recorded fuel plan [{patch}]. Screened {len(candidates)} highest-net shortlist candidates, not the entire market.',
           f'{len(results)} feasible; {missing} unmapped or same-location; {unreachable} no feasible route; {limited} search-limited. {conflicts} conflicting terminal groups excluded.']
    for hourly,net,commodity,buy,sell,units,buy_age,sell_age,total,left,path in results[:5]:
        lines.extend([f'{commodity}: {buy} → {sell}, {units} SCU; estimated net {net:,.2f} aUEC; {hourly:,.2f} aUEC/hour.',
                      f'  {total:g} min including handling; arrival fuel {left} ticks; quote ages {buy_age}, {sell_age}.',
                      *('  '+step for step in path)])
    if not results:lines.append('No feasible candidate in the screened shortlist.')
    lines.append('Starts at buy terminal; no repositioning or return included. Exact terminal names or explicit mappings only. Fuel graph is player-entered and not patch-verified. Include all expenses in fees; refuel prices, legality, access and actual stock/quotes must be verified. Independent alternatives, not combined trips.')
    return '\n'.join(lines)

def command(kb,args):
    if len(args) not in (9,10):raise ValueError('Use /cached-trade-fuel-plan patch | cargo SCU | budget | fees | age minutes | fuel capacity | initial fuel | reserve | handling minutes | optional terminal mapping JSON')
    patch=args[0]
    cargo,budget,fees,age=(number(v,0,1e12) for v in args[1:5])
    capacity,initial,reserve=map(ticks,args[5:8])
    return plan(kb,patch,cargo,budget,fees,age,capacity,initial,reserve,args[8],mapping(args[9]) if len(args)==10 else {})
