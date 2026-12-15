"""Bounded offline mission and economy planning. All execution inputs are player estimates."""
from collections import Counter
from itertools import product
from math import prod
from .gameplay import records, at, numeric, provenance
from .operations import label as _label, number
from .configurations import parse
from .player_tools import player_records, PROFESSIONS
from .ship_advisor import PRACTICE, readiness

HELP = ('/mission-shortlist keyword | exact patch | system or any | crime stat; '
        '/mission-chain JSON scenario; /profession-plan profession | ship; /cargo-basket JSON scenario; '
        '/equipment-budget JSON candidate groups')


def label(v):
    if not isinstance(v,str):raise ValueError("Expected text label.")
    return _label(v)


def legal(row):
    return row.get('released') is True and row.get('illegal') is False and row.get('not_for_release') is not True and row.get('work_in_progress') is not True


def gates(row, standing, crime):
    blocked=[]; unknown=[]
    faction=at(row,'faction','name'); val=standing.get(faction.casefold()) if isinstance(faction,str) else None
    lo,hi=row.get('min_standing'),row.get('max_standing')
    if numeric(lo):
        if val is None:unknown.append('standing')
        elif val<lo:blocked.append('below standing minimum')
    elif isinstance(lo,dict) and numeric(lo.get('min_reputation')):
        if val is None:unknown.append('standing')
        elif val<lo['min_reputation']:blocked.append('below reported tier threshold')
    else:unknown.append('lower standing bound')
    if numeric(hi):
        if val is None:unknown.append('standing ceiling')
        elif val>hi:blocked.append('above standing maximum')
    else:unknown.append('upper standing bound')
    lo,hi=row.get('min_crime_stat'),row.get('max_crime_stat')
    if numeric(lo) and numeric(hi) and lo<=hi:
        if not lo<=crime<=hi:blocked.append('crime stat outside bounds')
    else:unknown.append('crime stat bounds')
    for field,desc in [('has_prerequisites','prerequisites'),('has_chain','chain state'),('once_only','prior completion')]:
        if row.get(field) is not False:unknown.append(desc)
    return blocked,unknown


def shortlist(kb,keyword,patch,system,crime):
    keyword,patch,system=map(label,(keyword,patch,system)); crime=number(crime,0,5)
    if int(crime)!=crime:raise ValueError('Crime stat must be a whole number.')
    standing={n.casefold():float(v) for n,v in player_records(kb,'standing')}
    rows=[]; counts=Counter()
    for row in records(kb,'missions'):
        if row.get('version')!=patch or not legal(row):continue
        if keyword.casefold() not in ' '.join(str(row.get(k) or '') for k in ('title','description','reward_scope','debug_name')).casefold():continue
        systems=row.get('star_systems')
        if system.casefold()!='any' and (not isinstance(systems,list) or not any(isinstance(s,str) and s.casefold()==system.casefold() for s in systems)):continue
        b,u=gates(row,standing,crime)
        if not systems:u.append('system')
        reward=row.get('reward_min'); known=row.get('reward_currency')=='UEC' and numeric(reward) and 0<=reward<=1e12
        state='blocked by entered values' if b else 'unresolved recorded checks' if u else 'recorded checks matched'
        counts[state]+=1
        rows.append((bool(b),bool(u),not known,-reward if known else 0,str(row.get('title') or row.get('name') or '?'),row,b,u))
    rows.sort(key=lambda r:r[:5]);lines=[f'Exact snapshot {patch}; released legal records only; {len(rows)} matched. '+', '.join(f'{k}: {v}' for k,v in sorted(counts.items())), 'Standing uses player-entered source-scale values. Even matched recorded checks do not establish actual eligibility. Contract timers are deadlines, not execution-time estimates.']
    for _,_,_,_,title,r,b,u in rows[:20]:
        reward=r.get('reward_min');currency=r.get('reward_currency');amount=f'{reward:g} {currency}' if numeric(reward) and isinstance(currency,str) and currency else 'unknown currency or amount'
        lines.append(f'{title} [{r.get("uuid") or "identity unknown"}]: minimum reward {amount}; faction {at(r,"faction","name") or "unknown"}; deadline {r.get("time_to_complete_minutes") or "unknown"} min; recorded entry cost {r.get("cost") if numeric(r.get("cost")) else "unknown"}; '+('; '.join(b+u) or 'recorded checks matched')+provenance(r))
    return '\n'.join(lines)


def integer(v,lo,hi):
    if type(v) is not int or not lo<=v<=hi:raise ValueError(f'Expected whole number {lo}–{hi}.')
    return v


def chain(obj):
    """Exact subset/last dynamic program, minimizing elapsed time within each state."""
    if not isinstance(obj,dict) or set(obj)!={'start','minutes','return','legs','tasks'} or type(obj['return']) is not bool:raise ValueError('Expected start, minutes, return, legs and tasks.')
    start=label(obj['start']);limit=integer(obj['minutes'],1,10080);tasks=obj['tasks'];legs=obj['legs']
    if not isinstance(tasks,list) or not 1<=len(tasks)<=12 or not isinstance(legs,list) or len(legs)>144:raise ValueError('Use 1–12 tasks and up to 144 directed legs.')
    nodes={start}; edges={}; names=[]; spec=[]
    for t in tasks:
        if not isinstance(t,dict) or set(t)!={'name','origin','destination','minutes','net','requires','confirmed'} or type(t['confirmed']) is not bool:raise ValueError('Task requires name, origin, destination, minutes, net, requires and confirmed.')
        name,origin,destination=map(label,(t['name'],t['origin'],t['destination']))
        if name.casefold() in {n.casefold() for n in names}:raise ValueError('Duplicate task name (case-insensitive).')
        names.append(name);nodes.update((origin,destination));m=integer(t['minutes'],1,10080);net=integer(t['net'],-10**9,10**9)
        if not isinstance(t['requires'],list) or any(not isinstance(x,str) for x in t['requires']):raise ValueError('Invalid prerequisite list.')
        spec.append((origin,destination,m,net,t['requires'],t['confirmed']))
    for leg in legs:
        if not isinstance(leg,list) or len(leg)!=3:raise ValueError('Each directed leg is [origin,destination,minutes].')
        a,b=map(label,leg[:2]);m=integer(leg[2],0,10080)
        if a==b or (a,b) in edges:raise ValueError('Duplicate or self leg.')
        nodes.update((a,b));edges[a,b]=m
    if len(nodes)>12:raise ValueError('At most twelve distinct locations.')
    req=[]
    for i,s in enumerate(spec):
        if any(n not in names or n==names[i] for n in s[4]) or len(set(s[4]))!=len(s[4]):raise ValueError('Unknown, duplicate or self prerequisite.')
        req.append(sum(1<<names.index(n) for n in s[4]))
    # Detect cycles even in unconfirmed tasks.
    done=0
    for _ in names:
        done |= sum(1<<i for i,r in enumerate(req) if not r&~done and not done&(1<<i))
    if done!=(1<<len(names))-1:raise ValueError('Cyclic prerequisites.')
    # shortest deadhead path; task execution includes its own origin-to-destination travel.
    for a in nodes:edges[a,a]=0
    for k in sorted(nodes):
        for a in sorted(nodes):
            for b in sorted(nodes):
                if (a,k) in edges and (k,b) in edges:edges[a,b]=min(edges.get((a,b),10**9),edges[a,k]+edges[k,b])
    dp={(0,-1):(0,())}; best=(0,0,())
    for mask in range(1<<len(names)):
        for last in range(-1,len(names)):
            if (mask,last) not in dp:continue
            elapsed,order=dp[mask,last]; loc=start if last==-1 else spec[last][1]
            finish=elapsed+(edges.get((loc,start),10**9) if obj['return'] else 0)
            net=sum(s[3] for i,s in enumerate(spec) if mask&(1<<i))
            if finish<=limit and (-net,finish,order)<(-best[0],best[1],best[2]):best=(net,finish,order)
            for i,s in enumerate(spec):
                if mask&(1<<i) or req[i]&~mask or not s[5]:continue
                t=elapsed+edges.get((loc,s[0]),10**9)+s[2];key=(mask|1<<i,i);candidate=(t,order+(names[i],))
                if t<=limit and (key not in dp or candidate<dp[key]):dp[key]=candidate
    net,mins,order=best
    return f'Optimal entered confirmed task chain: {" → ".join(order) or "none"}; {mins} min incl. deadhead/return; net estimate {net:,} aUEC. Unconfirmed tasks excluded. Task duration includes execution travel; net must include entered expenses. No live eligibility or payment guarantee.'


def validate_cargo(obj):
    if not isinstance(obj,dict) or set(obj)!={'capacity','budget','fees','items'}:raise ValueError('Expected capacity, budget, fees and items.')
    cap=integer(obj['capacity'],0,10000);budget=integer(obj['budget'],0,10**12);fees=integer(obj['fees'],0,budget)
    items=obj['items']; rows=[];seen=set()
    if not isinstance(items,list) or not 1<=len(items)<=8:raise ValueError('Use 1–8 distinct commodities.')
    for item in items:
        if not isinstance(item,dict) or set(item)!={'name','buy','sell','stock','demand'}:raise ValueError('Each commodity needs name, buy, sell, stock and demand.')
        name=label(item['name']);key=name.casefold()
        if key in seen:raise ValueError('Duplicate commodity.')
        seen.add(key);buy=integer(item['buy'],1,10**9);sell=integer(item['sell'],0,10**9);stock=integer(item['stock'],0,10000);demand=integer(item['demand'],0,10000)
        count=min(cap,stock,demand,(budget-fees)//buy) if sell>buy else 0;rows.append((name,buy,sell,count))
    if prod(r[3]+1 for r in rows)>100000:raise ValueError('Cargo search exceeds 100,000 combinations; reduce entered quantities.')
    return cap,budget,fees,rows


def cargo(obj):
    cap,budget,fees,rows=validate_cargo(obj)
    best=(0,0,0,tuple(0 for _ in rows))
    for picks in product(*(range(r[3]+1) for r in rows)):
        units=sum(picks);cost=sum(q*r[1] for q,r in zip(picks,rows));net=sum(q*(r[2]-r[1]) for q,r in zip(picks,rows))-(fees if units else 0)
        if units<=cap and cost+(fees if units else 0)<=budget and (-net,cost,units,picks)<(-best[0],best[1],best[2],best[3]):best=(net,cost,units,picks)
    net,cost,units,picks=best
    committed=cost+(fees if units else 0)
    gross=cost+net+(fees if units else 0)
    roi=f'{net/committed*100:.2f}%' if committed else 'not applicable'
    margin=f'{net/gross*100:.2f}%' if gross else 'not applicable'
    break_even=committed
    return 'Manual single-trip cargo basket: '+(', '.join(f'{q} SCU {r[0]}' for q,r in zip(picks,rows) if q) or 'no profitable purchase')+f'; {units}/{cap} SCU, purchase {cost:,}, fees {fees if units else 0:,}, net {net:,} aUEC. Gross estimated proceeds {gross:,}; total capital committed {committed:,}; remaining budget {budget-committed:,}; unused cargo {cap-units:,} SCU; break-even proceeds {break_even:,}; return on committed capital {roi}; net sales margin {margin}. Whole-SCU quantities; manually verified common endpoints, stock, demand and prices assumed; no live trade or actual cargo packing guarantee.'


def profession(kb,job,ship):
    job=job.casefold()
    from .profession_workflow import WORKFLOWS,guide
    if job not in WORKFLOWS:raise ValueError('Choose /profession-workflow profession.')
    role={'bounty':'combat','towing':'engineering','racing':'combat','hacking':'engineering','data running':'exploration','trade':'hauling','boarding':'combat','base building':'engineering','insurance':'engineering','org operations':'engineering','seasonal events':'exploration'}.get(job,job)
    lines=[f'{job.title()} operational plan (snapshot and player verification only).',guide(job),readiness(kb,ship,role)]
    lines.extend(PRACTICE.get(job, PRACTICE.get(role, ())))
    lines.append('Before departure: verify contract eligibility, equipment, cargo, fuel reserve, return access and crew. Record actual expenses and duration; use /mission-chain and /cargo-basket only with your confirmed inputs.')
    return '\n'.join(lines)


def equipment_budget(kb,obj):
    """Choose among explicitly provided leaf candidate sets with exact patch prices."""
    from .configurations import validate,query,ALLOWED
    from .signature_advisor import quote_rows
    from datetime import datetime,timezone
    from decimal import Decimal
    if not isinstance(obj,dict) or set(obj)!={'ship','days','budget','groups'}:raise ValueError('Expected ship, days, budget and groups.')
    ship=label(obj['ship']);days=integer(obj['days'],1,365);cap=Decimal(integer(obj['budget'],0,10**12));groups=obj['groups']
    if not isinstance(groups,list) or not 1<=len(groups)<=8:raise ValueError('Use 1–8 explicitly selected leaf ports.')
    choices=[];seen=set();now=datetime.now(timezone.utc)
    with kb.connect() as db:
        db.execute('BEGIN')
        for g in groups:
            if not isinstance(g,dict) or set(g)!={'port','kind','candidates'}:raise ValueError('Group needs port, kind and candidates.')
            p,k=map(label,(g['port'],g['kind']));key=p.casefold()
            if k not in ALLOWED:raise ValueError('Unsupported equipment type.')
            if key in seen:raise ValueError('Duplicate port group.')
            seen.add(key); candidates=g['candidates'];group=[];catalog=query(db,'items_'+k)
            if not isinstance(candidates,list) or not 1<=len(candidates)<=12:raise ValueError('Use 1–12 scored candidates per port.')
            for c in candidates:
                if not isinstance(c,dict) or set(c)!={'item','score'}:raise ValueError('Candidate needs item and score.')
                selector=label(c['item']);score=integer(c['score'],0,10**9);node=dict(port=p,kind=k,item=selector,children=[])
                r=validate(db,ship,[node]);uid=r['rows'][0][3];item=next(x for x in catalog if x.get('uuid')==uid and x.get('version')==r['version'])
                if item.get('ports'):raise ValueError('Only leaf equipment supported by budget selection.')
                q=quote_rows(item,days,now)
                if q:group.append((node,score,min(x[2] for x in q),item['name']))
            if not group:raise ValueError('No eligible quoted candidates for '+p)
            choices.append(group)
        if prod(map(len,choices))>100000:raise ValueError('Equipment search limit exceeded.')
        best=None
        for picks in product(*choices):
            cost=sum(x[2] for x in picks); score=sum(x[1] for x in picks);rank=(-score,cost,tuple(x[3] for x in picks))
            if cost<=cap and (best is None or rank<best[0]):best=(rank,picks)
        if best is None:return 'No complete quoted candidate within budget.'
        rank,picks=best;validate(db,ship,[x[0] for x in picks])
        return f'Optimal entered utility score {-rank[0]}, gross independent quoted cost {rank[1]:,.2f} aUEC; '+', '.join(x[0]['port']+': '+x[3] for x in picks)+'. All selections priced, including stock; no ownership credit, travel, availability or whole-ship resource feasibility. No changes saved.'


def command(kb,verb,args):
    verbs={'/mission-shortlist':4,'/mission-chain':1,'/profession-plan':2,'/cargo-basket':1,'/equipment-budget':1}
    if verb not in verbs:return None
    if len(args)!=verbs[verb]:raise ValueError(HELP)
    if verb=='/mission-shortlist':return shortlist(kb,*args)
    if verb=='/profession-plan':return profession(kb,*args)
    obj=parse(args[0]);return {'/mission-chain':lambda:chain(obj),'/cargo-basket':lambda:cargo(obj),'/equipment-budget':lambda:equipment_budget(kb,obj)}[verb]()
