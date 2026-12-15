"""Descriptive historical profession screening; never predicts mission availability."""
from collections import defaultdict
from fractions import Fraction
from statistics import median
from .activity_history import ACTIVITIES,OUTCOMES,LIMIT,patch,label
from .mission_economy import integer
from .engineering import decode

def recommend(kb,obj):
    if not isinstance(obj,dict) or set(obj)!={'patch','ship','location','minutes','max_loss','min_attempts','min_completion','candidates'}:
        raise ValueError('Expected patch, ship, location, minutes, max_loss, min_attempts, min_completion and candidates.')
    version=patch(obj['patch'])
    if version.casefold()=='unversioned':raise ValueError('Exact patch required.')
    ship=label(obj['ship']);location=label(obj['location'])
    minutes=integer(obj['minutes'],1,10080);loss=integer(obj['max_loss'],0,10**12-1)
    minimum=integer(obj['min_attempts'],3,10000);completion=integer(obj['min_completion'],0,100)
    candidates=obj['candidates']
    if not isinstance(candidates,list) or not 1<=len(candidates)<=len(ACTIVITIES):raise ValueError('Choose explicit candidate activities.')
    chosen={}
    for c in candidates:
        if not isinstance(c,dict) or set(c)!={'activity','confirmed'} or type(c['confirmed']) is not bool:raise ValueError('Candidate requires activity and confirmed.')
        activity=label(c['activity']).casefold()
        if activity not in ACTIVITIES or activity in chosen:raise ValueError('Unknown or duplicate activity.')
        chosen[activity]=c['confirmed']
    groups=defaultdict(list)
    with kb.connect() as db:
        db.execute('BEGIN')
        exists=db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='activity_history'").fetchone()
        if exists:
            rows=db.execute('SELECT activity,ship,location,minutes,revenue,costs,outcome FROM activity_history WHERE version=? LIMIT ?',(version,LIMIT+1)).fetchall()
            if len(rows)>LIMIT:raise ValueError('Historical scan limit exceeded.')
            for activity,s,l,m,r,c,o in rows:
                if activity not in chosen or s.casefold()!=ship.casefold() or l.casefold()!=location.casefold():continue
                if type(m) is not int or not 1<=m<=10080 or any(type(v) is not int or not 0<=v<10**12 for v in (r,c)) or o not in OUTCOMES:
                    raise ValueError('Invalid matching historical record; review ledger.')
                groups[activity].append((m,r-c,o))
    lines=[f'Historical activity screening [{version}] | {ship} | {location} | {minutes} min available.',
           'Only matching player-recorded attempts; all outcomes and entered costs included. Candidate confirmation is player-declared, not contract eligibility.']
    eligible=[]
    for activity,confirmed in chosen.items():
        entries=groups[activity];n=len(entries);issues=[]
        if not confirmed:issues.append('availability not confirmed')
        if n<minimum:issues.append(f'insufficient matching history ({n}/{minimum})')
        if not entries:
            lines.append(activity+': excluded — '+', '.join(issues));continue
        total=sum(m for m,_,_ in entries);net=sum(v for _,v,_ in entries);done=sum(o=='completed' for _,_,o in entries)
        worst=min(v for _,v,_ in entries);longest=max(m for m,_,_ in entries);hourly=Fraction(net*60,total)
        if done*100<n*completion:issues.append('observed completion below threshold')
        if worst < -loss:issues.append('observed loss exceeds limit')
        if longest>minutes:issues.append('longest observed attempt exceeds time budget')
        if net<=0:issues.append('nonpositive historical net')
        lines.append(f'{activity}: {n} attempts; {done}/{n} completed ({done/n*100:.1f}%); {float(hourly):,.2f} aUEC/hour; median net {median([v for _,v,_ in entries]):,.2f}; worst net {worst:,}; longest {longest} min.')
        if issues:lines.append('  Excluded: '+', '.join(issues))
        else:eligible.append((hourly,activity))
    eligible.sort(key=lambda r:(-r[0],r[1]))
    lines.append('Qualified historical leads: '+(' > '.join(a for _,a in eligible) or 'none')+'.')
    lines.append('Ranking is descriptive, not a probability, expected future reward or guaranteed loss/time ceiling. Do not pool other patches, ships or locations. Confirm actual mission, access, fuel, equipment and costs before departure. No network or database changes.')
    return '\n'.join(lines)

def command(kb,args):
    if len(args)!=1:raise ValueError('Use /history-recommend JSON scenario.')
    return recommend(kb,decode(args[0]))
