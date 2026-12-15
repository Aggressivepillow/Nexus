"""Read-only integrated game operation review, not departure clearance."""
import json
import time
from .engineering import decode
from .condition_planner import name,number
from .profession_workflow import workflow,requirements
from .crew_assignment import labels
from .crew_objectives import objective_readiness
from .history_recommend import recommend
from .wiki_refresh import matches_version
from .ship_advisor import value

def review(kb,obj):
    if not isinstance(obj,dict) or set(obj)!={'history','profession','checks','fuel','crew_roles'}:
        raise ValueError('Expected history, profession, checks, fuel and crew_roles.')
    history=obj['history']
    historical=recommend(kb,history)
    patch=history['patch'];ship=name(history['ship'])
    job,_=workflow(obj['profession'])
    if job not in {c['activity'].casefold().strip() for c in history['candidates']}:
        raise ValueError('Selected profession must be a historical candidate.')
    required=requirements(job);checks=obj['checks']
    if not isinstance(checks,dict) or set(checks)-set(required) or any(v not in ('confirmed','blocked','unknown') for v in checks.values()):
        raise ValueError('Invalid profession readiness checks.')
    fuel=obj['fuel']
    if not isinstance(fuel,dict) or set(fuel)!={'remaining','required','reserve'}:raise ValueError('Fuel requires remaining, required and reserve.')
    fuel_values={k:None if v is None else number(v,0,1e9) for k,v in fuel.items()}
    roles=labels(obj['crew_roles'],12)
    blocked=[];unknown=[];notes=[]
    for key in required:
        state=checks.get(key,'unknown')
        if state=='blocked':blocked.append('Profession '+key)
        elif state=='unknown':unknown.append('Profession '+key)
    if any(v is None for v in fuel_values.values()):unknown.append('Entered fuel budget incomplete')
    elif fuel_values['remaining']<fuel_values['required']+fuel_values['reserve']:blocked.append('Entered fuel budget below required use plus reserve')
    else:notes.append('Entered fuel arithmetic meets reserve; route and units still require verification.')
    with kb.connect() as db:
        db.execute('BEGIN')
        tables={n for n, in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        rows=db.execute("SELECT name,body FROM records WHERE category='ships' AND version=? AND lower(name)=lower(?) LIMIT 2",(patch,ship)).fetchall()
        if len(rows)!=1:unknown.append('Exact-patch ship identity missing or ambiguous')
        else:
            title,body=rows[0];row=json.loads(body)
            if not isinstance(row,dict) or row.get('name')!=title or not matches_version(row,patch):unknown.append('Ship snapshot metadata mismatch')
            else:
                notes.append('Stock snapshot resolved; installed configuration not established.')
                for resource in ('power','cooling'):
                    gen=value(row,(resource,'generation_segments'))
                    for state in ('shields','quantum'):
                        demand=value(row,(resource,'used_segments_'+state))
                        if gen is None or demand is None:unknown.append(f'Stock {resource}/{state} margin unknown')
                        elif gen<demand:unknown.append(f'Stock {resource}/{state} deficit requires review')
        if 'conditions' in tables:
            total,due=db.execute('SELECT count(*),coalesce(sum(CASE WHEN percent<=threshold THEN 1 ELSE 0 END),0) FROM conditions WHERE lower(ship)=lower(?)',(ship,)).fetchone()
            if due:blocked.append(f'{due} manual maintenance reading(s) at or below entered thresholds')
            elif not total:unknown.append('No manual maintenance readings for ship')
            else:notes.append(f'{total} manual maintenance readings above thresholds; not a complete or current inspection.')
        else:unknown.append('No manual maintenance readings for ship')
        readiness=objective_readiness(db,time.time())
        for role in sorted(roles):
            state=readiness.get(role) if readiness is not None else None
            if state in ('offline','busy'):blocked.append(f'Crew {role}: manually reported {state}')
            elif state!='ready':unknown.append(f'Crew {role}: readiness missing, stale or ambiguous')
            else:notes.append(f'Crew {role}: recent manual ready report; verify now.')
        if not roles:notes.append('No required crew roles entered; solo suitability not verified.')
        for table in ('mission_board','expedition_register'):
            if table in tables:
                count=db.execute(f"SELECT count(*) FROM {table} WHERE state='active'").fetchone()[0]
                if count:notes.append(f'{count} active {table} record(s); reconcile existing commitments.')
    if not next(c['confirmed'] for c in history['candidates'] if c['activity'].casefold().strip()==job):
        unknown.append('Selected activity availability not confirmed in history screening')
    status='HOLD' if blocked else 'REVIEW REQUIRED' if unknown else 'ENTERED CHECKS MATCHED'
    lines=[f'Integrated operation decision review [{patch}] | {job} | {ship}: {status}.']
    lines.extend('HOLD: '+x for x in blocked)
    lines.extend('REVIEW: '+x for x in unknown)
    lines.extend('NOTE: '+x for x in notes)
    lines.extend(['Historical evidence (separate read snapshot; never overrides readiness gates):',historical,
                  'No live telemetry, current installed fit, verified fuel route, actual eligibility or departure clearance. No game or database changes.'])
    return '\n'.join(lines)

def command(kb,args):
    if len(args)!=1:raise ValueError('Use /operation-decision JSON scenario.')
    return review(kb,decode(args[0]))
