"""Bounded, stock-relative multi-type planning using explicit Online state deltas.
Not a live resource graph, a complete fit guarantee, or a game action.
"""
import hashlib
import json
from collections import Counter
from contextlib import contextmanager
from itertools import product
from math import prod
from .gameplay import named, records, numeric
from .operations import assess_records, label, number
from .planning import ports
from .editor import editable_leaf
from .ship_advisor import METRICS, unique_stock, value

MAX_COMBINATIONS = 100_000
OBJECTIVES = ('regen', 'capacity', 'power', 'cooling', 'stealth')
HELP = ('/joint-plan ship | objective | minimum power margin | minimum coolant margin | max added mass | max added EM | max changes; '
        '/joint-save name | same seven arguments; /joint-show name; /joint-list; /joint-remove name; '
        '/joint-shopping name | review token')


def online(row):
    """Full-rate recorded Online deltas, no inferred effects for unknown states."""
    network = row.get('resource_network')
    if not isinstance(network, dict) or network.get('is_networked') is not True:
        return None
    states = network.get('states')
    if not isinstance(states, list):
        return None
    matches = [s for s in states if isinstance(s, dict) and s.get('name') == 'Online']
    if len(matches) != 1 or not isinstance(matches[0].get('deltas'), list) or not matches[0]['deltas']:
        return None
    rates = dict.fromkeys(('power_generation','power_demand','coolant_generation','coolant_demand'), 0.0)
    names = {'Power':'power','Coolant':'coolant'}
    for d in matches[0]['deltas']:
        if not isinstance(d,dict) or not numeric(d.get('rate')) or not 0 <= d['rate'] <= 1e9:
            return None
        kind, res, rate = d.get('type'), d.get('resource'), d['rate']
        if not isinstance(res, str) or kind not in ('Generation','Consumption','Conversion'):
            return None
        if res not in names:  # Only documented resource channels are modeled.
            return None
        rates[names[res]+('_generation' if kind=='Generation' else '_demand')] += rate
        if kind=='Conversion':
            generated, gr = d.get('generated_resource'),d.get('generated_rate')
            if not isinstance(generated,str) or generated not in ('Power','Coolant','Shield') or not numeric(gr) or not 0<=gr<=1e9:
                return None
            if generated in names: rates[names[generated]+'_generation'] += gr
        # This is full-rate arithmetic, not a simulation of minimum fractions or relays.
    return tuple(rates.values())


def metrics(row,kind):
    r=online(row)
    mass,em=value(row,('mass',)),value(row,('emission','em_max'))
    regen=value(row,METRICS['Shield']['regen']) if kind=='Shield' else 0
    cap=value(row,METRICS['Shield']['capacity']) if kind=='Shield' else 0
    if r is None or None in (mass,em,regen,cap): return None
    vals=(*r,mass,em,regen,cap)
    return vals if all(0<=v<=1e9 for v in vals) else None


def objective_delta(d,objective):
    return {'regen':d[6],'capacity':d[7],'power':d[0]-d[1],'cooling':d[2]-d[3],'stealth':-d[5]}[objective]


def prune(choices,objective):
    # Preserve exact optimal score, feasibility and tie-breaking by only dropping
    # choices with a strictly better ranking metric or a no-worse name tie.
    def vector(c):
        d=c['delta'];return (objective_delta(d,objective),d[0]-d[1],d[2]-d[3],-d[4],-d[5],-c['changed'])
    ranked=[(c,vector(c)) for c in choices]
    result=[]
    for c,v in ranked:
        if any(other is not c and all(a>=b for a,b in zip(w,v)) and
               (w[0]>v[0] or w[5]>v[5] or w[3]>v[3] or w[4]>v[4] or other['item'].casefold()<c['item'].casefold())
               for other,w in ranked):continue
        result.append(c)
    return result


class ReadView:
    """Reuse one SQLite transaction for all named/records reads."""
    def __init__(self,db):self.db=db
    @contextmanager
    def connect(self):yield self.db


def plan(kb,*args):
    with kb.connect() as db:
        db.execute('BEGIN')
        return _plan(ReadView(db),*args)


def _plan(kb,ship_name,objective,pmin,cmin,mass_max,em_max,changes,*,owned=None):
    if objective not in OBJECTIVES: raise ValueError('Objective must be '+', '.join(OBJECTIVES))
    pmin,cmin=(number(x,-1e9,1e9) for x in (pmin,cmin))
    mass_max,em_max=(number(x,0,1e9) for x in (mass_max,em_max))
    changes=number(changes,0,16)
    if int(changes)!=changes:raise ValueError('Maximum changes must be an integer.')
    ship=named(kb,'ships',ship_name); version=ship.get('version')
    if not version:raise ValueError('Exact snapshot version required.')
    base=tuple(value(ship,p) for p in (('power','generation_segments'),('power','used_segments_shields'),('cooling','generation_segments'),('cooling','used_segments_shields')))
    if None in base or any(v>1e9 for v in base):raise ValueError('Complete recorded shield-state ship budgets required.')
    all_ports=list(ports(ship)); counts=Counter(str(p.get('name','')).casefold() for p in all_ports)
    catalogs={k:records(kb,'items_'+k) for k in METRICS}
    available=None
    if owned is not None:
        if not isinstance(owned,list) or len(owned)>128:raise ValueError('Declare up to 128 owned exact kind/UUID quantities.')
        available={}
        for row in owned:
            if not isinstance(row,dict) or set(row)!={'kind','uuid','quantity'}:raise ValueError('Owned row needs kind, uuid and quantity.')
            kind,uid,qty=row['kind'],row['uuid'],row['quantity']
            if not isinstance(kind,str) or kind not in catalogs or not isinstance(uid,str) or not uid or type(qty) is not int or not 0<=qty<=10000:raise ValueError('Invalid owned equipment declaration.')
            key=(kind,uid)
            if key in available or sum(r.get('uuid')==uid and r.get('version')==version for r in catalogs[kind])!=1:raise ValueError('Owned equipment identity must resolve uniquely at ship patch.')
            available[key]=qty
    groups=[]; skipped=[]; stock_totals=[0.0]*8
    for p in all_ports:
        kind=p.get('type'); name=p.get('name')
        if kind not in METRICS:
            # A possible engineering port with ambiguous recorded type is not substituted.
            if any(isinstance(s,dict) and s.get('type') in METRICS for s in (p.get('compatible_types') or [])):
                skipped.append(str(name))
            continue
        catalog=catalogs[kind];old=unique_stock(catalog,p,version)
        if not isinstance(name,str) or not name or counts[name.casefold()]!=1 or not editable_leaf(p) or not old or old.get('type')!=kind or old.get('ports'):
            skipped.append(str(name));continue
        m=metrics(old,kind)
        if m is None or not isinstance(old.get('name'),str):skipped.append(name);continue
        ids=Counter(r['uuid'] for r in catalog if r.get('version')==version and isinstance(r.get('uuid'),str))
        names=Counter(str(r.get('name','')).casefold() for r in catalog if r.get('version')==version)
        stock_totals=[x+y for x,y in zip(stock_totals,m)]
        choices=[{'item':old['name'],'uuid':old['uuid'],'delta':[0.0]*8,'changed':0}]
        for r in catalog:
            n,uid=r.get('name'),r.get('uuid')
            if not isinstance(n,str) or not n or names[n.casefold()]!=1 or not isinstance(uid,str) or not uid or uid==old['uuid'] or ids[uid]!=1 or r.get('ports'):continue
            reasons,unknown=assess_records(ship,p,kind,r)
            if reasons or unknown:continue
            if available is not None and not available.get((kind,uid),0):continue
            v=metrics(r,kind)
            if v is None:continue
            choices.append({'item':n,'uuid':uid,'delta':[a-b for a,b in zip(v,m)],'changed':1})
        if len(choices)>256:raise ValueError('Candidate group limit exceeded.')
        # Dominance pruning across different identities is unsafe with shared quantity limits.
        groups.append((name,kind,old['name'],choices if available is not None else prune(choices,objective)))
    if not groups:raise ValueError('No documented editable engineering leaf ports with Online state data.')
    if objective in ('regen','capacity') and not any(g[1]=='Shield' for g in groups):raise ValueError('No eligible documented shield ports for this objective.')
    if len(groups)>16 or prod(len(g[3]) for g in groups)>MAX_COMBINATIONS:raise ValueError('Joint search limit exceeded; no approximate result supplied.')
    # The selected stock components must fit inside recorded baseline totals.
    # If the provider's state totals cannot reconcile, refuse the model.
    if any(a>b+1e-6 for a,b in zip(stock_totals[:4],base)):
        raise ValueError('Selected Online stock resource totals exceed recorded ship baseline; cannot reconcile.')
    best=None
    for picks in product(*(g[3] for g in groups)):
        if available is not None:
            required=Counter((g[1],c['uuid']) for g,c in zip(groups,picks) if c['changed'])
            if any(q>available.get(k,0) for k,q in required.items()):continue
        d=[sum(c['delta'][i] for c in picks) for i in range(8)]
        n=sum(c['changed'] for c in picks)
        candidate=[a+b for a,b in zip(base,d[:4])]
        pm,cm=candidate[0]-candidate[1],candidate[2]-candidate[3]
        if min(candidate)<-1e-6 or pm+1e-6<pmin or cm+1e-6<cmin or d[4]>mass_max+1e-6 or d[5]>em_max+1e-6 or n>changes:continue
        rank=(-objective_delta(d,objective),n,d[4],d[5],tuple(c['item'].casefold() for c in picks))
        if best is None or rank<best[0]:best=(rank,picks,d,candidate)
    if best is None:raise ValueError('No documented combination meets all specified limits (stock deficits may require an explicit negative margin target).')
    _,picks,d,candidate=best
    return {'ship':ship['name'],'version':version,'objective':objective,'constraints':[pmin,cmin,mass_max,em_max,int(changes)],
            'stock':list(base),'candidate':candidate,'delta':d,'eligible_stock_shield':stock_totals[6:8],
            'excluded':skipped,'ports':[{'port':g[0],'kind':g[1],'stock':g[2],**c} for g,c in zip(groups,picks)]}


def digest(result):
    return hashlib.sha256(json.dumps(result,sort_keys=True,ensure_ascii=True,allow_nan=False,separators=(',',':')).encode()).hexdigest()[:20]


def render(r):
    lines=[f'{r["ship"]} — {r["version"]}; joint {r["objective"]} plan (recorded shield-state baseline).']
    for name,a,b in zip(('Power generation','Power demand','Coolant generation','Coolant demand'),r['stock'],r['candidate']):lines.append(f'{name}: {a:g} stock → {b:g} candidate')
    for i,n in [(0,'Power'),(2,'Coolant')]:
        a,b=r['stock'],r['candidate'];lines.append(f'{n} margin: {a[i]-a[i+1]:+g} → {b[i]-b[i+1]:+g}')
    lines += [f'Eligible shield regeneration: {r["eligible_stock_shield"][0]:g} → {r["eligible_stock_shield"][0]+r["delta"][6]:g}; capacity: {r["eligible_stock_shield"][1]:g} → {r["eligible_stock_shield"][1]+r["delta"][7]:g}.',f'Mass delta {r["delta"][4]:+g}; summed EM-max delta {r["delta"][5]:+g}.']
    lines += [f'{p["port"]}: {p["stock"]} → {p["item"]}' for p in r['ports']]
    if r['excluded']:lines.append('Excluded/unresolved engineering ports (held unchanged): '+', '.join(r['excluded']))
    lines.append('Full-rate Online state deltas only; baseline includes unchanged equipment. No fractional allocation, connectivity, thermal, signature or actual fit guarantee. No prices or game actions.')
    return '\n'.join(lines)


def tables(db):
    db.execute('CREATE TABLE IF NOT EXISTS joint_plans (name TEXT PRIMARY KEY COLLATE NOCASE, body TEXT NOT NULL)')


def saved(kb,name):
    with kb.connect() as db:
        tables(db);row=db.execute('SELECT body FROM joint_plans WHERE name=?',(label(name),)).fetchone()
    if not row:raise ValueError('Saved joint plan not found.')
    return json.loads(row[0])


def shopping(kb,name,token):
    r=saved(kb,name)
    if token!=digest(r):raise ValueError('Review saved plan and supply its exact review token.')
    from .player_tools import records_table,label as item_label
    required=Counter(item_label(p['item']) for p in r['ports'] if p['changed'])
    with kb.connect() as db:
        tables(db);records_table(db);db.execute('BEGIN IMMEDIATE')
        row=db.execute('SELECT body FROM joint_plans WHERE name=?',(label(name),)).fetchone()
        if not row or json.loads(row[0])!=r:raise ValueError('Saved plan changed; review again.')
        current=_plan(ReadView(db),r['ship'],r['objective'],*r['constraints'])
        if current!=r:raise ValueError('Snapshot/candidate result changed; save and review a new plan.')
        for item,n in required.items():
            row=db.execute("SELECT value FROM player_records WHERE kind='shopping' AND name=?",(item,)).fetchone()
            old=int(row[0]) if row else 0
            if not 0<=old<=1000000:raise ValueError('Invalid existing shopping quantity.')
            db.execute("INSERT INTO player_records VALUES ('shopping',?,?) ON CONFLICT(kind,name) DO UPDATE SET value=excluded.value",(item,str(max(old,n))))
    return 'Shopping list updated to at least the recommended quantities (existing larger quantities preserved; repeat is idempotent). No purchase or inventory deduction: '+(', '.join(f'{n} × {item}' for item,n in sorted(required.items())) or 'no substitutions')


def command(kb,verb,args):
    if verb=='/joint-owned-plan':
        from .engineering import decode
        if len(args)!=8:raise ValueError('Use /joint-owned-plan with the seven joint-plan arguments followed by JSON owned quantities.')
        owned=decode(args[-1])
        if not isinstance(owned,list):raise ValueError('Owned quantities must be a JSON array.')
        with kb.connect() as db:
            db.execute('BEGIN')
            r=_plan(ReadView(db),*args[:-1],owned=owned)
        return render(r)+'\nChanged components limited to declared spare exact-patch UUID quantities. Stock kept in place does not consume spares; removed equipment is not credited. No inventory or fit changes.'
    if verb=='/joint-plan' and len(args)==7:return render(plan(kb,*args))
    if verb=='/joint-save' and len(args)==8:
        name=label(args[0]);r=plan(kb,*args[1:])
        with kb.connect() as db:
            tables(db);db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT 1 FROM joint_plans WHERE name=?',(name,)).fetchone():raise ValueError('Name already exists; remove or choose a new name.')
            if db.execute('SELECT count(*) FROM joint_plans').fetchone()[0]>=100:raise ValueError('Saved plan limit reached.')
            db.execute('INSERT INTO joint_plans VALUES (?,?)',(name,json.dumps(r,allow_nan=False)))
        return render(r)+'\nSaved plan '+name+'; review token '+digest(r)
    if verb=='/joint-show' and len(args)==1:
        r=saved(kb,args[0]);return 'Historical saved comparison (recompute against current data before use).\n'+render(r)+'\nReview token '+digest(r)
    if verb=='/joint-shopping' and len(args)==2:return shopping(kb,*args)
    if verb in ('/joint-list','/joint-remove'):
        with kb.connect() as db:
            tables(db)
            if verb=='/joint-list' and not args:return '\n'.join(n for n, in db.execute('SELECT name FROM joint_plans ORDER BY name')) or 'No saved joint plans.'
            if verb=='/joint-remove' and len(args)==1:return 'Plan removed.' if db.execute('DELETE FROM joint_plans WHERE name=?',(label(args[0]),)).rowcount else 'Plan not found.'
    if verb.startswith('/joint-'):raise ValueError(HELP)
    return None
