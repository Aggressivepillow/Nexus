"""Snapshot signature facts and patch-bound procurement estimates, not live readings."""
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from . import eastern
from .gameplay import named, records, provenance, at, numeric
from .operations import KINDS, number
from .joint_loadout import ReadView, _plan, saved

HELP = ('/ship-signatures ship; /saved-signatures plan; /equipment-prices type | item | maximum quote age days; '
        '/joint-procurement saved plan | maximum quote age days')


def shown(v):
    return f'{v:g}' if numeric(v) and 0 <= v <= 1e12 else 'unknown'


def signature(kb, name):
    ship = named(kb, 'ships', name)
    lines = [f'{ship["name"]} — recorded stock signatures{provenance(ship)}']
    for state in ('shields', 'quantum'):
        lines.append(f'{state}: IR {shown(at(ship,"signature","ir_"+state))}; EM {shown(at(ship,"signature","em_"+state))}')
        groups = at(ship,'signature','em_groups_'+state)
        if isinstance(groups,dict):
            for key,val in sorted(groups.items())[:32]:
                lines.append(f'  recorded EM group {key}: {shown(val)}')
    for axis in ('length','width','height'):
        lines.append(f'cross-section {axis}: {shown(at(ship,"cross_section",axis))}')
    lines.append('These are recorded stock states, not live readings or a detection-range model. Group values are not inferred to sum to the ship signature. Unknown values remain unknown.')
    return '\n'.join(lines)


def current_plan(view, name):
    r = saved(view,name)
    if _plan(view,r['ship'],r['objective'],*r['constraints']) != r:
        raise ValueError('Saved plan no longer matches current snapshot; recompute and review.')
    return r


def saved_signatures(kb, name):
    with kb.connect() as db:
        db.execute('BEGIN'); view=ReadView(db); r=current_plan(view,name)
        lines=[signature(view,r['ship']),f'Saved plan {name}: summed eligible component EM-max delta {r["delta"][5]:+g}.']
        lines.extend(f'  {p["port"]}: {p["stock"]} → {p["item"]}; EM-max delta {p["delta"][5]:+g}' for p in r['ports'] if p['changed'])
        lines.append('Component EM-max deltas cannot be applied to ship-state EM or IR; candidate ship detection signature remains unknown.')
        return '\n'.join(lines)


def quote_rows(item, days, now=None):
    """Latest unambiguous positive purchase quote per terminal, exact patch and age."""
    days=number(days,1,365)
    if int(days)!=days: raise ValueError('Quote age must be whole days.')
    now=now if now is not None else datetime.now(timezone.utc)
    patch=item.get('version')
    raw=at(item,'uex_prices','purchase')
    if not isinstance(patch,str) or not patch or not isinstance(raw,list): return []
    if len(raw)>10000: raise ValueError('Purchase quote list exceeds limit.')
    groups=defaultdict(list)
    for q in raw:
        if not isinstance(q,dict) or q.get('game_version')!=patch:continue
        terminal=q.get('terminal_name'); ident=q.get('terminal_id'); price=q.get('price_buy'); stamp=q.get('date_updated')
        if not isinstance(terminal,str) or not terminal.strip() or len(terminal)>200 or any(ord(c)<32 for c in terminal):continue
        if type(ident) is not int or ident<=0 or not numeric(price) or not 0<price<=1e12 or not isinstance(stamp,str) or len(stamp)>64:continue
        try:dt=datetime.fromisoformat(stamp.replace('Z','+00:00'))
        except ValueError:continue
        if dt.tzinfo is None or not now-timedelta(days=days)<=dt<=now:continue
        groups[ident].append((dt,Decimal(str(price)),terminal))
    result=[]
    for ident,group in groups.items():
        newest=max(x[0] for x in group);latest={(p,t) for dt,p,t in group if dt==newest}
        if len(latest)!=1:continue
        price,terminal=latest.pop();result.append((ident,terminal,price,newest))
    return sorted(result,key=lambda q:(q[2],q[1],q[0]))


def equipment(kb,kind,name,days):
    if kind not in KINDS:raise ValueError('Unsupported equipment category.')
    item=named(kb,'items_'+kind,name)
    quotes=quote_rows(item,days)
    lines=[f'{item["name"]} — imported UEX purchase quotes{provenance(item)}']
    lines += [f'{q[1]} (terminal {q[0]}): {q[2]:,.2f} aUEC each; {eastern.shown(q[3].isoformat())}' for q in quotes[:20]] or ['No positive unambiguous purchase quotes within exact patch and age limits.']
    lines.append('Snapshot reports only, not current stock, live prices or availability. Verify in game before travel.')
    return '\n'.join(lines)


def procurement(kb,name,days):
    days=number(days,1,365)
    if days!=int(days):raise ValueError('Quote age must be whole days.')
    with kb.connect() as db:
        db.execute('BEGIN');view=ReadView(db);r=current_plan(view,name)
        required=Counter((p['kind'],p['uuid'],p['item']) for p in r['ports'] if p['changed'])
        if not required:return 'No substitutions in reviewed plan; no purchases required by this plan.'
        catalogs={k:records(view,'items_'+k) for k in {k for k,_,_ in required}}
        lines=[f'{name} — {r["ship"]}; {r["version"]}; imported UEX quotes no older than {days:g} days.']
        total=Decimal(0); missing=[]; available=[]; now=datetime.now(timezone.utc)
        for (kind,uid,item_name),qty in sorted(required.items()):
            matches=[x for x in catalogs[kind] if x.get('uuid')==uid and x.get('version')==r['version'] and x.get('name')==item_name]
            quotes=quote_rows(matches[0],days,now) if len(matches)==1 else []
            if not quotes:
                missing.append(item_name);lines.append(f'{qty} × {item_name}: unknown price');continue
            ident,terminal,price,stamp=quotes[0];cost=price*qty;total+=cost
            lines.append(f'{qty} × {item_name}: {price:,.2f} each at {terminal} (terminal {ident}; {eastern.shown(stamp.isoformat())}); subtotal {cost:,.2f} aUEC')
            available.append((qty,{q[0]:q for q in quotes}))
        lines.append(f'{"Partial quoted subtotal" if missing else "Cheapest independent quoted total"}: {total:,.2f} aUEC.')
        if missing:lines.append('Complete cost and single-terminal basket unknown: missing quotes.')
        else:
            common=set.intersection(*(set(q) for _,q in available))
            baskets=[]
            for ident in common:
                names={q[ident][1] for _,q in available}
                if len(names)!=1:continue
                baskets.append((sum(q[ident][2]*qty for qty,q in available),names.pop(),ident))
            if baskets:
                cost,terminal,ident=min(baskets);lines.append(f'Cheapest complete single-terminal quote basket: {terminal} (terminal {ident}) — {cost:,.2f} aUEC.')
            else:lines.append('No complete single-terminal quote basket in eligible reports.')
        lines.append('No inventory deduction, stock quantity, travel costs, route feasibility or live availability inferred. No purchase or shopping-list change.')
        return '\n'.join(lines)


def command(kb,verb,args):
    if verb=='/ship-signatures' and len(args)==1:return signature(kb,*args)
    if verb=='/saved-signatures' and len(args)==1:return saved_signatures(kb,*args)
    if verb=='/equipment-prices' and len(args)==3:return equipment(kb,*args)
    if verb=='/joint-procurement' and len(args)==2:return procurement(kb,*args)
    if verb in ('/ship-signatures','/saved-signatures','/equipment-prices','/joint-procurement'):raise ValueError(HELP)
    return None
