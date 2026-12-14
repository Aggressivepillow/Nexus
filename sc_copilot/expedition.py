"""Manual expedition planning on confirmed directed legs; no live navigation."""
import heapq
from .engineering import decode
from .condition_planner import name
from .mission_economy import integer

MAX_STATES=100000


def validate(obj):
    fields={'start','destinations','minutes','capacity','fuel','reserve','legs','refuel','tasks'}
    if not isinstance(obj,dict) or set(obj)!=fields:raise ValueError('Expected start, destinations, minutes, capacity, fuel, reserve, legs, refuel and tasks.')
    start=name(obj['start']);limit=integer(obj['minutes'],1,10080)
    capacity=integer(obj['capacity'],1,1000);reserve=integer(obj['reserve'],0,capacity-1)
    initial=integer(obj['fuel'],reserve,capacity)
    destinations=obj['destinations']
    if not isinstance(destinations,list) or not 1<=len(destinations)<=4:raise ValueError('Enter 1–4 acceptable final destinations.')
    destinations=[name(x) for x in destinations]
    if len(set(destinations))!=len(destinations):raise ValueError('Duplicate final destination.')
    nodes={start,*destinations};graph={};seen=set()
    legs=obj['legs']
    if not isinstance(legs,list) or len(legs)>144:raise ValueError('At most 144 directed legs.')
    for leg in legs:
        if not isinstance(leg,list) or len(leg)!=4:raise ValueError('Leg must be [origin,destination,minutes,fuel].')
        a,b=map(name,leg[:2]);minutes=integer(leg[2],1,10080);fuel=integer(leg[3],0,1000)
        if a==b or (a,b) in seen:raise ValueError('Duplicate or self leg.')
        seen.add((a,b));nodes.update((a,b));graph.setdefault(a,[]).append((b,minutes,fuel))
    stops=obj['refuel']
    if not isinstance(stops,dict) or len(stops)>12:raise ValueError('Refuel must map locations to full-refill minutes.')
    refuel={}
    for location,duration in stops.items():
        loc=name(location)
        if loc in refuel:raise ValueError('Duplicate refill location.')
        refuel[loc]=integer(duration,1,10080);nodes.add(loc)
    tasks=obj['tasks'];spec=[];names=[]
    if not isinstance(tasks,list) or len(tasks)>8:raise ValueError('At most eight tasks.')
    for task in tasks:
        if not isinstance(task,dict) or set(task)!={'name','location','minutes','fuel','deadline','net','requires','confirmed'} or type(task['confirmed']) is not bool:
            raise ValueError('Task requires name, location, minutes, fuel, deadline, net, requires and confirmed.')
        title,location=name(task['name']),name(task['location'])
        if title.casefold() in {n.casefold() for n in names}:raise ValueError('Duplicate task name.')
        names.append(title);nodes.add(location)
        requires=task['requires']
        if not isinstance(requires,list) or len(requires)>8 or any(not isinstance(x,str) for x in requires) or len(set(requires))!=len(requires):raise ValueError('Invalid prerequisites.')
        spec.append((location,integer(task['minutes'],1,10080),integer(task['fuel'],0,1000),
                     integer(task['deadline'],1,10080),integer(task['net'],-10**9,10**9),requires,task['confirmed']))
    if len(nodes)>12:raise ValueError('At most twelve locations.')
    if len({n.casefold() for n in nodes})!=len(nodes):raise ValueError('Use consistent location spelling and case.')
    req=[]
    for i,s in enumerate(spec):
        if any(n not in names or n==names[i] for n in s[5]):raise ValueError('Unknown or self prerequisite.')
        req.append(sum(1<<names.index(n) for n in s[5]))
    done=0
    for _ in names:done|=sum(1<<i for i,r in enumerate(req) if not r&~done and not done&(1<<i))
    if done!=(1<<len(names))-1:raise ValueError('Cyclic prerequisites.')
    return start,limit,capacity,reserve,initial,destinations,graph,refuel,spec,names,req


def plan(obj):
    start,limit,capacity,reserve,initial,destinations,graph,refuel,spec,names,req=validate(obj)
    net=[sum(s[4] for i,s in enumerate(spec) if mask&(1<<i)) for mask in range(1<<len(spec))]
    unconfirmed=sum(1<<i for i,s in enumerate(spec) if not s[6])
    blocked=unconfirmed
    for _ in names:
        blocked |= sum(1<<i for i,r in enumerate(req) if r&blocked and not blocked&(1<<i))
    reachable_tasks={d:0 for d in destinations}
    # Earliest arrival dominates later arrival for identical completed tasks, node and fuel.
    # No time-dependent availability, waiting or fuel prices are assumed.
    origin=(0,start,initial);best={origin:0};prev={};queue=[(0,origin)];final={}
    while queue:
        elapsed,state=heapq.heappop(queue)
        if best.get(state)!=elapsed:continue
        mask,node,fuel=state
        if node in destinations:
            reachable_tasks[node]|=mask
            rank=(-net[mask],elapsed,-fuel,mask)
            if node not in final or rank<final[node][0]:final[node]=(rank,state)
        options=[]
        for dest,duration,cost in graph.get(node,[]):
            if fuel-cost>=reserve:options.append(((mask,dest,fuel-cost),duration,f'Travel {node} → {dest}'))
        if node in refuel and fuel<capacity:options.append(((mask,node,capacity),refuel[node],f'Refuel at {node}'))
        for i,s in enumerate(spec):
            if s[0]!=node or blocked&(1<<i) or mask&(1<<i) or req[i]&~mask or fuel-s[2]<reserve or elapsed+s[1]>s[3]:continue
            options.append(((mask|1<<i,node,fuel-s[2]),s[1],f'Complete {names[i]}'))
        for dest,duration,action in options:
            finish=elapsed+duration
            if finish>limit or finish>=best.get(dest,10**10):continue
            if len(best)>=MAX_STATES or len(queue)>=MAX_STATES:raise ValueError('Search limit reached; reduce fuel precision, tasks or network.')
            best[dest]=finish;prev[dest]=(state,action,duration);heapq.heappush(queue,(finish,dest))
    results=[]
    for destination in destinations:
        if destination not in final:
            results.append({'destination':destination,'feasible':False});continue
        rank,state=final[destination];mask,_,fuel=state;path=[]
        while state!=origin:
            previous,action,duration=prev[state]
            path.append({'action':action,'minutes':duration,'elapsed':best[state],'fuel':state[2]})
            state=previous
        results.append({'destination':destination,'feasible':True,'net':-rank[0],'minutes':rank[1],'fuel':fuel,
                        'tasks':[n for i,n in enumerate(names) if mask&(1<<i)],'steps':list(reversed(path)),
                        'feasible_not_selected':[n for i,n in enumerate(names) if reachable_tasks[destination]&(1<<i) and not mask&(1<<i)],
                        'not_feasible':[n for i,n in enumerate(names) if not reachable_tasks[destination]&(1<<i) and not blocked&(1<<i)]})
    return {'destinations':results,'states':len(best),'reserve':reserve,
            'excluded_unconfirmed':[n for n,s in zip(names,spec) if not s[6]],
            'blocked_prerequisites':[n for i,n in enumerate(names) if blocked&(1<<i) and not unconfirmed&(1<<i)]}


def render(obj):
    result=plan(obj)
    lines=['Manual expedition scenarios — independent optimized routes from the entered start to each acceptable endpoint.',
           'Maximize entered task net, then minimize elapsed time, then maximize remaining fuel. Only confirmed tasks; deadlines measured from departure.']
    for r in result['destinations']:
        if not r['feasible']:
            lines.append(f"{r['destination']}: no feasible route in entered network.");continue
        lines.append(f"{r['destination']}: {r['minutes']} min | net {r['net']:,} aUEC | arrival fuel {r['fuel']} ticks (reserve {result['reserve']}).")
        for step in r['steps']:lines.append(f"  {step['action']} | elapsed {step['elapsed']} min | remaining {step['fuel']} ticks")
        if not r['steps']:lines.append('  Stay at starting location; no selected tasks.')
        if r['feasible_not_selected']:lines.append('  Individually feasible in another route, not selected by objective: '+', '.join(r['feasible_not_selected']))
        if r['not_feasible']:lines.append('  No feasible completion with this endpoint under entered time, fuel and dependencies: '+', '.join(r['not_feasible']))
    if result['excluded_unconfirmed']:lines.append('Excluded unconfirmed: '+', '.join(result['excluded_unconfirmed']))
    if result['blocked_prerequisites']:lines.append('Blocked by unconfirmed prerequisite chain: '+', '.join(result['blocked_prerequisites']))
    lines.append('Alternatives are independent departure plans, not escape routes from mid-trip. Enter a new scenario from actual position/fuel for replanning. No live navigation, access, fuel rate, mission availability or earnings guarantee; include travel/refuel costs in entered net estimates.')
    return '\n'.join(lines)


def command(kb,verb,args):
    if verb!='/expedition-plan':return None
    if len(args)!=1:raise ValueError('Use /expedition-plan JSON scenario.')
    return render(decode(args[0]))
