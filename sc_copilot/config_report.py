"""Read-only recursive draft assessment and bounded manual procurement routing."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from heapq import heappop, heappush
from .configurations import name_text, parse, query, validate
from .joint_loadout import ReadView, online
from .ship_advisor import ROLES, readiness, value
from .signature_advisor import quote_rows
from .operations import number

HELP = ('/configuration-report name | role; /configuration-budget name | quote age days | budget; '
        '/configuration-route name | quote age days | budget | JSON travel graph; '
        '/configuration-owned-budget name | quote age days | budget | JSON owned equipment')
MAX_STATES = 8192
MAX_TRANSITIONS = 500_000


def load(db, name):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='recursive_configurations'").fetchone():
        raise ValueError('No saved configurations.')
    row = db.execute('SELECT ship,version,fingerprint,body FROM recursive_configurations WHERE name=?',(name_text(name),)).fetchone()
    if not row: raise ValueError('Configuration not found.')
    r = validate(db,row[0],parse(row[3]))
    if (r['version'],r['fingerprint']) != tuple(row[1:3]):
        raise ValueError('Saved configuration source changed; revalidate and save a new draft.')
    cache = {}; selected = []
    for path,kind,item,uid in r['rows']:
        if kind not in cache: cache[kind] = query(db,'items_'+kind)
        matches = [x for x in cache[kind] if x.get('uuid')==uid and x.get('version')==r['version']]
        if len(matches)!=1: raise ValueError('Selected component no longer resolves uniquely.')
        selected.append((path,kind,matches[0]))
    return r,selected


def stock_relative_rates(db, validated, selected):
    """Only explicit non-nested leaf replacements with exact stock identity and rates."""
    from .ship_advisor import unique_stock
    from .weapon_advisor import exact_port
    ships=query(db,'ships',validated['ship'])
    if len(ships)!=1:raise ValueError('Stock ship identity unresolved.')
    ship=ships[0];cache={};deltas=[];omitted=[]
    for path,kind,item in selected:
        if len(path)!=1 or kind not in ('PowerPlant','Cooler','Shield') or item.get('ports'):
            omitted.append(path);continue
        port=exact_port(ship.get('ports') or [],path[0])
        if kind not in cache:cache[kind]=query(db,'items_'+kind)
        stock=unique_stock(cache[kind],port,validated['version'])
        if stock is None or stock.get('ports') or stock.get('type')!=kind:
            omitted.append(path);continue
        before,after=online(stock),online(item)
        if before is None or after is None:omitted.append(path);continue
        deltas.append((path,tuple(y-x for x,y in zip(before,after))))
    return deltas,omitted


def report(db, name, role):
    if role not in ROLES: raise ValueError('Choose role: '+', '.join(ROLES))
    r,selected=load(db,name); lines=[f'{name} — saved draft [{r["version"]}]; {role} review.',f'{len(selected)} explicit selections; {len(r["unspecified"])} unspecified port paths.']
    lines.append(readiness(ReadView(db),r['ship'],role))
    lines.append('Selected components ONLY (not ship totals; may include parent and child resource overlap):')
    metrics=[('mass',('mass',)),('component EM max',('emission','em_max'))]
    for title,path in metrics:
        vals=[value(item,path) for _,_,item in selected]; known=[v for v in vals if v is not None]
        subtotal=f'{sum(known):g}' if known else 'unknown'
        lines.append(f'  {title}: known subtotal {subtotal}; {len(vals)-len(known)} unknown.')
    for kind,fields in [('Shield',[('capacity',('shield','max_health')),('regeneration',('shield','regen_rate'))]),('WeaponGun',[('recorded alpha',('vehicle_weapon','damage','alpha_total'))])]:
        for title,path in fields:
            vals=[value(item,path) for _,k,item in selected if k==kind]; known=[v for v in vals if v is not None]
            subtotal=f'{sum(known):g}' if known else 'not available'
            lines.append(f'  {kind} {title}: known subtotal {subtotal}; {len(vals)-len(known)} unknown; {len(vals)} selected.')
    lines.append('Selected resource groups (not installed totals):')
    for kind in sorted({k for _,k,_ in selected}):
        group=[online(item) for _,k,item in selected if k==kind];valid=[r for r in group if r is not None]
        if valid:
            lines.append(f'  {kind}: {len(valid)}/{len(group)} with Online resource rates; '+', '.join(f'{n} {sum(r[i] for r in valid):g}' for i,n in enumerate(('power gen','power draw','coolant gen','coolant draw'))))
        else:lines.append(f'  {kind}: no documented Online rates for {len(group)} selected.')
    rates=[online(item) for _,_,item in selected];known=[x for x in rates if x is not None]
    if known:
        lines.append('  Documented selected Online rates (arithmetic only): '+', '.join(f'{k} {sum(x[i] for x in known):g}' for i,k in enumerate(('power generation','power demand','coolant generation','coolant demand')))+f'; {len(rates)-len(known)} unresolved.')
    else: lines.append('  Selected Online resource rates unknown.')
    deltas,omitted=stock_relative_rates(db,r,selected)
    lines.append(f'Exact-stock relative Online rate changes: {len(deltas)}/{len(selected)} selected components modeled; {len(omitted)} excluded or unresolved. Only direct leaf power plants, coolers and shields.')
    if deltas:
        for path,d in deltas:
            lines.append('  '+path[0]+': '+', '.join(f'{n} {v:+g}' for n,v in zip(('power gen','power draw','coolant gen','coolant draw'),d)))
        totals=tuple(sum(d[i] for _,d in deltas) for i in range(4))
        lines.append(f'  Known modeled net rate change: power {totals[0]-totals[1]:+g}; coolant {totals[2]-totals[3]:+g}. Not ship-wide margins or installed-state simulation.')
    lines.append('Recommendations: resolve unspecified ports and missing metrics first; compare explicit stock-relative /joint-plan scenarios separately; verify equipment ownership and use /configuration-budget before purchase. Whole-ship custom resource feasibility and installed status unknown.')
    return '\n'.join(lines)


def remaining_equipment(selected, owned):
    """Deduct explicitly declared owned UUID quantities, never infer ownership from name."""
    if not isinstance(owned,list) or len(owned)>128:raise ValueError('Owned equipment must be a list of up to 128 entries.')
    valid={(kind,item['uuid']) for _,kind,item in selected}; available={}
    for entry in owned:
        if not isinstance(entry,dict) or set(entry)!={'kind','uuid','quantity'}:raise ValueError('Each owned entry needs kind, uuid and quantity.')
        kind,uid,qty=(entry[k] for k in ('kind','uuid','quantity'))
        if not isinstance(kind,str) or not isinstance(uid,str) or type(qty) is not int or not 0<=qty<=10000:raise ValueError('Invalid owned item identity or quantity.')
        key=(kind,uid)
        if key not in valid or key in available:raise ValueError('Owned identity must match one selected component and not be duplicated.')
        available[key]=qty
    need=[];used=0
    for row in selected:
        _,kind,item=row; key=(kind,item['uuid'])
        if available.get(key,0)>0:available[key]-=1;used+=1
        else:need.append(row)
    return need,used


def basket(selected, days, now=None):
    days=number(days,1,365)
    if int(days)!=days: raise ValueError('Quote age must be whole days.')
    now=now or datetime.now(timezone.utc)
    counts=Counter((kind,item['uuid']) for _,kind,item in selected)
    items={(kind,item['uuid']):item for _,kind,item in selected}
    rows=[]
    for key,qty in sorted(counts.items()):
        item=items[key]; quotes=quote_rows(item,days,now)
        rows.append((item['name'],qty,{q[0]:(q[1],q[2]*qty) for q in quotes}))
    return rows


def budget_report(rows,budget):
    cap=Decimal(str(number(budget,0,1e12)));total=Decimal(0);missing=0;lines=[]
    for name,qty,quotes in rows:
        if not quotes:missing+=1;lines.append(f'{qty} × {name}: unknown quote');continue
        ident,(terminal,cost)=min(quotes.items(),key=lambda x:(x[1][1],x[0]));total+=cost
        lines.append(f'{qty} × {name}: {cost:,.2f} aUEC at {terminal} (terminal {ident})')
    lines.append(f'Known independent quote subtotal: {total:,.2f}; budget {cap:,.2f} aUEC.')
    if missing: lines.append('Complete budget feasibility unknown: missing quotes.' if total<=cap else 'Known quoted subtotal already exceeds budget; additional costs unknown.')
    else: lines.append('Independent quote total within budget (before travel).' if total<=cap else 'Independent quote total exceeds budget.')
    return '\n'.join(lines)


def route(rows, budget, graph):
    """Exact minimum quoted basket + entered directed travel costs. No stock inference."""
    cap=Decimal(str(number(budget,0,1e12)))
    if not isinstance(graph,dict) or set(graph)!={'start','return','legs'} or type(graph['return']) is not bool:
        raise ValueError('Travel graph requires start, return (boolean), legs.')
    def node(v):
        if type(v) is not int or not 0<=v<=2**31-1:raise ValueError('Terminal IDs must be nonnegative integers; 0 may represent a custom start.')
        return v
    start=node(graph['start']);legs=graph['legs'];edges=defaultdict(list);nodes={start};seen=set()
    if not isinstance(legs,list) or len(legs)>144:raise ValueError('At most 144 directed legs.')
    for leg in legs:
        if not isinstance(leg,list) or len(leg)!=3:raise ValueError('Each leg is [origin ID, destination ID, cost aUEC].')
        a,b=node(leg[0]),node(leg[1]);raw=leg[2]
        if type(raw) not in (int,float):raise ValueError('Travel cost must be numeric.')
        cost=Decimal(str(number(raw,0,1e12)))
        if a==b or (a,b) in seen:raise ValueError('Duplicate or self travel leg.')
        seen.add((a,b));nodes.update((a,b));edges[a].append((b,cost))
    if not 1<=len(rows)<=8 or len(nodes)>12 or len(nodes)*(1<<len(rows))>MAX_STATES:
        raise ValueError('Route limited to 8 distinct items, 12 graph nodes and bounded states.')
    if any(not (set(q)&nodes) for _,_,q in rows):raise ValueError('A required item has no eligible quote in the supplied graph; complete route unknown.')
    # Purchase one complete item quantity at one terminal; multiple items can be bought sequentially at same node.
    goal=(1<<len(rows))-1;initial=(0,start);dist={initial:Decimal(0)};prev={};heap=[(Decimal(0),0,start)];steps=0;finish=None
    while heap:
        cost,mask,loc=heappop(heap);state=(mask,loc)
        if cost!=dist[state]:continue
        if mask==goal and (not graph['return'] or loc==start):finish=state;break
        transitions=[((mask,b),c,f'Travel {loc} → {b}: {c:,.2f} aUEC') for b,c in sorted(edges[loc])]
        for i,(name,qty,q) in enumerate(rows):
            if not mask&(1<<i) and loc in q:
                terminal,price=q[loc];transitions.append(((mask|1<<i,loc),price,f'Quote {qty} × {name} at {terminal} ({loc}): {price:,.2f} aUEC'))
        for nxt,extra,action in transitions:
            steps+=1
            if steps>MAX_TRANSITIONS:raise ValueError('Route search limit exceeded.')
            new=cost+extra
            if new<=cap and (nxt not in dist or new<dist[nxt]):
                dist[nxt]=new;prev[nxt]=(state,action);heappush(heap,(new,*nxt))
    if finish is None:return 'No complete quoted route within the supplied directed graph and budget.'
    actions=[];s=finish
    while s!=initial:s,action=prev[s];actions.append(action)
    return 'Minimum modeled purchase + travel cost: '+f'{dist[finish]:,.2f} aUEC; budget remaining {cap-dist[finish]:,.2f}.\n'+'\n'.join(reversed(actions))


def command(kb,verb,args):
    if verb not in ('/configuration-report','/configuration-budget','/configuration-route','/configuration-owned-budget'):return None
    if len(args)!={'/configuration-report':2,'/configuration-budget':3,'/configuration-route':4,'/configuration-owned-budget':4}[verb]:raise ValueError(HELP)
    with kb.connect() as db:
        db.execute('BEGIN')
        if verb=='/configuration-report':return report(db,*args)
        r,selected=load(db,args[0])
        if verb=='/configuration-owned-budget':
            needed,used=remaining_equipment(selected,parse(args[3]));rows=basket(needed,args[1])
            return f'{args[0]} [{r["version"]}] — {used} declared owned selections deducted; {len(needed)} selected units remain.\n'+budget_report(rows,args[2])+'\nOwnership manually declared by exact kind/UUID, not account verified. Quotes historical; no purchase, stock guarantee or inventory change.'
        rows=basket(selected,args[1])
        result=budget_report(rows,args[2]) if verb=='/configuration-budget' else route(rows,args[2],parse(args[3]))
        return f'{args[0]} [{r["version"]}] — gross selected equipment basket, including stock selections; no inventory credit.\n'+result+'\nHistorical patch-matched quotes; availability and quantities unverified. Routes use entered directed costs only. No purchase or record change.'
