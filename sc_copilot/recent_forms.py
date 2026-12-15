"""Structural and numeric validation for recent graphical planner drafts."""
from .condition_planner import name,number
from .mission_economy import integer
from .activity_history import ACTIVITIES,label

def fields(obj,keys):
    if not isinstance(obj,dict) or set(obj)!=set(keys.split()):raise ValueError('Unexpected or missing scenario fields: '+keys+'. Use the JSON editor for other shapes.')

def rows(obj,limit):
    if not isinstance(obj,list) or not 1<=len(obj)<=limit:raise ValueError(f'Enter 1–{limit} rows.')
    return obj

def unique(value,seen):
    title=name(value);key=title.casefold()
    if key in seen:raise ValueError('Duplicate name or selector.')
    seen.add(key)
    return key

def validate(verb,obj):
    keys={'/shield-stress':'patch seconds initial_pct events shields','/engineering-faults':'patch systems','/history-recommend':'patch ship location minutes max_loss min_attempts min_completion candidates'}
    if verb not in keys:raise ValueError('Unsupported recent form.')
    fields(obj,keys[verb])
    if name(obj['patch']).casefold() in ('any','unknown','unversioned'):raise ValueError('Enter exact patch.')
    seen=set()
    if verb=='/shield-stress':
        seconds=number(obj['seconds'],.1,3600);number(obj['initial_pct'],0,100)
        last=-1
        for e in rows(obj['events'],128):
            fields(e,'at damage')
            t=number(e['at'],0,seconds);number(e['damage'],0,1e9)
            if t<=last:raise ValueError('Damage event times must strictly increase.')
            last=t
        for s in rows(obj['shields'],8):
            fields(s,'shield capacity_pct regen_pct');unique(s['shield'],seen)
            number(s['capacity_pct'],.01,100);number(s['regen_pct'],0,100)
    elif verb=='/engineering-faults':
        for s in rows(obj['systems'],24):
            fields(s,'name condition minimum observed requires weight')
            deps=s['requires']
            if not isinstance(deps,list) or any(not isinstance(d,str) or d.casefold() not in seen for d in deps) or len({d.casefold() for d in deps})!=len(deps):
                raise ValueError('Dependencies must refer to distinct earlier systems.')
            unique(s['name'],seen)
            if s['condition'] is not None:number(s['condition'],0,100)
            number(s['minimum'],.01,100);number(s['weight'],0,1e6)
            if s['observed'] not in ('online','offline','unknown'):raise ValueError('Choose online, offline or unknown.')
    else:
        label(obj['ship']);label(obj['location'])
        for k,lo,hi in [('minutes',1,10080),('max_loss',0,10**12-1),('min_attempts',3,10000),('min_completion',0,100)]:
            integer(obj[k],lo,hi)
        for c in rows(obj['candidates'],len(ACTIVITIES)):
            fields(c,'activity confirmed')
            a=unique(c['activity'],seen)
            if a not in ACTIVITIES or type(c['confirmed']) is not bool:raise ValueError('Choose a listed activity and yes/no confirmation.')
    return obj
