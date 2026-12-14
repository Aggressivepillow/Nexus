"""Independent hypothetical departure plans, never live route or market predictions."""
from copy import deepcopy
from .expedition import validate,plan
from .engineering import decode
from .condition_planner import name
from .mission_economy import integer


def review(obj):
    if not isinstance(obj,dict) or set(obj)!={'scenario','alternatives'}:raise ValueError('Expected scenario and alternatives.')
    base=obj['scenario'];validate(base)
    alternatives=obj['alternatives']
    if not isinstance(alternatives,list) or not 1<=len(alternatives)<=4:raise ValueError('Enter 1–4 contingency cases.')
    cases=[('Baseline',base)];seen={'baseline'}
    for alt in alternatives:
        required={'name','closed_legs','closed_refuel','fuel_percent','task_net'}
        optional={'cancelled_tasks','travel_time_percent'}
        if not isinstance(alt,dict) or not required<=set(alt) or not set(alt)<=required|optional:
            raise ValueError('Case needs name, closed_legs, closed_refuel, fuel_percent and task_net; optional cancelled_tasks and travel_time_percent.')
        title=name(alt['name'])
        if title.casefold() in seen:raise ValueError('Duplicate contingency label.')
        seen.add(title.casefold())
        legs=alt['closed_legs'];stops=alt['closed_refuel'];net=alt['task_net']
        if not isinstance(legs,list) or len(legs)>144 or not isinstance(stops,list) or len(stops)>12 or not isinstance(net,dict) or len(net)>8:
            raise ValueError('Invalid contingency lists or task net map.')
        known={(a,b) for a,b,_,_ in base['legs']};closed=set()
        for leg in legs:
            if not isinstance(leg,list) or len(leg)!=2:raise ValueError('Closed leg requires origin and destination.')
            key=tuple(map(name,leg))
            if key not in known or key in closed:raise ValueError('Unknown or duplicate closed leg.')
            closed.add(key)
        closed_stops=[name(s) for s in stops]
        if len(set(closed_stops))!=len(closed_stops) or not set(closed_stops)<=set(base['refuel']):raise ValueError('Unknown or repeated refuel closure.')
        if not set(net)<={t['name'] for t in base['tasks']}:raise ValueError('Unknown task net override.')
        cancelled=alt.get('cancelled_tasks',[])
        if not isinstance(cancelled,list) or len(cancelled)>8 or any(not isinstance(t,str) for t in cancelled):raise ValueError('Invalid cancelled task list.')
        if len(set(cancelled))!=len(cancelled) or not set(cancelled)<={t['name'] for t in base['tasks']}:raise ValueError('Unknown or repeated cancelled task.')
        pct=integer(alt['fuel_percent'],100,300)
        delay=integer(alt.get('travel_time_percent',100),100,300)
        scenario=deepcopy(base)
        scenario['legs']=[[a,b,(m*delay+99)//100,(f*pct+99)//100] for a,b,m,f in base['legs'] if (a,b) not in closed]
        # Costs above capacity can never be feasible; remove those legs instead of clipping consumption.
        scenario['legs']=[leg for leg in scenario['legs'] if leg[3]<=scenario['capacity'] and leg[2]<=scenario['minutes']]
        scenario['refuel']={k:v for k,v in base['refuel'].items() if k not in closed_stops}
        for t in scenario['tasks']:
            if t['name'] in net:t['net']=integer(net[t['name']],-10**9,10**9)
            if t['name'] in cancelled:t['confirmed']=False
        cases.append((title,scenario))
    results=[(title,plan(s)) for title,s in cases]
    lines=['Independent manual departure contingency analysis. Travel fuel and travel time rounded upward; task fuel, task duration and refill duration unchanged. Each case is reoptimized, not one guaranteed robust itinerary.']
    baseline=results[0][1]['destinations']
    for case_index,(title,result) in enumerate(results):
        lines.append(title+':')
        if result['blocked_prerequisites']:lines.append('  Blocked by unconfirmed prerequisite chain: '+', '.join(result['blocked_prerequisites']))
        if result['excluded_unconfirmed']:lines.append('  Excluded unconfirmed or cancelled: '+', '.join(result['excluded_unconfirmed']))
        for i,r in enumerate(result['destinations']):
            lines.append('  '+r['destination']+': '+(f"{r['minutes']} min | net {r['net']:,} aUEC | arrival fuel {r['fuel']} ticks" if r['feasible'] else 'no feasible route'))
            if not r['feasible']:continue
            lines.append('    Selected tasks: '+(', '.join(r['tasks']) or 'none'))
            prior=baseline[i]
            if case_index and prior['feasible']:
                lines.append(f"    Change vs baseline: net {r['net']-prior['net']:+,} aUEC; duration {r['minutes']-prior['minutes']:+} min; arrival fuel {r['fuel']-prior['fuel']:+} ticks.")
                dropped=[t for t in prior['tasks'] if t not in r['tasks']];added=[t for t in r['tasks'] if t not in prior['tasks']]
                if dropped:lines.append('    Dropped objectives: '+', '.join(dropped))
                if added:lines.append('    Added objectives: '+', '.join(added))
    lines.append('Endpoint sensitivity across all entered cases:')
    for i,dest in enumerate(base['destinations']):
        rows=[r['destinations'][i] for _,r in results];ok=[r for r in rows if r['feasible']]
        lines.append(f"{dest}: {len(ok)}/{len(rows)} cases feasible"+(f"; lowest modeled optimized net {min(r['net'] for r in ok):,} aUEC; longest optimized duration {max(r['minutes'] for r in ok)} min" if ok else ''))
    lines.append('No closure, fuel-rate, profit or availability forecast. Replan from actual position and resources if conditions change.')
    return '\n'.join(lines)


def command(kb,verb,args):
    if verb!='/expedition-contingencies':return None
    if len(args)!=1:raise ValueError('Use /expedition-contingencies JSON scenario.')
    return review(decode(args[0]))
