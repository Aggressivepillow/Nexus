"""One plan for a play session: contracts, trade runs, travel time and refuel stops together.

/run-plan orders the contracts you enter and the best saved UEX trade runs into one route that fits your time, cargo,
budget and quantum fuel. work_ask uses the same planner for "plan my next two hours". Travel comes from your own fuel
legs and leg times first, learned trips and ship estimates next, then a rough guess counted from location names
(trade_loop.hop). Every guess is marked. Nothing is fetched, nothing is sent to the game, and no model is called.
"""
import heapq
import math
from dataclasses import dataclass,field
from .fuel_advisor import LOW as RESERVE
from .operations import label,number
from .trade_here import key
from .trade_loop import hop

HELP=('/run-plan minutes | start location | cargo SCU | budget | quantum fuel (72, or 72/100 for fuel/tank size) | contracts '
      '(Name @ Place, pay, work minutes; or Name @ Pickup > Dropoff, pay, work minutes, SCU, optional deadline minutes; or none) | '
      'optional fuel per jump | optional minutes per jump')
JUMP_FUEL=10;JUMP_MINUTES=8   # rough guesses for one jump inside a system, used only where nothing better is known
LOADING=5;REFUELING=5         # assumed minutes per loading or unloading stop, and per refuel without a saved time
CONTRACTS=4;TRADES=3;STOPS=5;WAYPOINTS=12
MAX_STATES=25000


class TooMany(ValueError):
    pass


@dataclass(frozen=True)
class Job:
    name:str
    kind:str                  # 'contract' or 'trade'
    group:str                 # only one job of a group is done (the same trade at two sizes)
    pickup:str|None           # node key, None when there is nothing to load
    drop:str
    net:float
    work:float                # minutes at the drop
    scu:float=0
    load:float=LOADING
    deadline:float=math.inf
    buy:str='';sell:str='';age:str=''


@dataclass
class Leg:
    minutes:float
    fuel:float
    guess:str=''              # what is guessed: '', 'fuel', 'time', 'time and fuel'


@dataclass
class Result:
    net:float=0
    minutes:float=0
    fuel:float=0
    steps:list=field(default_factory=list)   # (kind, job or node, origin, minutes, elapsed, fuel left, guess)
    jobs:list=field(default_factory=list)


def search(start,fuel,tank,reserve,limit,cargo,legs,stops,jobs):
    """(best Result, best with contracts only, best with trades only, every improvement in time order).

    Earliest-first search over (job states, place). Refueling fills the tank. One trade cargo at a time, so the same
    budget is never spent twice; contract pay is not used to buy cargo."""
    graph={}
    for (a,b),leg in legs.items():graph.setdefault(a,[]).append((b,leg))
    origin=((0,)*len(jobs),start,fuel);previous={};most={}   # most: highest fuel reached so far per (states, place)
    queue=[(0.0,-fuel,0,origin)];count=popped=0;frontier=[];best={'all':None,'contract':None,'trade':None};best_at={}
    while queue:
        elapsed,_,_,mark=heapq.heappop(queue)
        states,node,left=mark
        if left<=most.get((states,node),-1):continue      # reached sooner with at least as much fuel
        most[states,node]=left;popped+=1
        if popped>MAX_STATES:raise TooMany('Too many options to plan at once; use fewer contracts or a shorter time.')
        if 1 not in states:
            net=sum(j.net for j,s in zip(jobs,states) if s==2);kinds={j.kind for j,s in zip(jobs,states) if s==2}
            if best['all'] is None or net>best['all'][0]:frontier.append(mark)
            for name in ('all','contract','trade'):
                if (name=='all' or kinds<={name}) and (best[name] is None or net>best[name][0]):best[name]=(net,mark)
            best_at.setdefault(mark,elapsed)
        held=[j for j,s in zip(jobs,states) if s==1];room=cargo-sum(j.scu for j in held)
        options=[]
        if node in stops and left<tank:options.append(((states,node,tank),stops[node],('refuel',node,node,'')))
        for i,(job,state) in enumerate(zip(jobs,states)):
            if state==0 and node==(job.pickup or job.drop):
                if any(s and other.group==job.group for other,s in zip(jobs,states)):continue
                if job.pickup is None:
                    if elapsed+job.work<=job.deadline:options.append(((states[:i]+(2,)+states[i+1:],node,left),job.work,('work',job,node,'')))
                elif job.scu<=room and not (job.kind=='trade' and any(h.kind=='trade' for h in held)):
                    options.append(((states[:i]+(1,)+states[i+1:],node,left),job.load,('load',job,node,'')))
            elif state==1 and node==job.drop and elapsed+job.work<=job.deadline:
                options.append(((states[:i]+(2,)+states[i+1:],node,left),job.work,('drop',job,node,'')))
        for place,leg in graph.get(node,()):
            if left-leg.fuel>=reserve-1e-9 or leg.fuel==0:options.append(((states,place,left-leg.fuel),leg.minutes,('fly',place,node,leg.guess)))
        for state,minutes,step in options:
            finish=elapsed+minutes
            if finish>limit or state[2]<=most.get(state[:2],-1):continue
            if state in previous and previous[state][3]<=finish:continue
            previous[state]=(mark,step,minutes,finish);count+=1
            heapq.heappush(queue,(finish,-state[2],count,state))
    def trace(mark):
        steps=[];at=mark
        while at!=origin:
            before,(kind,what,place,guess),minutes,finish=previous[at]
            steps.append((kind,what,place,minutes,finish,at[2],guess));at=before
        done=[j for j,s in zip(jobs,mark[0]) if s==2]
        return Result(sum(j.net for j in done),best_at[mark],mark[2],steps[::-1],done)
    return trace(best['all'][1]),trace(best['contract'][1]),trace(best['trade'][1]),[trace(f) for f in frontier]


def site(names):
    """A terminal-like row for trade_loop.hop from a name chain, system first ('Stanton','Hurston','Lorville')."""
    names=[n for n in names if n]
    if not names:return {}
    row={'terminal_name':names[-1],'space_station_name':names[-1]}
    if len(names)>1:row['star_system_name']=names[0];row['planet_name']=names[1]
    if len(names)>3:row['moon_name']=names[2]
    return row


def place_of(row,terminal):
    """The place a trade terminal is in: its station, city or outpost, else the terminal itself."""
    return next((row[f].strip() for f in ('space_station_name','city_name','outpost_name') if isinstance(row.get(f),str) and row[f].strip()),terminal)


class Places:
    """Everything the planner knows about the places in one plan. Nodes are folded names (trade_here.key)."""
    def __init__(self,kb):
        from .refuel_ask import locations
        self.rows=locations(kb);self.names={};self.sites={};self.chains={}

    def add(self,name,row=None,chain=None):
        node=key(name)
        if not node:raise ValueError('Name every place.')
        self.names.setdefault(node,name)
        if row is None:
            from .refuel_ask import area
            chain=chain or area(self.rows,name)
            if chain=='ambiguous':raise ValueError(f'There is more than one {name} in the location records; use a more exact place name.')
            if chain and len(chain)>1:
                self.names[node]=chain[-1] if key(chain[-1])==node else self.names[node]
                row=site(chain);self.chains.setdefault(node,list(chain))
        else:self.chains.setdefault(node,[n for n in (row.get('star_system_name'),row.get('planet_name'),row.get('moon_name'),name) if isinstance(n,str) and n])
        if row and node not in self.sites:self.sites[node]=row
        return node


def recorded(kb,trips=None,ship=None):
    """({(a, b): (minutes, fuel or None)}, {place: refuel minutes}, {node: name}) from the player's own records and ship estimates."""
    from .work_ask import legs as timed
    found={};stops={};names={}
    with kb.connect() as db:
        existing={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        edges=db.execute('SELECT origin,destination,minutes,fuel FROM fuel_edges LIMIT 1000').fetchall() if 'fuel_edges' in existing else []
        saved=db.execute('SELECT location,minutes FROM refuel_stops LIMIT 200').fetchall() if 'refuel_stops' in existing else []
    for name,minutes in saved:
        if type(minutes) in (int,float) and 0<minutes<=10080:stops[key(name)]=float(minutes);names[key(name)]=name
    if ship:
        import sqlite3
        from .travel_estimates import estimates
        try:found.update({(key(a),key(b)):(minutes,None) for (a,b),(minutes,_) in estimates(kb,ship).items()})
        except (ValueError,TypeError,AttributeError,sqlite3.Error,OSError,RecursionError,OverflowError):pass
    found.update({pair:(minutes,None) for pair,(minutes,_) in timed(kb,trips).items()})
    for a,b,minutes,fuel in edges:
        if type(minutes) in (int,float) and 0<minutes<=10080 and type(fuel) is int and fuel>=0:
            found[key(a),key(b)]=(float(minutes),float(fuel));names[key(a)]=a;names[key(b)]=b
    return found,stops,names


def network(places,known,relevant,jump_minutes,jump_fuel):
    """{(a, b): Leg}: recorded legs between every node, guessed ones only between the places the plan needs."""
    legs={};linked={n for pair,(_,fuel) in known.items() if fuel is not None for n in pair}
    # A place only known from your saved legs has no location to count jumps from, so only those legs lead to it.
    guessable={n for n in relevant if n in places.sites or n not in linked}
    for a in places.names:
        for b in places.names:
            if a==b:continue
            minutes,fuel=known.get((a,b),(None,None))
            if fuel is None:
                if minutes is None and not (a in guessable and b in guessable):continue
                jumps,sure=hop(places.sites.get(a,{}),places.sites.get(b,{}))
                fuel=jumps*jump_fuel
                legs[a,b]=Leg(jumps*jump_minutes if minutes is None else minutes,fuel,'' if jumps==0 and sure else 'time and fuel' if minutes is None else 'fuel')
            else:legs[a,b]=Leg(minutes,fuel)
    # A detour over guessed legs must not look shorter than the leg you measured, so raise the guesses it is made of.
    raised={}
    for (a,c),leg in legs.items():
        if leg.guess=='time and fuel':continue
        for x in places.names:
            first,second=legs.get((a,x)),legs.get((x,c))
            if first is None or second is None or not second.guess:continue
            old=raised.get((x,c),(0,0))
            raised[x,c]=(max(old[0],0 if 'time' not in second.guess else leg.minutes-first.minutes),max(old[1],0 if leg.guess else leg.fuel-first.fuel))
    for pair,(minutes,fuel) in raised.items():
        leg=legs[pair];leg.minutes=max(leg.minutes,minutes);leg.fuel=max(leg.fuel,fuel)
    return legs


def trade_jobs(kb,places,start,cargo,reserved,budget,jump_minutes,now):
    """(up to TRADES sets of trade jobs from saved prices near the start, why there are none)."""
    from .trade_ask import ago,runs,stamp
    chain=places.chains.get(start)
    if not chain:return [],f'I do not know where {places.names[start]} is, so I left trading out.'
    found,records,fresh,_=runs(kb,chain,cargo,budget,now)
    if not fresh:return [],('The saved commodity prices are more than a day old' if records else 'I have no saved commodity prices')+', so I left trading out.'
    from .trade_ask import judge
    found=[k[0] for k in judge(kb,found,{},chain)[0]]      # no illegal goods or boxes that do not fit
    ranked=[]
    for run in found:
        _,_,commodity,buy,sell,units,net,_,_,_,_,origin,target=run
        a,b=place_of(origin,buy),place_of(target,sell)
        if key(a)==key(b):continue
        jumps=hop(places.sites[start],origin)[0]+hop(origin,target)[0]
        ranked.append((net/(jumps*jump_minutes+2*LOADING),net,commodity,buy,sell,units,a,b,origin,target))
    ranked.sort(key=lambda r:(-r[0],-r[1],r[2],r[3],r[4]))
    jobs=[];used=set()
    for _,net,commodity,buy,sell,units,a,b,origin,target in ranked:
        if commodity.casefold() in used:continue      # the same stock or demand is not counted twice
        used.add(commodity.casefold())
        times=[t for t in (stamp(origin),stamp(target)) if t is not None]
        age='reported '+ago(now-min(times)) if len(times)==2 else 'report age unknown'
        pick,drop=places.add(a,origin),places.add(b,target);free=int(cargo-reserved)
        for size in sorted({units,min(units,free)},reverse=True):
            if size>0:jobs.append(Job(f'{size:g} SCU of {commodity}','trade',commodity.casefold(),pick,drop,net*size/units,LOADING,size,buy=buy,sell=sell,age=age))
        if len(used)==TRADES:break
    return jobs,'' if jobs else 'I see no profitable trade run near your start in the saved prices.'


def add_stops(places,known_stops,jobs,start):
    """{node: refuel minutes}: your saved stops, plus stations near the plan whose record lists refueling."""
    from .refuel_ask import area,near,stations
    found={n:m for n,m in known_stops.items() if n in places.names}
    listed=stations(places.rows);wanted=[start]+[n for j in jobs for n in (j.pickup,j.drop) if n]
    for node in dict.fromkeys(wanted):
        chain=places.chains.get(node)
        if not chain:continue
        tier,rows=near(places.rows,listed,chain)
        if tier is None:continue
        for row in rows[:1]:
            if len(found)>=STOPS and key(row['name']) not in places.names:continue
            names=area(places.rows,row['name'])
            if not isinstance(names,list):continue
            # A Lagrange station's record hangs off the star, so give it the planet its name belongs to.
            if len(names)==2 and tier==1:names=[names[0],chain[1],names[1]]
            found.setdefault(places.add(row['name'],chain=names),REFUELING)
    return found


def build(kb,start,contracts,limit,cargo,budget,fuel,tank=100,*,chain=None,jump_fuel=JUMP_FUEL,jump_minutes=JUMP_MINUTES,trips=None,ship=None,now):
    """(places, search result, notes). contracts: parsed dicts; start: place name; chain: its live location names."""
    places=Places(kb);known,saved_stops,names=recorded(kb,trips,ship);notes=[]
    first=places.add(start,chain=chain);jobs=[]
    for c in contracts:
        pickup=places.add(c['pickup']) if c['pickup'] else None
        jobs.append(Job(c['name'],'contract','contract '+c['name'].casefold(),pickup,places.add(c['place']),c['pay'],c['work'],c['scu'],deadline=c['deadline']))
    heavy=[j.name for j in jobs if j.scu>cargo]
    if heavy:notes.append('Needs more cargo space than you have: '+', '.join(heavy)+'.')
    trades,why=trade_jobs(kb,places,first,cargo,sum(j.scu for j in jobs if j.scu<=cargo),budget,jump_minutes,now) if cargo and budget else ([],'')
    if why:notes.append(why)
    jobs+=trades
    needed=set(places.names)
    # Places on your saved legs work as waypoints, the ones touching the plan first.
    touching=sorted({n for pair in known if known[pair][1] is not None for n in pair}-needed,key=lambda n:(not any(n in p and (p[0] in needed or p[1] in needed) for p in known),n))
    for node in touching[:WAYPOINTS]:places.names.setdefault(node,names[node])
    for node in saved_stops:
        if node not in places.names and len(places.names)<len(needed)+WAYPOINTS:places.add(names[node]);needed.add(node)
    stops=add_stops(places,saved_stops,jobs,first)
    relevant=needed|set(stops)
    lost=[places.names[n] for n in sorted(needed) if n not in places.sites and not any(n in pair for pair in known)]
    if lost:notes.append('I have no location record for '+', '.join(lost)+', so I counted one jump. Check the spelling.')
    legs=network(places,known,relevant,jump_minutes,jump_fuel)
    while True:
        try:return places,search(first,fuel,tank,tank*RESERVE/100,limit,cargo,legs,stops,jobs),notes,jobs
        except TooMany:
            # Weigh fewer trade runs rather than give up; they are listed best first.
            last=next((j.group for j in reversed(jobs) if j.kind=='trade'),None)
            if last is None:raise
            jobs=[j for j in jobs if j.group!=last];left=len({j.group for j in jobs if j.kind=='trade'})
            notes=[n for n in notes if not n.startswith('To keep')]+[f'To keep planning quick I weighed only {left} trade run'+('s' if left!=1 else '')+' with these contracts.']


def parse_contracts(text):
    """[{'name','pickup','place','pay','work','scu','deadline'}] from 'Name @ [Pickup >] Place, pay, minutes[, SCU[, deadline]]; ...'."""
    if text.strip().casefold() in ('','none','-'):return []
    entries=[e for e in text.split(';') if e.strip()]
    if len(entries)>CONTRACTS:raise ValueError(f'Enter up to {CONTRACTS} contracts, separated by ;')
    found=[]
    for entry in entries:
        name,at,rest=entry.partition('@');parts=[p.strip() for p in rest.split(',')]
        if not at or not 3<=len(parts)<=5:raise ValueError('Write a contract as Name @ Place, pay, work minutes (no commas inside numbers).')
        ends=[label(p.strip()) for p in parts[0].split('>')]
        if len(ends)>2:raise ValueError('A contract has one pickup and one dropoff: Name @ Pickup > Dropoff, pay, minutes, SCU.')
        scu=number(parts[3],0,1e6) if len(parts)>3 else 0
        if scu and len(ends)==1:raise ValueError('Cargo needs a pickup: Name @ Pickup > Dropoff, pay, minutes, SCU.')
        found.append({'name':label(name.strip()),'pickup':ends[0] if len(ends)==2 else None,'place':ends[-1],'pay':number(parts[1],0,1e10),
                      'work':number(parts[2],1,1440),'scu':scu,'deadline':number(parts[4],1,1440) if len(parts)>4 else math.inf})
    if len({c['name'].casefold() for c in found})!=len(found):raise ValueError('Give each contract its own name.')
    return found


def clock(minutes):
    m=math.ceil(minutes-1e-9);return f'{m//60}:{m%60:02d}'


def duration(minutes):
    m=math.ceil(minutes-1e-9);hours,rest=divmod(m,60)
    if not hours:return f'{m} minute'+('s' if m!=1 else '')
    return f'{hours} hour'+('s' if hours!=1 else '')+(f' {rest} minutes' if rest else '')


def lines(result,places,unit='%'):
    """Numbered steps, each with the time it is finished and the quantum fuel left."""
    out=[]
    for kind,what,place,minutes,finish,left,guess in result.steps:
        if kind=='fly':
            text=f'Fly from {places.names[place]} to {places.names[what]}, {minutes:.0f} min'+(f' ({guess} guessed)' if guess else '')
        elif kind=='refuel':text=f'Refuel at {places.names[what]}, {minutes:.0f} min'
        elif kind=='load':text=(f'Buy {what.name} at {what.buy} ({what.age})' if what.kind=='trade' else f'Load {what.name} at {places.names[place]}')+f', {minutes:.0f} min'
        elif kind=='drop':text=(f'Sell {what.name} at {what.sell}, about {what.net:,.0f} aUEC profit' if what.kind=='trade' else f'Deliver {what.name} at {places.names[place]}, {what.net:,.0f} aUEC')+f', {minutes:.0f} min'
        else:text=f'Do {what.name} at {places.names[place]}, {what.net:,.0f} aUEC, {minutes:.0f} min'
        out.append(f'{len(out)+1}. {text}. Done at {clock(finish)}, {left:.0f}{unit} fuel.')
    return out


def guessed(result):
    return any(s[6] for s in result.steps)


def report(kb,limit,start,cargo,budget,fuel,tank,contracts,jump_fuel=JUMP_FUEL,jump_minutes=JUMP_MINUTES,*,now=None):
    import time
    if not 0<=fuel<=tank:raise ValueError('Quantum fuel must be between 0 and the tank size.')
    now=time.time() if now is None else now
    places,(best,only_contracts,only_trades,_),notes,jobs=build(kb,start,contracts,limit,cargo,budget,fuel,tank,jump_fuel=jump_fuel,jump_minutes=jump_minutes,now=now)
    unit='%' if tank==100 else ' units';spot=places.names[key(start)]
    if not best.jobs:
        head=f'Nothing fits {duration(limit)} from {spot} with your fuel, cargo and budget while keeping a {RESERVE}% fuel reserve.'
        return '\n'.join([head,*notes,'Try more time, a refuel first, or shorter contracts.'])
    out=[f'Plan from {spot}: about {best.net:,.0f} aUEC in {duration(best.minutes)}, ending with {best.fuel:.0f}{unit} quantum fuel.']
    out+=lines(best,places,unit)
    done={j.name for j in best.jobs};left=[j.name for j in jobs if j.kind=='contract' and j.name not in done]
    if left:out.append('Left out, because they do not fit or the plan pays more without them: '+', '.join(left)+'.')
    if {j.kind for j in best.jobs}=={'contract','trade'}:
        out.append(f'Together this beats contracts alone ({only_contracts.net:,.0f} aUEC) and trading alone ({only_trades.net:,.0f} aUEC) in the same time.')
    out+=notes
    if guessed(best):out.append(f'Guessed legs count {jump_minutes:g} min and {jump_fuel:g}{unit} fuel per jump from location names, not real distances. Save your own with /fuel-edge-set and the plan uses those.')
    out.append(f'Keeps a {RESERVE}% fuel reserve and assumes {LOADING} min per loading stop'+(f' and {REFUELING} min per refuel you have not timed' if any(s[0]=='refuel' for s in best.steps) else '')+
               '. Fuel, repair and entry costs are not subtracted, and the trip back is not included. Contract pay and places are what you entered; check prices, stock and fuel in game.')
    return '\n'.join(out)


def command(kb,verb,args):
    if verb!='/run-plan':return None
    if not 6<=len(args)<=8:raise ValueError('Use '+HELP)
    amount,_,tank=args[4].partition('/');tank=number(tank,1,10000) if tank.strip() else 100
    return report(kb,number(args[0],5,720),label(args[1]),number(args[2],0,1e6),number(args[3],0,1e12),number(amount,0,tank),tank,parse_contracts(args[5]),
                  number(args[6],0.5,tank) if len(args)>6 else JUMP_FUEL*tank/100,number(args[7],1,240) if len(args)>7 else JUMP_MINUTES)


SESSION=120              # minutes planned for "plan my evening"
def session(kb,values,done,minutes,*,scu=None,trips=None,spoken=False,now):
    """A plan for "plan my next two hours" or None when there is nothing to plan with.

    done: work_ask.contracts groups. The records do not say where a finished contract was, so contracts follow the
    trade runs and count with their usual tracked time, which already includes the flying done while tracking."""
    from .glance import number as finite
    from .trade_ask import NO_BUDGET,ship_cargo
    limit=minutes or SESSION;contract=next((g for g in done if g['hourly'] is not None and 0<g['minutes']<=limit),None)
    live=values.get('location_names');chain=[n.strip() for n in live][:8] if isinstance(live,tuple) and live and all(isinstance(n,str) and n.strip() for n in live) else None
    cargo=scu or ship_cargo(kb,values);balance=values.get('actor_uec_balance');fuel=values.get('quantum_fuel_pct')
    seen=finite(fuel) and 0<=fuel<=100;places=None;options=[Result()]
    if chain and cargo:
        from .ship_catalog import by_class
        try:row=by_class(kb,values.get('ship_class'))
        except (OSError,ValueError):row=None
        places,(_,_,_,options),_,_=build(kb,chain[-1],[],limit,cargo,float(balance) if type(balance) is int and balance>0 else NO_BUDGET,float(fuel) if seen else 100.0,chain=chain,trips=trips,ship=row.get('name') if row else None,now=now)
    picks=[]
    for option in options:
        times=int((limit-option.minutes)//contract['minutes']) if contract else 0
        picks.append((option.net+times*(contract['pay'] if contract else 0),-option.minutes,times,option))
    total,_,times,best=max(picks,key=lambda p:p[:2])
    if not total:return None
    spent=best.minutes+(times*contract['minutes'] if times else 0)
    head=f'Plan for {duration(limit)}: about {total:,.0f} aUEC in {duration(spent)}.'
    finish=''
    if times:finish=('Then do ' if best.jobs else 'Do ')+f'{contract["title"]}'+(f' {times} times' if times>1 else ' once')+f', about {contract["minutes"]:.0f} minutes and {contract["pay"]:,.0f} aUEC each time, going by your past runs.'
    caution=[]
    if best.jobs:
        if not seen:caution.append('I cannot see your quantum fuel, so I planned with a full tank.')
        if type(balance) is not int or balance<=0:caution.append('I cannot see your balance, so check you can afford the cargo.')
        if guessed(best):caution.append('Some travel times or fuel figures are rough guesses.')
        caution.append('Check prices and fuel before you go.')
    if times:caution.append('I cannot see which contracts are on offer now'+(', or the fuel they need.' if best.jobs else ' or how much fuel they need.'))
    if spoken:
        said=[]
        for kind,what,place,_,_,_,_ in best.steps:
            if kind=='refuel':said.append(f'refuel at {places.names[what]}')
            elif kind=='load':said.append(f'buy {what.name} at {what.buy}')
            elif kind=='drop':said.append(f'sell it at {what.sell}')
        route=', then '.join(said)
        return ' '.join(p for p in (head,route[:1].upper()+route[1:]+f'. That leaves about {best.fuel:.0f} percent quantum fuel.' if said else '',finish,*caution) if p)
    out=[head,*(lines(best,places) if best.jobs else [])]
    if finish:out.append(finish)
    return '\n'.join(out+[' '.join(caution)]+(['To plan contracts you have open, with their places and pay, use /run-plan.'] if best.jobs or times else []))
