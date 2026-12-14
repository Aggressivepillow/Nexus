"""Snapshot outage sensitivity and explicit shield recovery scenarios, not live physics."""
from collections import Counter
from .gameplay import named, records
from .operations import number, exact_patch
from .planning import ports
from .ship_advisor import METRICS, unique_stock, value
from .joint_loadout import ReadView, online, _plan, saved

HELP = ('/redundancy ship; /outage ship | port [| port ...]; /saved-redundancy plan; '
        '/shield-recovery ship | starting percent | seconds | capacity retained percent | recharge retained percent; '
        '/saved-shield-recovery plan | starting percent | seconds | capacity retained percent | recharge retained percent; '
        '/outage-recovery ship | starting percent | seconds | capacity retained percent | recharge retained percent | port [| port ...]; '
        '/saved-outage-recovery plan | starting percent | seconds | capacity retained percent | recharge retained percent | port [| port ...]')


def build(kb, ship_name, candidate=None):
    ship = named(kb, 'ships', ship_name)
    version = ship.get('version')
    if not exact_patch(ship):
        raise ValueError('Exact snapshot version required.')
    base = [value(ship, p) for p in (('power','generation_segments'),('power','used_segments_shields'),
                                     ('cooling','generation_segments'),('cooling','used_segments_shields'))]
    if None in base or any(x > 1e9 for x in base):
        raise ValueError('Complete recorded shield-state ship budgets required.')
    replacements = {}
    if candidate is not None:
        if candidate['ship'] != ship['name'] or candidate['version'] != version:
            raise ValueError('Saved plan snapshot changed.')
        base = candidate['candidate'][:]
        replacements = {p['port']:p['uuid'] for p in candidate['ports']}
    all_ports = list(ports(ship))
    counts = Counter(str(p.get('name','')).casefold() for p in all_ports)
    catalogs = {k:records(kb,'items_'+k) for k in METRICS}
    rows, excluded = [], []
    for p in all_ports:
        kind, name = p.get('type'), p.get('name')
        if kind not in METRICS:
            if any(isinstance(s,dict) and s.get('type') in METRICS for s in (p.get('compatible_types') or [])):
                excluded.append(str(name))
            continue
        if not isinstance(name,str) or not name or counts[name.casefold()] != 1 or p.get('ports'):
            excluded.append(str(name)); continue
        effective = dict(p)
        if name in replacements:
            effective['equipped_item_uuid'] = replacements[name]
        item = unique_stock(catalogs[kind],effective,version)
        rates = online(item) if item and exact_patch(item) and item.get('type')==kind and not item.get('ports') else None
        if rates is None or any(x > 1e9 for x in rates):
            excluded.append(name); continue
        shield = None
        if kind=='Shield':
            vals = tuple(value(item,path) for path in (('shield','max_health'),('shield','regen_rate'),('shield','regen_delay','damage'),('shield','regen_delay','downed')))
            if None not in vals and all(x<=1e9 for x in vals): shield=vals
        rows.append(dict(port=name, kind=kind, item=item['name'], rates=rates, shield=shield))
    if not rows or len(rows)>64:
        raise ValueError('Need 1–64 unambiguous documented engineering components.')
    totals = [sum(r['rates'][i] for r in rows) for i in range(4)]
    if any(x>y+1e-6 for x,y in zip(totals,base)):
        raise ValueError('Component resource totals cannot reconcile with recorded baseline.')
    return dict(ship=ship['name'],version=version,base=base,rows=rows,excluded=excluded,source='saved candidate' if candidate else 'stock')


def model(kb, name, use_saved=False):
    candidate = saved(kb,name) if use_saved else None
    with kb.connect() as db:
        db.execute('BEGIN')
        view=ReadView(db)
        if candidate is not None:
            current=_plan(view,candidate['ship'],candidate['objective'],*candidate['constraints'])
            if current!=candidate:raise ValueError('Saved plan changed; recompute and review first.')
            name=candidate['ship']
        return build(view,name,candidate)


def outage(m, names):
    if not names or len(names)>16 or len(set(n.casefold() for n in names))!=len(names):
        raise ValueError('Select 1–16 distinct documented port names.')
    lookup={r['port'].casefold():r for r in m['rows']}
    if any(n.casefold() not in lookup for n in names):raise ValueError('Unknown or excluded outage port; use /redundancy to list documented ports.')
    lost=[lookup[n.casefold()] for n in names]
    residual=[max(0,x-sum(r['rates'][i] for r in lost)) for i,x in enumerate(m['base'])]
    pm,cm=residual[0]-residual[1],residual[2]-residual[3]
    # Full-rate net margins do not establish which downstream consumers still operate.
    state='full-rate arithmetic within budget' if min(pm,cm)>=-1e-6 else 'full-rate deficit; downstream availability unknown'
    baseline=(m['base'][0]-m['base'][1],m['base'][2]-m['base'][3])
    new_deficits=[name for name,old,new in zip(('power','coolant'),baseline,(pm,cm)) if old>=-1e-6 and new< -1e-6]
    worsened_deficits=[name for name,old,new in zip(('power','coolant'),baseline,(pm,cm)) if old< -1e-6 and new<old-1e-6]
    return dict(ports=[r['port'] for r in lost],power=pm,coolant=cm,state=state,
                new_deficits=new_deficits,worsened_deficits=worsened_deficits,
                shield_capacity_lost=sum(r['shield'][0] for r in lost if r['shield'] is not None),
                unknown_shield_loss=any(r['kind']=='Shield' and r['shield'] is None for r in lost))


def report(m, names=None):
    base=m['base']; lines=[f'{m["ship"]} / {m["version"]} — {m["source"]} outage sensitivity.',
          f'Baseline full-rate power margin {base[0]-base[1]:+g}; coolant margin {base[2]-base[3]:+g}.']
    cases=[outage(m,names)] if names else [outage(m,[r['port']]) for r in m['rows']]
    for r in cases:
        loss='unknown total' if r['unknown_shield_loss'] else f'{r["shield_capacity_lost"]:g} documented HP'
        lines.append(f'{", ".join(r["ports"])}: power {r["power"]:+g}; coolant {r["coolant"]:+g}; shield capacity removed {loss}; {r["state"]}.')
        if r['new_deficits']:lines.append('  Newly deficient: '+', '.join(r['new_deficits'])+'.')
        if r['worsened_deficits']:lines.append('  Existing deficit worsened: '+', '.join(r['worsened_deficits'])+'.')
    if not names:
        lines.append(f'N-1 summary: {sum(bool(r["new_deficits"]) for r in cases)}/{len(cases)} modeled outages introduce a new resource deficit; {sum(bool(r["worsened_deficits"]) for r in cases)}/{len(cases)} worsen an existing deficit. Cases can overlap.')
    if m['excluded']:lines.append('Unmodeled ports held unchanged: '+', '.join(m['excluded']))
    lines.append('N-1/selected full-rate subtraction only; baseline residual is held fixed. No relay topology, automatic reallocation, failure probability or confirmed redundancy. Deficit can pre-exist the outage.')
    return '\n'.join(lines)


def recovery(m, initial, seconds, capacity_pct, regen_pct):
    initial=number(initial,0,100)/100; seconds=number(seconds,0,3600)
    capacity_pct=number(capacity_pct,0,100)/100;regen_pct=number(regen_pct,0,100)/100
    shields=[r for r in m['rows'] if r['kind']=='Shield' and r['shield'] is not None]
    if not shields:raise ValueError('No shield components with documented capacity, regeneration and both delays.')
    lines=[f'{m["ship"]} / {m["version"]} — {m["source"]} shield recovery scenario.',
           'Assume each modeled shield begins at the specified fraction of its derated capacity, last damage at t=0, no subsequent damage and uninterrupted resources.']
    total=final=0; times=[]; never=False
    for r in shields:
        capacity,rate,damage,downed=r['shield'];capacity*=capacity_pct;rate*=regen_pct
        start=capacity*initial; delay=downed if start==0 else damage
        remaining=min(capacity,start+max(0,seconds-delay)*rate)
        if start>=capacity: full=0
        elif rate==0:full=None;never=True
        else:full=delay+(capacity-start)/rate
        if full is not None:times.append(full)
        total+=capacity;final+=remaining
        lines.append(f'{r["port"]} ({r["item"]}): {start:g} → {remaining:g}/{capacity:g} HP; delay {delay:g}s; effective rate {rate:g}; full {"unreachable" if full is None else f"{full:.2f}s"}.')
    lines.append(f'Documented shield aggregate after {seconds:g}s: {final:g}/{total:g} HP; all modeled shields full by '+('unreachable' if never else f'{max(times):.2f}s')+'.')
    unknown=[r['port'] for r in m['rows'] if r['kind']=='Shield' and r['shield'] is None]+m['excluded']
    if unknown:lines.append('Unmodeled/incomplete ports (not included): '+', '.join(unknown))
    if min(m['base'][0]-m['base'][1],m['base'][2]-m['base'][3]) < -1e-6:lines.append('Warning: recorded baseline has a full-rate resource deficit; uninterrupted recharge is an assumption, not a feasibility result.')
    lines.append('Independent linear recharge; degradation percentages are user assumptions, not a component-wear law. No shield faces, resistances, damage events after t=0 or live readings.')
    return '\n'.join(lines)


def outage_recovery(m, initial, seconds, capacity_pct, regen_pct, names):
    """Hold declared failed ports offline for the entire recovery interval."""
    case=outage(m,names)
    lost={n.casefold() for n in case['ports']}
    failed=[r for r in m['rows'] if r['port'].casefold() in lost]
    surviving=[r for r in m['rows'] if r['port'].casefold() not in lost]
    residual=[max(0,x-sum(r['rates'][i] for r in failed)) for i,x in enumerate(m['base'])]
    # Validate inputs even if no documented shield survives.
    for v,maximum in ((initial,100),(seconds,3600),(capacity_pct,100),(regen_pct,100)):
        number(v,0,maximum)
    lines=[report(m,names), 'Selected outages held for the entire recovery interval. Failed shields do not contribute to recovery.']
    if any(r['kind']=='Shield' and r['shield'] is not None for r in surviving):
        lines.append(recovery({**m,'rows':surviving,'base':residual},initial,seconds,capacity_pct,regen_pct))
    else:
        lines.append('No documented surviving shield with complete recovery data; remaining whole-ship shield recovery is unknown.')
    if min(case['power'],case['coolant']) < -1e-6:
        lines.append('Post-outage resource deficit: surviving shield operation cannot be established. Any modeled recovery is conditional, not available capacity.')
    return '\n'.join(lines)


def command(kb,verb,args):
    if verb=='/redundancy' and len(args)==1:return report(model(kb,args[0]))
    if verb=='/outage' and 2<=len(args)<=17:return report(model(kb,args[0]),args[1:])
    if verb=='/saved-redundancy' and len(args)==1:return report(model(kb,args[0],True))
    if verb in ('/shield-recovery','/saved-shield-recovery') and len(args)==5:
        return recovery(model(kb,args[0],verb.startswith('/saved-')),*args[1:])
    if verb in ('/outage-recovery','/saved-outage-recovery') and 6<=len(args)<=21:
        return outage_recovery(model(kb,args[0],verb.startswith('/saved-')),*args[1:5],args[5:])
    if verb in ('/redundancy','/outage','/saved-redundancy','/shield-recovery','/saved-shield-recovery','/outage-recovery','/saved-outage-recovery'):raise ValueError(HELP)
    return None
