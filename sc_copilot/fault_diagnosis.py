"""Manual in-game engineering fault hypotheses; not actual telemetry or causal diagnosis."""
from itertools import combinations
from .engineering import decode
from .condition_planner import name,number

def diagnose(obj):
    if not isinstance(obj,dict) or set(obj)!={'patch','systems'}:
        raise ValueError('Expected patch and systems.')
    patch=name(obj['patch'])
    if patch.casefold() in ('unknown','any','unversioned'):raise ValueError('Exact patch required.')
    rows=obj['systems']
    if not isinstance(rows,list) or not 1<=len(rows)<=24:raise ValueError('Enter 1–24 systems, dependencies first.')
    spec=[];seen={}
    for row in rows:
        if not isinstance(row,dict) or set(row)!={'name','condition','minimum','observed','requires','weight'}:
            raise ValueError('Each system requires name, condition, minimum, observed, requires and weight.')
        title=name(row['name']);key=title.casefold()
        if key in seen:raise ValueError('Duplicate system name.')
        deps=row['requires']
        if not isinstance(deps,list) or any(not isinstance(d,str) or d.casefold() not in seen for d in deps):
            raise ValueError('Dependencies must refer to earlier systems.')
        deps=tuple(seen[d.casefold()] for d in deps)
        if len(set(deps))!=len(deps):raise ValueError('Duplicate dependency.')
        condition=row['condition']
        if condition is not None:condition=number(condition,0,100)
        minimum=number(row['minimum'],.01,100)
        observed=row['observed']
        if observed not in ('online','offline','unknown'):raise ValueError('Observed must be online, offline or unknown.')
        weight=number(row['weight'],0,1e6)
        seen[key]=len(spec)
        spec.append((title,condition,minimum,observed,deps,weight))
    known_bad={i for i,s in enumerate(spec) if s[1] is not None and s[1]<s[2]}
    unknown={i for i,s in enumerate(spec) if s[1] is None}
    def evaluate(faults,repair=()):
        offline=set(known_bad)|set(faults)
        offline-=set(repair)
        for i,s in enumerate(spec):
            if any(d in offline for d in s[4]):offline.add(i)
        return offline
    def mismatch(offline):
        return [s[0] for i,s in enumerate(spec) if (s[3]=='online' and i in offline) or (s[3]=='offline' and i not in offline)]
    baseline=evaluate(())
    lines=[f'In-game engineering fault review [{patch}]. Entered dependency model; unknown local conditions treated as healthy except when selected as hypotheses.',
           'Measured below threshold: '+(', '.join(spec[i][0] for i in sorted(known_bad)) or 'none'),
           'Baseline observation mismatches: '+(', '.join(mismatch(baseline)) or 'none')]
    hypotheses=[]
    for n in range(3):
        for faults in combinations(sorted(unknown),n):
            offline=evaluate(faults)
            if not mismatch(offline):hypotheses.append(faults)
        if hypotheses:break
    if hypotheses:
        lines.append(f'{len(hypotheses)} minimal consistent hypotheses with {len(hypotheses[0])} additional unknown-condition fault(s), within two-fault search.')
        for faults in hypotheses[:12]:lines.append('  '+(', '.join(spec[i][0] for i in faults) or 'No additional fault needed'))
        if len(hypotheses)>12:lines.append(f'  {len(hypotheses)-12} additional hypotheses omitted.')
        if hypotheses[0]:
            checks=set().union(*(set(h) for h in hypotheses))
            lines.append('Inspect uncertain candidates: '+', '.join(spec[i][0] for i in sorted(checks)))
    else:lines.append('No consistent hypothesis within entered thresholds/dependencies and two additional unknown-condition faults. Recheck observations and model; do not infer a specific cause.')
    # Rank confirmed below-threshold systems by modeled gain if restored individually.
    # All unknown conditions remain hypothetically healthy; no repair recommendation is asserted as certain.
    priorities=[]
    for i in known_bad:
        after=evaluate((),(i,))
        restored=baseline-after
        gain=sum(spec[j][5] for j in restored)
        priorities.append((-gain,spec[i][0].casefold(),i,restored))
    lines.append('Conditional individual restoration impact (unknown conditions assumed healthy):')
    for neg,_,i,restored in sorted(priorities):
        lines.append(f'  {spec[i][0]}: weighted gain {-neg:g}; modeled restored: '+(', '.join(spec[j][0] for j in sorted(restored)) or 'none; additional blockers remain'))
    if not priorities:lines.append('  No measured below-threshold systems.')
    lines.append('No probability, actual cause, resource network, repair duration, material availability or live game state inferred. Verify in-game observations and use /repair-plan for entered repair constraints. No game control or database changes.')
    return '\n'.join(lines)

def command(args):
    if len(args)!=1:raise ValueError('Use /engineering-faults JSON scenario.')
    return diagnose(decode(args[0]))
