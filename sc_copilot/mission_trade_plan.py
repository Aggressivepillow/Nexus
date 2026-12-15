"""Single confirmed manual mission plus optional cached one-commodity trade."""
import math
import time
from .engineering import decode
from .core import strict_small_json
from .mission_economy import integer,label
from .fuel_routes import solve
from .community_cache import TTL
from .mission_tools import spread_candidates

FIELDS={'patch','origin','destination','mission','confirmed','reward','mission_cost','operating_cost',
        'budget','cargo','capacity','fuel','reserve','mission_minutes','mission_fuel','mission_deadline',
        'return_deadline','commodity','buy_terminal','sell_terminal','trade_fee','load_minutes','unload_minutes','quote_age'}

def validate(obj):
    if not isinstance(obj,dict) or set(obj)!=FIELDS or type(obj['confirmed']) is not bool:
        raise ValueError('Expected complete mission-trade scenario; see MISSION-TRADE-PLAN.md.')
    p=dict(obj)
    for k in ('patch','origin','destination','mission','commodity','buy_terminal','sell_terminal'):
        p[k]=label(p[k])
    if p['patch'].casefold() in ('unknown','any','unversioned') or p['origin']==p['destination'] or p['buy_terminal'].casefold()==p['sell_terminal'].casefold():
        raise ValueError('Require known exact patch and distinct endpoints and terminals.')
    for k in ('reward','mission_cost','operating_cost','budget','trade_fee'):
        p[k]=integer(p[k],0,10**12)
    p['cargo']=integer(p['cargo'],1,10000)
    p['capacity']=integer(p['capacity'],1,10000)
    p['reserve']=integer(p['reserve'],0,p['capacity']-1)
    p['fuel']=integer(p['fuel'],p['reserve'],p['capacity'])
    p['mission_fuel']=integer(p['mission_fuel'],0,10000)
    for k in ('mission_minutes','mission_deadline','return_deadline'):
        p[k]=integer(p[k],1,10080)
    for k in ('load_minutes','unload_minutes'):
        p[k]=integer(p[k],0,10080)
    p['quote_age']=integer(p['quote_age'],1,1440)
    return p

def compare(kb,obj,*,now=None):
    p=validate(obj)
    if not p['confirmed']:return 'Mission not confirmed by player; combined estimate withheld.'
    fixed=p['mission_cost']+p['operating_cost']
    if fixed>p['budget']:return 'Budget insufficient for entered mission and operating expenses; estimate withheld.'
    now=time.time() if now is None else now
    if type(now) not in (int,float) or not math.isfinite(now) or now<=0:raise ValueError('Invalid clock.')
    with kb.connect() as db:
        db.execute('BEGIN')
        existing={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        edges=db.execute('SELECT origin,destination,minutes,fuel FROM fuel_edges LIMIT 1001').fetchall() if 'fuel_edges' in existing else []
        stops=dict(db.execute('SELECT location,minutes FROM refuel_stops LIMIT 201')) if 'refuel_stops' in existing else {}
        quote=db.execute('SELECT fetched,body FROM market_cache WHERE commodity=?',(p['commodity'],)).fetchone() if 'market_cache' in existing else None
    def route(load,unload):
        if min(p['mission_deadline'],p['return_deadline'])<=load:return None
        return solve(edges,stops,p['origin'],p['destination'],p['capacity'],p['fuel'],p['reserve'],
                     round_trip_work=(p['mission_minutes']+unload,p['mission_fuel']),
                     work_deadline=p['mission_deadline']-load,return_deadline=p['return_deadline']-load)
    lines=[f"Mission/trade round-trip comparison [{p['patch']}]: {p['mission']} at {p['destination']}.",
           'Player confirms mission and terminal-to-location mapping; cached UEX observations only.',
           f"Mission reward {p['reward']:,}; mission entry/other mission costs {p['mission_cost']:,}; all round-trip operating costs {p['operating_cost']:,} aUEC.",
           'Reserve all entered expenses before cargo purchase; no mission reward used to finance cargo.']
    base=route(0,0)
    if base is None:
        return '\n'.join(lines+['Mission-only round trip infeasible within entered fuel reserve and deadlines; combined estimate withheld.'])
    minutes,left,path=base
    base_net=p['reward']-fixed
    lines.extend([f'Mission only: {minutes:g} min, return fuel {left} ticks, net {base_net:,.2f} aUEC; {base_net*60/minutes:,.2f} aUEC/hour.',
                  *('  '+x for x in path)])
    def finish(reason):
        return '\n'.join(lines+[reason,'Manual network and confirmed inputs only; verify actual access, eligibility, payment, fuel and expenses.'])
    if not quote or type(quote[0]) not in (int,float) or not 0<=now-quote[0]<=TTL:
        return finish('Combined estimate withheld: no retrieval-fresh commodity cache.')
    if fixed+p['trade_fee']>p['budget']:
        return finish('Combined estimate withheld: budget insufficient for all entered fees.')
    data=strict_small_json(quote[1])
    if not isinstance(data,list) or len(data)>500:raise ValueError('Invalid cached report set.')
    # Keep all observations of the selected exact names, so conflicts cannot be cherry-picked.
    terminal_keys={p['buy_terminal'].casefold(),p['sell_terminal'].casefold()}
    selected=[r for r in data if isinstance(r,dict) and isinstance(r.get('terminal_name'),str) and r['terminal_name'].strip().casefold() in terminal_keys]
    # Prevent reverse-direction results from obscuring the exact intended pair.
    options,conflicts=spread_candidates(selected,p['commodity'],p['patch'],p['cargo'],p['budget']-fixed,p['trade_fee'],now=now,max_age=p['quote_age']*60)
    trades=[r for r in options if r[1].strip().casefold()==p['buy_terminal'].casefold() and r[2].strip().casefold()==p['sell_terminal'].casefold()]
    if len(trades)!=1:return finish(f'Combined estimate withheld: no unique profitable fresh quote pair; {conflicts} conflicting terminal groups.')
    net,buy,sell,units,buy_age,sell_age=trades[0]
    trip=route(p['load_minutes'],p['unload_minutes'])
    if trip is None:return finish('Combined round trip infeasible after loading/unloading time; mission-only estimate retained.')
    travel,left,path=trip
    total=travel+p['load_minutes']
    combined=base_net+net
    hourly=combined*60/total
    baseline=base_net*60/minutes
    lines.extend([f"Combined: {p['commodity']}, {units} SCU, {buy} → {sell}; trade margin after trade fee {net:,.2f} aUEC.",
                  f'Quote ages: buy {buy_age}; sell {sell_age}. Quotes may expire or change during travel.',
                  f'Combined total: {total:g} min, return fuel {left} ticks, net {combined:,.2f} aUEC; {hourly:,.2f} aUEC/hour.',
                  f'Incremental net {net:,.2f} aUEC; hourly difference {hourly-baseline:+,.2f} aUEC/hour.',
                  f"Load at origin: {p['load_minutes']} min before departure. Unloading counted with mission work before the completion deadline.",
                  *('  '+x for x in path),
                  'Higher estimated hourly earnings: '+('combined' if hourly>baseline else 'mission only' if hourly<baseline else 'equal')+'.'])
    return finish('Trade consumes no separate work fuel; include extra handling fuel in mission fuel if needed. All fuel, repair, service and return expenses must be entered once; no cargo loss or route-dependent price model. No live purchase, sale or contract action.')

def command(kb,args):
    if len(args)!=1:raise ValueError('Use /mission-trade-plan JSON scenario.')
    return compare(kb,decode(args[0]))
