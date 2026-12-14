"""Manual Star Citizen engineering estimates; no physical wear law or live telemetry."""
import math
from itertools import combinations
from .engineering import decode
from .operations import label


def number(value,lo,hi):
    if type(value) not in (int,float) or not math.isfinite(value) or not lo<=value<=hi:
        raise ValueError(f'Expected finite number in {lo}–{hi}.')
    return value


def name(value):
    if not isinstance(value,str):raise ValueError('Expected system name.')
    return label(value)


def validate(obj,*,stock=None,demands=None):
    """Exact subset search under entered repair time/material constraints.

    A system is ready iff its condition meets its entered threshold and every
    declared earlier dependency is ready. Each selected repair is indivisible.
    """
    if not isinstance(obj,dict) or set(obj)!={'minutes','materials','systems'}:
        raise ValueError('Expected minutes, materials and systems.')
    budget=number(obj['minutes'],0,10080);materials=number(obj['materials'],0,1e9)
    systems=obj['systems']
    if not isinstance(systems,list) or not 1<=len(systems)<=14:
        raise ValueError('Enter 1–14 systems, dependencies before dependents.')
    spec=[];seen={}
    for row in systems:
        if not isinstance(row,dict) or set(row)!={'name','condition','minimum','wear_per_hour','hours','repair_to','repair_minutes','materials','weight','requires'}:
            raise ValueError('Each system requires name, condition, minimum, wear_per_hour, hours, repair_to, repair_minutes, materials, weight and requires.')
        n=name(row['name']);key=n.casefold()
        if key in seen:raise ValueError('Duplicate system name.')
        requires=row['requires']
        if not isinstance(requires,list) or len(requires)>14 or any(not isinstance(d,str) or d.casefold() not in seen for d in requires):
            raise ValueError('Dependencies must refer to earlier systems.')
        deps=tuple(seen[d.casefold()] for d in requires)
        if len(deps)!=len(set(deps)):raise ValueError('Duplicate dependency.')
        initial=number(row['condition'],0,100);minimum=number(row['minimum'],0.01,100)
        wear=number(row['wear_per_hour'],0,100);hours=number(row['hours'],0,168)
        predicted=max(0,initial-wear*hours)
        target=number(row['repair_to'],0,100)
        duration=number(row['repair_minutes'],0.01,10080)
        cost=number(row['materials'],0,1e9);weight=number(row['weight'],0,1e6)
        seen[key]=len(spec)
        spec.append((n,predicted,minimum,target,duration,cost,weight,deps))
    if stock is not None:
        if not isinstance(stock,dict) or not 1<=len(stock)<=16 or not isinstance(demands,dict) or set(demands)!={s[0] for s in spec}:
            raise ValueError('Enter 1–16 material types and a material-use map for every system.')
        for k,v in stock.items():name(k);number(v,0,1e9)
        for n,row in demands.items():
            if not isinstance(row,dict) or not set(row)<=set(stock):raise ValueError('Unknown repair material.')
            for v in row.values():number(v,0,1e9)
    return budget,materials,spec


def repair_plan(obj,*,stock=None,demands=None):
    budget,materials,spec=validate(obj,stock=stock,demands=demands)
    candidates=[i for i,s in enumerate(spec) if s[3]>s[1]]
    def evaluate(chosen):
        chosen=set(chosen);ready=set()
        for i,(_,cond,threshold,target,_,_,_,deps) in enumerate(spec):
            if (target if i in chosen else cond)>=threshold and all(d in ready for d in deps):
                ready.add(i)
        return sum(spec[i][6] for i in ready),ready
    before,initial_ready=evaluate(())
    best=None
    for count in range(len(candidates)+1):
        for subset in combinations(candidates,count):
            duration=sum(spec[i][4] for i in subset);cost=sum(spec[i][5] for i in subset)
            if duration>budget or cost>materials:continue
            if stock is not None and any(sum(demands[spec[i][0]].get(k,0) for i in subset)>qty for k,qty in stock.items()):continue
            score,ready=evaluate(subset)
            rank=(-score,duration,cost,count,subset)
            if best is None or rank<best[0]:best=(rank,ready)
    rank,ready=best
    chosen=rank[-1]
    return {'baseline_score':before,'final_score':-rank[0],'minutes':rank[1],'materials':rank[2],
            'repairs':[spec[i][0] for i in chosen],
            'systems':[{'name':s[0],'estimated_condition':s[1],
                        'after_repair':s[3] if i in chosen else s[1],
                        'initial_ready':i in initial_ready,'final_ready':i in ready}
                       for i,s in enumerate(spec)]}


def render(obj,*,stock=None,demands=None):
    r=repair_plan(obj,stock=stock,demands=demands)
    lines=['Manual degradation and repair plan — linear entered wear rates and readiness thresholds, not game physics.',
           f"Weighted readiness: {r['baseline_score']:g} → {r['final_score']:g}; repair time {r['minutes']:g} min; material units {r['materials']:g}.",
           'Selected repair actions: '+(', '.join(r['repairs']) or 'none')]
    for s in r['systems']:
        lines.append(f"{s['name']}: estimated {s['estimated_condition']:g}% → {s['after_repair']:g}%; {'ready' if s['initial_ready'] else 'not ready'} → {'ready' if s['final_ready'] else 'not ready'}")
    if stock is not None:
        for k,qty in stock.items():
            used=sum(demands[n].get(k,0) for n in r['repairs'])
            lines.append(f'{k}: {used:g} used / {qty:g} declared; {qty-used:g} remaining.')
    lines.append('Assumes entered repairs are feasible, restore stated condition and occur after the wear interval. Verify tools, access, material units, actual component state and repair mechanics in game.')
    return '\n'.join(lines)


def command(kb,verb,args):
    if verb=='/repair-material-plan':
        if len(args)!=1:raise ValueError('Use /repair-material-plan JSON scenario.')
        obj=decode(args[0])
        if not isinstance(obj,dict) or set(obj)!={'scenario','stock','demands'} or not isinstance(obj['stock'],dict):raise ValueError('Expected scenario, stock and demands.')
        return render(obj['scenario'],stock=obj['stock'],demands=obj['demands'])
    if verb!='/repair-plan':return None
    if len(args)!=1:raise ValueError('Use /repair-plan JSON scenario.')
    return render(decode(args[0]))
