"""Fuel-constrained route search over player-measured directed edges.
Uses integer fuel ticks (caller chooses unit); refill only at declared stops.
"""
import heapq
import math
from .operations import number
from .gameplay import named

HELP='/fuel-edge-set origin | destination | minutes | fuel ticks; /fuel-edge-remove origin | destination; /refuel-set location | minutes; /refuel-remove location; /fuel-network; /fuel-route origin | destination | capacity ticks | starting ticks | reserve ticks; /fuel-trip-estimate origin | destination | capacity | starting fuel | reserve | mission reward | trade net | additional expenses | work minutes; /fuel-round-trip origin | destination | capacity | starting fuel | reserve | work minutes | work fuel ticks; /fuel-round-trip-estimate origin | destination | capacity | starting fuel | reserve | work minutes | work fuel | work deadline | return deadline | reward | trade net | additional costs'


def ticks(v,lo=0):
    value=number(v,lo,10000)
    if value!=int(value):raise ValueError('Enter whole fuel ticks, using one consistent unit.')
    return int(value)


def solve(edges,stops,start,end,capacity,initial,reserve,*,round_trip_work=None,work_deadline=None,return_deadline=None):
    if not 0<=reserve<=initial<=capacity<=10000 or reserve==capacity:raise ValueError('Require reserve <= starting fuel <= capacity, and usable capacity above reserve.')
    if len(edges)>1000 or len(stops)>200:raise ValueError('Network exceeds supported size.')
    if work_deadline is not None or return_deadline is not None:
        if round_trip_work is None:raise ValueError('Deadlines require a round trip.')
        if work_deadline is not None:work_deadline=number(work_deadline,0.01,10080)
        if return_deadline is not None:return_deadline=number(return_deadline,0.01,10080)
    if round_trip_work is not None:
        if start==end:raise ValueError('Select distinct mission endpoints.')
        work_minutes,work_fuel=round_trip_work
        work_minutes=number(work_minutes,0,10080);work_fuel=ticks(work_fuel)
        if work_fuel>capacity-reserve:return None
    graph={}
    for a,b,minutes,fuel in edges:
        if not math.isfinite(minutes) or minutes<=0 or type(fuel) is not int or fuel<0:raise ValueError('Invalid edge.')
        graph.setdefault(a,[]).append((b,minutes,fuel))
    if any(not math.isfinite(t) or t<=0 for t in stops.values()):raise ValueError('Invalid refueling duration.')
    # Phase 0 = work not completed; phase 1 = returning after work.
    initial_state=(start,initial,0)
    frontier=[(0.0,start,-initial,0)];best={initial_state:0.0};previous={}; expansions=0
    while frontier:
        elapsed,node,negative,phase=heapq.heappop(frontier); remaining=-negative
        state=(node,remaining,phase)
        if best.get(state)!=elapsed:continue
        if (round_trip_work is None and node==end) or (round_trip_work is not None and phase==1 and node==start):
            path=[]
            while state!=initial_state:
                state,note=previous[state];path.append(note)
            return elapsed,remaining,tuple(reversed(path))
        expansions+=1
        if expansions>100000:raise ValueError('Search limit reached; reduce network or fuel tick precision.')
        options=[(b,minutes,remaining-fuel,phase,f'{node} → {b}: {minutes:g} min, {fuel} fuel ticks') for b,minutes,fuel in graph.get(node,[]) if remaining-fuel>=reserve]
        if node in stops and remaining<capacity:options.append((node,stops[node],capacity,phase,f'Refuel at {node}: {stops[node]:g} min'))
        if round_trip_work is not None and node==end and phase==0 and remaining-work_fuel>=reserve:
            options.append((node,work_minutes,remaining-work_fuel,1,f'Mission work at {node}: {work_minutes:g} min, {work_fuel} fuel ticks'))
        for dest,duration,left,next_phase,note in options:
            time=elapsed+duration;next_state=(dest,left,next_phase)
            if return_deadline is not None and time>return_deadline:continue
            if work_deadline is not None and phase==0 and time>work_deadline:continue
            if time<best.get(next_state,float('inf')):
                if len(best)>=100000 or len(frontier)>=100000:raise ValueError('Search limit reached; reduce network or fuel tick precision.')
                best[next_state]=time;previous[next_state]=(state,note);heapq.heappush(frontier,(time,dest,-left,next_phase))
    return None


def tables(db):
    db.execute('CREATE TABLE IF NOT EXISTS fuel_edges (origin TEXT, destination TEXT, minutes REAL NOT NULL, fuel INTEGER NOT NULL, PRIMARY KEY(origin,destination))')
    db.execute('CREATE TABLE IF NOT EXISTS refuel_stops (location TEXT PRIMARY KEY, minutes REAL NOT NULL)')



def trip_estimate(edges,stops,start,end,capacity,initial,reserve,reward,trade,costs,work):
    """Estimate one-way earnings on the fastest feasible recorded fuel route."""
    if start==end:raise ValueError('Select distinct trip endpoints.')
    reward=number(reward,0,1e12);trade=number(trade,-1e12,1e12)
    costs=number(costs,0,1e12);work=number(work,0,10080)
    result=solve(edges,stops,start,end,capacity,initial,reserve)
    if result is None:return 'No feasible route in entered network with requested reserve; earnings estimate withheld.'
    elapsed,left,path=result
    total=elapsed+work
    net=reward+trade-costs
    return '\n'.join([
        f'One-way fuel-constrained trip: {start} → {end}; fastest feasible recorded route.',
        f'Travel and refueling {elapsed:g} min; work {work:g} min; total {total:g} min; arrival fuel {left} ticks; reserve {reserve} ticks.',
        f'Mission reward {reward:,.2f}; trade net {trade:,.2f}; additional expenses {costs:,.2f}; estimated net {net:,.2f} aUEC; {net*60/total:,.2f} aUEC/hour.',
        *path,
        'Manual inputs only. Enter additional fuel, repair and other costs not already included in trade net. Work fuel use, return route, current access, eligibility and prices are not verified.'
    ])



def round_trip_estimate(edges,stops,start,end,capacity,initial,reserve,work,work_fuel,work_deadline,return_deadline,reward,trade,costs):
    """Deadline-constrained whole trip; work deadline is completion, not arrival."""
    work=number(work,0,10080);work_fuel=ticks(work_fuel)
    work_deadline=number(work_deadline,0.01,10080);return_deadline=number(return_deadline,0.01,10080)
    reward=number(reward,0,1e12);trade=number(trade,-1e12,1e12);costs=number(costs,0,1e12)
    result=solve(edges,stops,start,end,capacity,initial,reserve,round_trip_work=(work,work_fuel),work_deadline=work_deadline,return_deadline=return_deadline)
    if result is None:return 'No feasible round trip under both entered deadlines and fuel reserve; earnings estimate withheld.'
    elapsed,left,path=result
    net=reward+trade-costs
    return '\n'.join([
        f'Deadline-constrained round trip: {start} → {end} → {start}.',
        f'Work must finish within {work_deadline:g} min of departure; return within {return_deadline:g} min.',
        f'Total {elapsed:g} min including work and refueling; return deadline slack {return_deadline-elapsed:g} min; return fuel {left} ticks; reserve {reserve} ticks.',
        f'Mission reward {reward:,.2f}; trade net {trade:,.2f}; additional expenses {costs:,.2f}; estimated net {net:,.2f} aUEC; {net*60/elapsed:,.2f} aUEC/hour.',
        *path,
        'Fastest complete feasible route in entered network, not maximum profit over route-dependent expenses. Include return and refueling costs not already in trade net. Deadlines, access and payment require in-game verification.'
    ])


def command(kb,verb,args):
    if verb not in ('/fuel-edge-set','/fuel-edge-remove','/refuel-set','/refuel-remove','/fuel-network','/fuel-route','/fuel-trip-estimate','/fuel-round-trip','/fuel-round-trip-estimate'):return None
    def location(v):return named(kb,'locations',v)['name']
    with kb.connect() as db:
        tables(db)
        if verb=='/fuel-edge-set' and len(args)==4:
            a,b=map(location,args[:2]);m=number(args[2],.01,10080);f=ticks(args[3]);
            if a==b:raise ValueError('Select two distinct locations.')
            if not db.execute('SELECT 1 FROM fuel_edges WHERE origin=? AND destination=?',(a,b)).fetchone() and db.execute('SELECT count(*) FROM fuel_edges').fetchone()[0]>=1000:raise ValueError('Edge limit reached.')
            db.execute('INSERT OR REPLACE INTO fuel_edges VALUES (?,?,?,?)',(a,b,m,f));return 'Saved player-entered directional fuel leg.'
        if verb=='/fuel-edge-remove' and len(args)==2:
            db.execute('DELETE FROM fuel_edges WHERE origin=? AND destination=?',args);return 'Matching leg removed if present.'
        if verb=='/refuel-set' and len(args)==2:
            a=location(args[0]);m=number(args[1],.01,10080)
            if not db.execute('SELECT 1 FROM refuel_stops WHERE location=?',(a,)).fetchone() and db.execute('SELECT count(*) FROM refuel_stops').fetchone()[0]>=200:raise ValueError('Stop limit reached.')
            db.execute('INSERT OR REPLACE INTO refuel_stops VALUES (?,?)',(a,m));return 'Saved player-declared refill location; actual access unverified.'
        if verb=='/refuel-remove' and len(args)==1:
            db.execute('DELETE FROM refuel_stops WHERE location=?',args);return 'Matching refill stop removed if present.'
        edges=db.execute('SELECT * FROM fuel_edges ORDER BY origin,destination').fetchall();stops=dict(db.execute('SELECT * FROM refuel_stops ORDER BY location'))
    if verb=='/fuel-network' and not args:
        return '\n'.join(['Player-entered fuel network (one consistent tick unit; verify access and patch).']+[f'{a} → {b}: {m:g} min, {f} ticks' for a,b,m,f in edges[:100]]+[f'Refill at {a}: {m:g} min' for a,m in list(stops.items())[:100]])
    if verb=='/fuel-round-trip-estimate' and len(args)==12:
        a,b=map(location,args[:2]);cap,initial,reserve=map(ticks,args[2:5])
        return round_trip_estimate(edges,stops,a,b,cap,initial,reserve,*args[5:])
    if verb=='/fuel-round-trip' and len(args)==7:
        a,b=map(location,args[:2]);cap,initial,reserve=map(ticks,args[2:5]);work=number(args[5],0,10080);fuel=ticks(args[6])
        result=solve(edges,stops,a,b,cap,initial,reserve,round_trip_work=(work,fuel))
        if result is None:return 'No feasible round trip with entered mission work and requested reserve.'
        elapsed,left,path=result
        return '\n'.join([f'Fastest feasible recorded round trip: {elapsed:g} min including mission work and refueling; return fuel {left} ticks; minimum reserve {reserve}.',*path,'Manual network only; work fuel deducted once at destination. Verify actual fuel, mission requirements, patch and service access.'])
    if verb=='/fuel-trip-estimate' and len(args)==9:
        a,b=map(location,args[:2]);cap,initial,reserve=map(ticks,args[2:5])
        return trip_estimate(edges,stops,a,b,cap,initial,reserve,*args[5:])
    if verb=='/fuel-route' and len(args)==5:
        a,b=map(location,args[:2]);cap,initial,reserve=map(ticks,args[2:]);r=solve(edges,stops,a,b,cap,initial,reserve)
        if r is None:return 'No feasible route in entered network with requested reserve.'
        elapsed,left,path=r
        return '\n'.join([f'Fastest feasible recorded route: {elapsed:g} min, arrival fuel {left} ticks, minimum reserve {reserve}.']+list(path)+['Player estimates only: verify actual fuel, patch, route and service access.'])
    raise ValueError('Invalid fuel network arguments. '+HELP)
