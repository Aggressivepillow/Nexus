"""Read-only ship readiness and bounded snapshot component planning.
All guidance is game-only; values are from an imported snapshot, never live readings.
"""
from collections import Counter
from itertools import product
from math import prod
from .gameplay import at, named, numeric, records, provenance
from .operations import assess_records, number
from .planning import ports
from .editor import editable_leaf

HELP = ('/ship-readiness ship | role; /component-plan ship | type | metric | maximum added mass | '
        'maximum added EM max | maximum changes; /practice-plan topic')
METRICS = {
    'PowerPlant': {'generation': ('power_plant','power_segment_generation')},
    'Cooler': {'generation': ('cooler','coolant_segment_generation')},
    'Shield': {'capacity': ('shield','max_health'), 'regen': ('shield','regen_rate')},
}
MAX_COMBINATIONS=100_000
ROLES={
    'combat': ('shield_hp','weaponry.pilot_sustained_dps','speed.scm'),
    'hauling': ('cargo_capacity','quantum.quantum_fuel_capacity','speed.scm'),
    'mining': ('ore_capacity','cargo_capacity','crew.min','crew.max'),
    'salvage': ('cargo_capacity','crew.min','crew.max'),
    'medical': ('max_medical_tier','crew.min','crew.max','cargo_capacity'),
    'exploration': ('quantum.quantum_fuel_capacity','speed.scm','crew.min','crew.max'),
    'engineering': ('power.generation_segments','cooling.generation_segments','crew.min','crew.max'),
}
PRACTICE={
    'engineering': ('Inspect stock resource budgets and component status in the in-game engineering display.', 'Record one resource allocation change manually; compare essential-system availability in two states.', 'Restore the baseline; record any unexplained differences before making a second change.'),
    'hauling': ('Choose a contract and record cargo quantity, deadlines, destination and loading method.', 'Plan an outbound and return route, verify fuel and delivery access in-game.', 'Record actual loading, travel and unloading time, expenses and payout; compare with the estimate.'),
    'mining': ('Verify the fitted mining equipment, storage, refinery access and return fuel.', 'Record observed extraction yield and time for one controlled practice run.', 'Compare recovered quantity, processing losses and total elapsed cycle with /industry-cycle.'),
    'salvage': ('Verify fitted tools, material storage and contract requirements.', 'Record one practice recovery cycle including transport and unloading.', 'Compare recovered materials, fees and elapsed time before choosing another contract.'),
    'medical': ('Verify the contract, transport capability and available medical facilities in-game.', 'Practice a consensual crew transport exercise with no live contract at risk.', 'Debrief communication, pickup and delivery timing and equipment readiness.'),
    'exploration': ('Choose a recorded location as a lead, not a confirmed discovery.', 'Verify access, route, fuel reserve and return location in-game.', 'Journal observations and distinguish witnessed findings from rumors.'),
    'combat': ('In Arena Commander, record a baseline practice run and the fitted equipment.', 'Repeat the same practice exercise with one manually selected configuration change.', 'Compare recorded hit rate, survival time and resource availability; restore baseline if performance worsens.'),
    'racing': ('Select a practice course and establish a baseline lap.', 'Repeat with one control or configuration change at a time.', 'Compare lap consistency and completion rate, not only the fastest lap.'),
    'towing': ('Verify the ship, target eligibility and required equipment in-game.', 'Practice a consensual recovery task with a crew member; check route and destination access.', 'Record elapsed time, costs and any unsupported interactions.'),
    'data running': ('Check whether the current game build actually offers the relevant contract or mechanic.', 'Record contract requirements and completion criteria before committing resources.', 'If unavailable, mark the activity unverified rather than infer it from lore.'),
    'base building': ('Check current release notes and in-game availability before planning construction.', 'Record required materials, permitted locations and available interfaces if the feature is present.', 'Keep conceptual or announced features separate from demonstrated gameplay.'),
}

def value(row,path):
    v=at(row,*path)
    return v if numeric(v) and v>=0 else None

def unique_stock(catalog,port,version):
    uid=port.get('equipped_item_uuid')
    matches=[r for r in catalog if uid and r.get('uuid')==uid and r.get('version')==version]
    return matches[0] if len(matches)==1 else None

def readiness(kb,ship_name,role):
    if role not in ROLES:raise ValueError('Choose role: '+', '.join(ROLES))
    ship=named(kb,'ships',ship_name)
    lines=[f'{ship["name"]} — {role} readiness{provenance(ship)}', 'Stock snapshot, not your installed configuration:']
    for field in ROLES[role]:
        v=at(ship,*field.split('.'))
        # Preserve scalar source values only; no invented conversions.
        lines.append(f'  {field}: {v if numeric(v) or isinstance(v,str) else "unknown"}')
    for resource in ('power','cooling'):
        gen=value(ship,(resource,'generation_segments'))
        for state in ('shields','quantum'):
            demand=value(ship,(resource,'used_segments_'+state))
            if gen is None or demand is None:lines.append(f'  {resource}/{state}: unknown margin')
            else:
                margin=gen-demand
                lines.append(f'  {resource}/{state}: {margin:+g} recorded segment margin'+ ('; inspect allocation priorities' if margin<0 else ''))
    cache={}; count=0
    for port in ports(ship):
        kind=port.get('type')
        if kind not in METRICS:continue
        count+=1
        if count>64:
            lines.append('Additional component ports omitted (64-port report limit).');break
        if kind not in cache:cache[kind]=records(kb,'items_'+kind)
        old=unique_stock(cache[kind],port,ship.get('version')) if ship.get('version') else None
        if not old:
            lines.append(f'  {port.get("name")}: stock record unresolved');continue
        facts=[]
        for metric,path in METRICS[kind].items():
            v=value(old,path);facts.append(f'{metric}={v:g}' if v is not None else f'{metric}=unknown')
        if kind=='Shield':
            for key in ('damage','downed'):
                v=value(old,('shield','regen_delay',key));facts.append(f'{key} recharge delay={v:g} s' if v is not None else f'{key} recharge delay=unknown')
        lines.append(f'  {port.get("name")}: {old.get("name","unknown")}; '+', '.join(facts))
    lines.append('Recommended verification: '+PRACTICE.get(role,PRACTICE['engineering'])[0])
    lines.append('No live component condition, mission suitability, allocation, or current patch inferred. Use /component-plan for bounded stock-relative candidates.')
    return '\n'.join(lines)

def component_plan(kb,ship_name,kind,metric,mass_limit,em_limit,changes):
    if kind not in METRICS or metric not in METRICS[kind]:raise ValueError('Choose PowerPlant/generation, Cooler/generation, Shield/capacity or Shield/regen.')
    mass_limit=number(mass_limit,0,1e9);em_limit=number(em_limit,0,1e9);changes=number(changes,0,16)
    if changes!=int(changes):raise ValueError('Maximum changes must be a whole number.')
    ship=named(kb,'ships',ship_name);version=ship.get('version')
    if not version:raise ValueError('Ship snapshot version required.')
    catalog=records(kb,'items_'+kind);counts=Counter(str(r.get('name','')).casefold() for r in catalog)
    ids=Counter(r['uuid'] for r in catalog if r.get('version')==version and isinstance(r.get('uuid'),str))
    all_ports=list(ports(ship)); names=Counter(str(p.get('name','')).casefold() for p in all_ports)
    target_ports=[p for p in all_ports if p.get('type')==kind or any(isinstance(s,dict) and s.get('type')==kind for s in (p.get('compatible_types') or []))]
    if not target_ports:raise ValueError('No recorded ports of that type.')
    groups=[]; skipped=[]; base=0
    def metrics(r):
        return tuple(value(r,p) for p in (METRICS[kind][metric],('mass',),('emission','em_max')))
    for p in target_ports:
        name=p.get('name'); old=unique_stock(catalog,p,version)
        if not isinstance(name,str) or not name or names[name.casefold()]!=1 or not editable_leaf(p) or not old or old.get('type')!=kind or old.get('ports'):
            skipped.append(str(name));continue
        stock=metrics(old)
        if None in stock:skipped.append(name);continue
        base+=stock[0]
        choices=[(old.get('name','unknown stock'),stock[0],0,0,0)]
        for r in catalog:
            n=r.get('name');uid=r.get('uuid')
            if not isinstance(n,str) or not n or counts[n.casefold()]!=1 or not isinstance(uid,str) or not uid or ids[uid]!=1 or uid==old.get('uuid') or r.get('ports'):continue
            reasons,unknown=assess_records(ship,p,kind,r)
            if reasons or unknown:continue
            m=metrics(r)
            if None in m:continue
            choices.append((n,m[0],m[1]-stock[1],m[2]-stock[2],1))
        groups.append((name,choices))
    if not groups:raise ValueError('No unambiguous editable leaf ports with fully documented stock metrics.')
    if len(groups)>16 or prod(len(c) for _,c in groups)>MAX_COMBINATIONS:raise ValueError('Snapshot combination limit exceeded; no approximate result supplied.')
    best=None
    for picks in product(*(c for _,c in groups)):
        score,dm,de,n=(sum(c[i] for c in picks) for i in range(1,5))
        if dm>mass_limit or de>em_limit or n>changes:continue
        rank=(-score,n,dm,de,tuple(c[0] for c in picks))
        if best is None or rank<best[0]:best=(rank,picks)
    if best is None:raise ValueError('No feasible documented candidate combination.')
    rank,picks=best
    lines=[f'{ship["name"]} / {kind} — maximize {metric}{provenance(ship)}',f'Eligible port aggregate: {base:g} stock → {-rank[0]:g} candidate; changes {rank[1]}; mass delta {rank[2]:+g}; summed component EM max delta {rank[3]:+g}.']
    lines += [f'  {name}: {c[0]} ({"change" if c[4] else "stock"}; {metric} {c[1]:g})' for (name,_),c in zip(groups,picks)]
    if skipped:lines.append('Excluded/unresolved ports (unchanged, not included in totals): '+', '.join(skipped))
    lines.append('Exact bounded selection over documented candidates only. EM max sum is a component comparison proxy, not ship signature; no resource-network, price, availability or full fit guarantee. Nothing saved or applied.')
    return '\n'.join(lines)

def command(kb,verb,args):
    if verb=='/ship-readiness' and len(args)==2:return readiness(kb,*args)
    if verb=='/component-plan' and len(args)==6:return component_plan(kb,*args)
    if verb=='/practice-plan':
        if not args:return 'Practice topics: '+', '.join(PRACTICE)
        if len(args)!=1 or args[0] not in PRACTICE:raise ValueError('Choose a topic from /practice-plan.')
        return 'Original Star Citizen practice plan; not patch-verified.\n'+'\n'.join(f'{i}. {step}' for i,step in enumerate(PRACTICE[args[0]],1))
    if verb in ('/ship-readiness','/component-plan'):raise ValueError(HELP)
    return None
