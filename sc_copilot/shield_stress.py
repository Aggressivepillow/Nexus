"""Star Citizen shield scenario only; no real-world or live game prediction."""
import json
from .engineering import decode
from .condition_planner import number,name
from .gameplay import at,numeric
from .wiki_refresh import matches_version
from .item_ranking import unit

def lookup(db,patch,selector):
    sql="SELECT name,body,source FROM records WHERE category='items_Shield' AND version=?"
    if selector.startswith('uuid:'):
        sql+=" AND json_extract(body,'$.uuid')=?";key=selector[5:]
    else:
        sql+=' AND lower(name)=lower(?)';key=selector
    rows=db.execute(sql+' LIMIT 2',(patch,key)).fetchall()
    if len(rows)!=1:raise ValueError('Shield absent or ambiguous in exact patch.')
    title,body,source=rows[0];row=json.loads(body)
    if not matches_version(row,patch) or row.get('type')!='Shield':raise ValueError('Shield body patch/type mismatch.')
    fields=('shield.max_health','shield.regen_rate','shield.regen_delay.damage','shield.regen_delay.downed')
    values=[at(row,*f.split('.')) for f in fields]
    if any(not numeric(v) or not 0<=v<=1e9 for v in values) or values[0]<=0:
        raise ValueError('Incomplete recorded shield capacity, regeneration or delay.')
    return title,values,tuple(unit(row,f) for f in fields),source

def simulate(capacity,rate,damage_delay,down_delay,initial,events,seconds):
    hp=capacity*initial/100;last=0;ready=down_delay if hp==0 else damage_delay
    depleted=0;overflow=0;minimum=hp;points=[]
    for stamp,damage in events:
        hp=min(capacity,hp+max(0,stamp-max(last,ready))*rate)
        before=hp
        absorbed=min(hp,damage);hp-=absorbed;overflow+=damage-absorbed
        if before>0 and hp==0:depleted+=1
        if damage>0:ready=stamp+(down_delay if hp==0 else damage_delay)
        minimum=min(minimum,hp);last=stamp
        points.append((stamp,hp))
    hp=min(capacity,hp+max(0,seconds-max(last,ready))*rate)
    return hp,minimum,depleted,overflow,points

def compare(kb,obj):
    if not isinstance(obj,dict) or set(obj)!={'patch','seconds','initial_pct','events','shields'}:raise ValueError('Expected patch, seconds, initial_pct, events and shields.')
    patch=name(obj['patch'])
    if patch.casefold() in ('any','unknown','unversioned'):raise ValueError('Exact patch required.')
    seconds=number(obj['seconds'],.1,3600);initial=number(obj['initial_pct'],0,100)
    events=obj['events'];shields=obj['shields']
    if not isinstance(events,list) or not 1<=len(events)<=128 or not isinstance(shields,list) or not 1<=len(shields)<=8:
        raise ValueError('Use 1–128 damage events and 1–8 shield alternatives.')
    parsed=[];last=-1
    for e in events:
        if not isinstance(e,dict) or set(e)!={'at','damage'}:raise ValueError('Event requires at and damage.')
        t=number(e['at'],0,seconds);d=number(e['damage'],0,1e9)
        if t<=last:raise ValueError('Events must have strictly increasing times; combine simultaneous events.')
        last=t;parsed.append((t,d))
    rows=[];seen=set()
    with kb.connect() as db:
        db.execute('BEGIN')
        for s in shields:
            if not isinstance(s,dict) or set(s)!={'shield','capacity_pct','regen_pct'}:raise ValueError('Shield requires selector, capacity_pct and regen_pct.')
            selector=name(s['shield'])
            if selector.casefold() in seen:raise ValueError('Duplicate shield selector.')
            seen.add(selector.casefold())
            title,vals,units,source=lookup(db,patch,selector)
            cap,rate,damage_delay,down_delay=vals
            cap*=number(s['capacity_pct'],.01,100)/100
            rate*=number(s['regen_pct'],0,100)/100
            outcome=simulate(cap,rate,damage_delay,down_delay,initial,parsed,seconds)
            rows.append((title,cap,outcome,units,source))
    if len({r[3] for r in rows})>1:raise ValueError('Comparison withheld: mixed declared units or missing unit metadata.')
    # Only raw compatible snapshot fields, never infer physical equivalence from labels.
    lines=[f'Game shield stress comparison [{patch}], {seconds:g}s; {len(parsed)} entered damage events.',
           'One independent shield component per alternative; recorded field units/semantics not independently verified. Assume continuous available resources and entered damage already expressed in compatible shield units.']
    for title,cap,outcome,units,source in sorted(rows,key=lambda r:(r[2][3],-r[2][0]/r[1],r[0].casefold())):
        hp,minimum,depleted,overflow,points=outcome
        lines.append(f'{title}: final {hp:.2f}/{cap:.2f}; minimum {minimum:.2f}; depletion events {depleted}; unabsorbed entered damage {overflow:.2f}. Source: {str(source)[:240]}')
        lines.append('  Event states: '+', '.join(f'{t:g}s={v:.2f}' for t,v in points[:12])+(' (additional events omitted)' if len(points)>12 else ''))
    lines.append('Ordered by unabsorbed entered damage then final capacity fraction. No hull damage, shield faces, resistance, actual fitting, live damage or game control modeled. Recharge delay restarts on positive damage, using downed delay if depleted; this is an explicit simplified model.')
    return '\n'.join(lines)

def command(kb,args):
    if len(args)!=1:raise ValueError('Use /shield-stress JSON scenario.')
    return compare(kb,decode(args[0]))
