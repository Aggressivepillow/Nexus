"""Bounded multi-port generation planning for player-specified total demands."""
from collections import Counter
from itertools import product
from math import prod
from .gameplay import at, named, numeric, records, provenance
from .operations import number, assess_records
from .planning import ports

MAX_COMBINATIONS = 100_000
METRICS = {'PowerPlant': ('power', 'power_plant', 'power_segment_generation'),
           'Cooler': ('cooling', 'cooler', 'coolant_segment_generation')}


def select_combination(groups, target):
    """Exact search over unique generation levels. Minimize excess, then edits."""
    if not groups or any(not group for group in groups):
        raise ValueError('No fully documented candidate set.')
    if prod(map(len, groups)) > MAX_COMBINATIONS:
        raise ValueError('Combination search exceeds limit; narrow the scenario.')
    best = None
    for choices in product(*groups):
        total = sum(c[1] for c in choices)
        if total < target:
            continue
        key = (total - target, sum(not c[2] for c in choices), tuple(c[0] for c in choices))
        if best is None or key < best[0]:
            best = key, choices, total
    return None if best is None else (best[1], best[2])


def generation_plan(kb, ship_name, power, cooling):
    targets = {'power': number(power, 0, 1e7), 'cooling': number(cooling, 0, 1e7)}
    ship = named(kb, 'ships', ship_name)
    if not ship.get('version'):
        raise ValueError('Ship snapshot version required.')
    all_ports = list(ports(ship))
    port_counts = Counter(str(p.get("name") or "").casefold() for p in all_ports)
    lines = [f'{ship["name"]} — generation-only scenario{provenance(ship)}']
    for kind, (resource, group, field) in METRICS.items():
        stock_total = at(ship, resource, 'generation_segments')
        if not numeric(stock_total) or stock_total < 0:
            lines.append(f'{resource}: unknown stock generation.'); continue
        catalog = records(kb, 'items_' + kind)
        name_counts = Counter(str(r.get('name') or '').casefold() for r in catalog)
        groups, names, stock_selected, unknown = [], [], 0, False
        for p in all_ports:
            specs = p.get('compatible_types') or []
            if not any(isinstance(s, dict) and s.get('type') == kind for s in specs): continue
            if p.get('editable') is not True or p.get('ports') or p.get('attached_vehicle') or (p.get('editable_children') and ('ports' not in p or p.get('ports') not in (None, []))): continue
            name = p.get('name')
            if not isinstance(name,str) or not name or port_counts[name.casefold()] != 1:
                unknown = True; break
            old = [r for r in catalog if r.get('uuid') and r['uuid']==p.get('equipped_item_uuid') and r.get('version')==ship['version']]
            if len(old)!=1 or not numeric(at(old[0],group,field)) or at(old[0],group,field)<0:
                unknown = True; break
            stock_selected += at(old[0],group,field)
            levels = {}
            for item in catalog:
                reasons, missing = assess_records(ship,p,kind,item)
                value = at(item,group,field)
                if reasons or missing or item.get('ports') or not numeric(value) or value<0 or not item.get('name'): continue
                if not isinstance(item['name'],str) or name_counts[item['name'].casefold()]!=1: continue
                choice = (item['name'], value, item.get('uuid')==old[0]['uuid'])
                previous = levels.get(value)
                if previous is None or (not choice[2],choice[0]) < (not previous[2],previous[0]): levels[value]=choice
            if not levels:
                unknown = True; break
            groups.append(list(levels.values())); names.append(name)
        fixed = stock_total-stock_selected
        if unknown or fixed < -1e-6:
            lines.append(f'{resource}: cannot reconcile documented stock components.'); continue
        if not groups:
            lines.append(f'{resource}: no eligible editable leaf ports; recorded stock {stock_total:g}, target {targets[resource]:g}.'); continue
        result = select_combination(groups,max(0,targets[resource]-max(0,fixed)))
        if result is None:
            lines.append(f'{resource}: no candidate combination meets target {targets[resource]:g}.'); continue
        choices,total=result
        lines.append(f'{resource}: estimated generation {max(0,fixed)+total:g}; stated target {targets[resource]:g}.')
        lines.extend(f'  {p}: {c[0]} ({c[1]:g} generation)' for p,c in zip(names,choices))
    lines.append('Independent power/cooling generation scenarios only. Targets are user-supplied total demand; substitutions can change demand, conversion, allocation and network behavior. No fit, cost, availability or simultaneous feasibility guarantee. Nothing saved.')
    return '\n'.join(lines)
