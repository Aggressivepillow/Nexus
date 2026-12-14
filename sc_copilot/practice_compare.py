"""Star Citizen practice data only; no real-world weapons or sensor advice."""
from statistics import median
from .condition_planner import name,number
from .activity_history import patch
from .engineering import decode

METRICS={
    'hit_percent':('percent',100,True),'shield_remaining_percent':('percent',100,True),
    'countermeasure_use':('in-game units',10000,False),'completion_seconds':('seconds',36000,False),
    'fuel_used':('declared fuel units',1e9,False),'ir':('recorded IR units',1e12,False),
    'em':('recorded EM units',1e12,False),'heat':('recorded heat units',1e12,False),
    'power_margin':('recorded segments',1e9,True),'coolant_margin':('recorded segments',1e9,True),
    'net_earnings':('aUEC',1e12,True)
}
def validate(obj):
    if not isinstance(obj,dict) or set(obj)!={'version','ship','test','baseline','variant','metrics','pairs'}:
        raise ValueError('Expected version, ship, test, baseline, variant, metrics and paired trials.')
    version=patch(obj['version']);ship=name(obj['ship']);test=name(obj['test']);a=name(obj['baseline']);b=name(obj['variant'])
    if a.casefold()==b.casefold():raise ValueError('Distinct trial configuration names required.')
    metrics=obj['metrics'];pairs=obj['pairs']
    if not isinstance(metrics,list) or not 1<=len(metrics)<=6 or any(not isinstance(k,str) or k not in METRICS for k in metrics) or len(set(metrics))!=len(metrics):
        raise ValueError('Choose 1–6 distinct metrics: '+', '.join(METRICS))
    if not isinstance(pairs,list) or not 3<=len(pairs)<=30:raise ValueError('Enter 3–30 paired observations.')
    observed={k:[] for k in metrics}
    for pair in pairs:
        if not isinstance(pair,dict) or set(pair)!={'baseline','variant'}:raise ValueError('Each pair requires baseline and variant observations.')
        for side in pair.values():
            if not isinstance(side,dict) or set(side)!=set(metrics):raise ValueError('Each observation requires all selected metrics.')
        for k in metrics:
            _,hi,_=METRICS[k];lo=-hi if k in ('power_margin','coolant_margin','net_earnings') else 0
            x=number(pair['baseline'][k],lo,hi);y=number(pair['variant'][k],lo,hi)
            observed[k].append((x,y))
    return version,ship,test,a,b,pairs,observed


def review(obj):
    version,ship,test,a,b,pairs,observed=validate(obj)
    lines=[f'Star Citizen paired practice review [{version}] — {ship}, {test}. {len(pairs)} declared paired trials: {a} vs {b}.']
    for k,vals in observed.items():
        unit,_,higher=METRICS[k];diff=[y-x for x,y in vals]
        improved=sum((d>0 if higher else d<0) for d in diff)
        worsened=sum((d<0 if higher else d>0) for d in diff)
        lines.append(f'{k} ({unit}): baseline median {median(x for x,y in vals):g}, variant median {median(y for x,y in vals):g}; paired change median {median(diff):+g}, range {min(diff):+g} to {max(diff):+g}; {improved} favored, {worsened} unfavored, {len(vals)-improved-worsened} tied.')
    lines.append('Descriptive only. Keep game patch, ship fit, test conditions and units comparable; change one variable where possible. Favorable direction is metric-specific, not an overall ranking or combat outcome prediction. No actual game data verified; no control actions.')
    return '\n'.join(lines)

def command(kb,verb,args):
    if verb!='/practice-compare':return None
    if len(args)!=1:raise ValueError('Use /practice-compare JSON scenario.')
    return review(decode(args[0]))
