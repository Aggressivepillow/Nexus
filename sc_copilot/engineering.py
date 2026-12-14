"""Explicit player-entered game scenario models, not verified SC physics or telemetry."""
import json
from itertools import product
from math import prod, isclose
from .operations import label, number

HELP = ('/engineering-save name | JSON scenario; /engineering-run name; /engineering-list; '
        '/engineering-remove name; /engineering-optimize JSON candidate groups')
MAX_COMBINATIONS = 100_000


def scalar(value, maximum=1e9):
    if type(value) not in (int, float):
        raise ValueError('Scenario metrics must be numeric JSON values.')
    return number(value, 0, maximum)


def decode(raw):
    if len(raw) > 32768:
        raise ValueError('Scenario input exceeds 32 KiB.')
    from .core import strict_small_json
    return strict_small_json(raw)


def simulate(obj):
    """Greedy priority allocation, with explicit dependencies and a static heat model."""
    fields = {'power', 'cooling', 'seconds', 'heat', 'shield', 'shield_max', 'shield_regen', 'systems'}
    if not isinstance(obj, dict) or set(obj) != fields:
        raise ValueError('Scenario requires power, cooling, seconds, heat, shield, shield_max, shield_regen and systems.')
    power, cooling, seconds, heat, shield, shield_max, regen = (scalar(obj[k]) for k in ('power','cooling','seconds','heat','shield','shield_max','shield_regen'))
    if seconds > 3600 or shield > shield_max:
        raise ValueError('Duration limit 3600 seconds; starting shield cannot exceed capacity.')
    systems = obj['systems']
    if not isinstance(systems, list) or not 1 <= len(systems) <= 32:
        raise ValueError('Enter 1–32 systems in descending priority order.')
    known, rows, enabled = set(), [], set()
    remaining_power, remaining_cooling = power, cooling
    regen_enabled = False
    for item in systems:
        if not isinstance(item, dict) or set(item) != {'name','power','cooling','condition','requires','shield'}:
            raise ValueError('Each system requires name, power, cooling, condition, requires and shield.')
        if not isinstance(item['name'], str): raise ValueError('Invalid system name.')
        name = label(item['name']); key = name.casefold()
        if key in known: raise ValueError('Duplicate system.')
        dependencies = item['requires']
        if not isinstance(dependencies,list) or any(not isinstance(d,str) or d.casefold() not in known for d in dependencies):
            raise ValueError('Dependencies must name earlier systems; cycles and forward references are rejected.')
        known.add(key)
        p,c,condition = scalar(item['power']), scalar(item['cooling']), scalar(item['condition'],100)
        if type(item['shield']) is not bool: raise ValueError('shield must be boolean.')
        reason = 'allocated'
        if condition <= 0: reason = 'unavailable (zero condition)'
        elif any(d.casefold() not in enabled for d in dependencies): reason = 'dependency unavailable'
        elif p > remaining_power and not isclose(p,remaining_power,rel_tol=1e-12,abs_tol=0.0): reason = 'insufficient power'
        elif c > remaining_cooling and not isclose(c,remaining_cooling,rel_tol=1e-12,abs_tol=0.0): reason = 'insufficient cooling'
        else:
            enabled.add(key); remaining_power=max(0.0,remaining_power-p); remaining_cooling=max(0.0,remaining_cooling-c)
            regen_enabled |= item['shield']
        rows.append((name,reason))
    # Heat is deliberately a user-entered rate in arbitrary, mutually consistent units.
    # Cooling budget limits allocation above; spare cooling may dissipate entered heat.
    net_heat = max(0,heat-remaining_cooling)*seconds
    return {'systems':rows,'power_remaining':remaining_power,'cooling_remaining':remaining_cooling,
            'accumulated_heat':net_heat,'shield_final':min(shield_max,shield+(regen*seconds if regen_enabled else 0))}


def validate_timeline(obj):
    """Validate a bounded timeline before carrying simulated state across stages."""
    if not isinstance(obj,dict) or set(obj)!={'baseline','stages'}:raise ValueError('Expected baseline and stages.')
    baseline=obj['baseline']
    simulate(baseline)  # one bounded, local baseline check
    stages=obj['stages']
    if not isinstance(stages,list) or not 1<=len(stages)<=24:raise ValueError('Enter 1–24 stages.')
    elapsed=0;names={s['name'].casefold() for s in baseline['systems']}
    for stage in stages:
        if not isinstance(stage,dict) or set(stage)!={'name','seconds','power','cooling','conditions'}:
            raise ValueError('Each stage needs name, seconds, power, cooling and conditions.')
        if not isinstance(stage['name'],str):raise ValueError('Invalid stage name.')
        label(stage['name'])
        seconds=scalar(stage['seconds'],3600)
        if seconds<=0 or elapsed+seconds>3600:raise ValueError('Total duration must be positive and at most 3600 seconds.')
        elapsed+=seconds
        for field in ('power','cooling'):
            if stage[field] is not None:scalar(stage[field])
        changes=stage['conditions']
        if not isinstance(changes,dict) or len(changes)>32:raise ValueError('Conditions must map system names to 0–100.')
        seen=set()
        for system,value in changes.items():
            if not isinstance(system,str) or system.casefold() not in names or system.casefold() in seen:
                raise ValueError('Unknown or repeated condition override.')
            seen.add(system.casefold());scalar(value,100)
    return baseline,stages


def timeline(obj):
    """Evaluate successive manual changes with carried shield and heat accumulation."""
    baseline,stages=validate_timeline(obj)
    current=json.loads(json.dumps(baseline,allow_nan=False))
    heat_total=elapsed=0
    availability={label(s['name']):{'allocated':0.0,'unavailable':0.0,'reasons':{}} for s in baseline['systems']}
    lines=['Manual engineering timeline; independent priority allocation each stage, not game physics or telemetry.']
    for stage in stages:
        name=label(stage['name']);seconds=stage['seconds'];current['seconds']=seconds
        for field in ('power','cooling'):
            if stage[field] is not None:current[field]=stage[field]
        names={s['name'].casefold():s for s in current['systems']}
        for system,value in stage['conditions'].items():names[system.casefold()]['condition']=value
        result=simulate(current)
        elapsed+=seconds;heat_total+=result['accumulated_heat']
        current['shield']=result['shield_final']
        lines.append(f'{name} | elapsed {elapsed:g}s | shield {current["shield"]:g} | accumulated modeled heat {heat_total:g} | spare power {result["power_remaining"]:g} | spare cooling {result["cooling_remaining"]:g}')
        lines.extend(f'  {n}: {state}' for n,state in result['systems'])
        for n,state in result['systems']:
            summary=availability[n]
            if state=='allocated':summary['allocated']+=seconds
            else:
                summary['unavailable']+=seconds
                summary['reasons'][state]=summary['reasons'].get(state,0.0)+seconds
    lines.append('Modeled system availability (entered timeline only):')
    for n,summary in availability.items():
        reasons=', '.join(f'{reason}: {duration:g}s' for reason,duration in summary['reasons'].items())
        lines.append(f'  {n}: allocated {summary["allocated"]:g}s/{elapsed:g}s ({summary["allocated"]/elapsed*100:.1f}%); unavailable {summary["unavailable"]:g}s'+(f' ({reasons})' if reasons else '')+'.')
    lines.append('Condition is an explicit on/off gate at zero; positive condition values do not establish wear, derating or failure probability.')
    lines.append('Heat is cumulative positive excess only; no passive cooling, damage or physical resource topology is inferred. Changes persist until explicitly overridden.')
    return '\n'.join(lines)


def optimize(obj):
    """Exact selection for manually vetted candidates subject to budget and resource limits."""
    if not isinstance(obj,dict) or set(obj) != {'budget','power','cooling','groups'}:
        raise ValueError('Expected budget, power, cooling and groups.')
    limits = tuple(scalar(obj[k],1e12) for k in ('budget','power','cooling'))
    groups=obj['groups']
    if not isinstance(groups,list) or not 1<=len(groups)<=16:
        raise ValueError('Enter 1–16 candidate groups.')
    validated=[]
    for group in groups:
        if not isinstance(group,list) or not 1<=len(group)<=100: raise ValueError('Enter 1–100 candidates per group.')
        candidates=[]; names=set()
        for item in group:
            if not isinstance(item,dict) or set(item)!={'name','cost','power','cooling','score'} or not isinstance(item['name'],str):
                raise ValueError('Each candidate requires name, cost, power, cooling and score.')
            name=label(item['name'])
            if name.casefold() in names:raise ValueError('Duplicate candidate name within group.')
            names.add(name.casefold()); candidates.append((name,*(scalar(item[k],1e12) for k in ('cost','power','cooling','score'))))
        validated.append(candidates)
    if prod(map(len,validated))>MAX_COMBINATIONS:raise ValueError('Search limit exceeded; reduce candidate groups.')
    best=None
    for choices in product(*validated):
        cost,power,cooling,score=(sum(c[i] for c in choices) for i in range(1,5))
        if any(v>limit for v,limit in zip((cost,power,cooling),limits)):continue
        rank=(-score,cost,power,cooling,tuple(c[0] for c in choices))
        if best is None or rank<best[0]:best=(rank,choices)
    if best is None:return 'No candidate combination satisfies all three stated constraints.'
    rank,choices=best
    return f'Optimal entered candidate combination: {", ".join(c[0] for c in choices)}; score {-rank[0]:g}; cost {rank[1]:g}; power {rank[2]:g}; cooling {rank[3]:g}. Manual scores and candidate compatibility assumed; nothing applied or saved.'


def tables(db):
    db.execute('CREATE TABLE IF NOT EXISTS engineering_profiles (name TEXT PRIMARY KEY COLLATE NOCASE, body TEXT NOT NULL)')


def command(kb,verb,args):
    if verb=='/engineering-timeline':
        if len(args)!=1:raise ValueError('Use /engineering-timeline JSON scenario.')
        return timeline(decode(args[0]))
    if verb not in ('/engineering-save','/engineering-run','/engineering-list','/engineering-remove','/engineering-optimize'):return None
    if verb=='/engineering-optimize' and len(args)==1:return optimize(decode(args[0]))
    with kb.connect() as db:
        tables(db)
        if verb=='/engineering-save' and len(args)==2:
            name=label(args[0]); obj=decode(args[1]); simulate(obj)
            db.execute('BEGIN IMMEDIATE')
            if not db.execute('SELECT 1 FROM engineering_profiles WHERE name=?',(name,)).fetchone() and db.execute('SELECT count(*) FROM engineering_profiles').fetchone()[0]>=100:
                raise ValueError('Profile limit reached.')
            db.execute('INSERT OR REPLACE INTO engineering_profiles VALUES (?,?)',(name,json.dumps(obj,allow_nan=False)))
            return f'Saved manual engineering scenario {name}.'
        if verb=='/engineering-list' and not args:
            return '\n'.join(r[0] for r in db.execute('SELECT name FROM engineering_profiles ORDER BY name')) or 'No saved engineering scenarios.'
        if verb=='/engineering-remove' and len(args)==1:
            return 'Removed scenario.' if db.execute('DELETE FROM engineering_profiles WHERE name=?',(label(args[0]),)).rowcount else 'Scenario not found.'
        if verb=='/engineering-run' and len(args)==1:
            row=db.execute('SELECT body FROM engineering_profiles WHERE name=?',(label(args[0]),)).fetchone()
            if not row:raise ValueError('Scenario not found.')
            result=simulate(decode(row[0]))
            return ('Manual engineering scenario; not live telemetry or verified game physics.\n'+ '\n'.join(f'{name}: {state}' for name,state in result.pop('systems'))+'\n'+ '\n'.join(f'{key}: {val:g}' for key,val in result.items()))
    raise ValueError(HELP)
