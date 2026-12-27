"""Read-only context assembled from explicit player records, not game telemetry."""
from .superseded import CURRENT
import json
from .gameplay import current
from .intelligence import preferences


def snapshot(kb):
    p=preferences(kb)
    result={'declared':{k:p[k] for k in ('ship','location','goal','role') if k in p},
            'missions':[],'expeditions':[],'crew_roles':[]}
    with kb.connect() as db:
        db.execute('BEGIN')
        tables={n for n, in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if 'mission_board' in tables:
            result['missions']=[{'name':n[:100],'state':s} for n,s in db.execute(
                "SELECT name,state FROM mission_board WHERE state IN ('active','planned') ORDER BY state,changed DESC LIMIT 3")]
        if 'expedition_register' in tables:
            for n,body,s,c in db.execute("SELECT name,body,state,completed FROM expedition_register WHERE state IN ('active','planned') ORDER BY state,updated DESC LIMIT 3"):
                route=json.loads(body)['route'];steps=route['steps']
                result['expeditions'].append({'name':n[:100],'state':s,'confirmed_steps':c,'total_steps':len(steps),
                                              'next_planned_action':steps[c]['action'][:160] if 0<=c<len(steps) else None})
        if 'plan_crew' in tables:
            # Do not include player names in the compact contextual projection.
            result['crew_roles']=[r[:100] for r, in db.execute('SELECT role FROM plan_crew ORDER BY role LIMIT 10')]
    return result


def report(kb):
    data=snapshot(kb)
    lines=['Declared operational context — local manual records only.']
    lines.extend(f'{k}: {v}' for k,v in data['declared'].items())
    lines.extend(f"Mission: {m['name']} ({m['state']})" for m in data['missions'])
    lines.extend(f"Expedition: {e['name']} ({e['state']}); {e['confirmed_steps']}/{e['total_steps']} steps; next planned action: {e['next_planned_action'] or 'none'}" for e in data['expeditions'])
    lines.append('Assigned role labels: '+(', '.join(data['crew_roles']) or 'none recorded'))
    lines.append('No live position, fuel, installed fit, crew availability or mission eligibility inferred.')
    return '\n'.join(lines)


def engineering_priorities(kb, ship):
    """Combine bounded manual maintenance evidence with stock resource margins."""
    from .ship_advisor import value
    lines=['Engineering review priorities (manual condition and stock snapshot only):']
    with kb.connect() as db:
        db.execute('BEGIN')
        exists=db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='conditions'").fetchone()
        total=due=0;rows=[]
        if exists:
            total,due=db.execute('SELECT count(*),coalesce(sum(CASE WHEN percent<=threshold THEN 1 ELSE 0 END),0) FROM conditions WHERE ship=?',(ship['name'],)).fetchone()
            rows=db.execute('SELECT component,percent,threshold FROM conditions WHERE ship=? AND percent<=threshold ORDER BY percent ASC,component LIMIT 10',(ship['name'],)).fetchall()
    if not total:lines.append('Maintenance coverage unknown: no manual component readings recorded.')
    else:
        lines.append(f'Manual maintenance: {due}/{total} recorded readings at or below their entered thresholds; unrecorded components remain unknown.')
        for component,percent,threshold in rows:
            lines.append(f'  Verify {component}: {percent:g}% versus entered {threshold:g}% threshold.')
        if due>len(rows):lines.append(f'  {due-len(rows)} additional threshold reminders omitted; review full maintenance register.')
    for resource in ('power','cooling'):
        gen=value(ship,(resource,'generation_segments'))
        for state in ('shields','quantum'):
            demand=value(ship,(resource,'used_segments_'+state))
            if gen is None or demand is None:
                lines.append(f'  Verify {resource}/{state}: stock margin unknown.')
            elif gen<demand:
                lines.append(f'  Review {resource}/{state}: stock deficit {gen-demand:+g} recorded segments.')
    lines.append('Manual condition is not a measured wear rate, resource derating factor, or departure clearance. Verify the installed loadout and actual allocation in-game.')
    return '\n'.join(lines)


def preflight(kb):
    from .gameplay import command
    p=preferences(kb)
    lines=[report(kb)]
    if p.get('ship') and not any(c in p['ship'] for c in ('|','\n','\r')):
        ship=p['ship']
        with kb.connect() as db:
            found=db.execute("SELECT name,version,body FROM records WHERE category='ships' AND lower(name)=lower(?) AND "+CURRENT+" LIMIT 20",(ship,)).fetchall()
        rows=current(json.loads(body) for _,_,body in found)
        matches=[m for m in found if json.loads(m[2]) in rows]
        from .operations import exact_patch
        row=json.loads(matches[0][2]) if len(matches)==1 else None
        if row is None:
            lines.append('Ship identity absent or ambiguous across local snapshots; stock resource and signature advisors held until a unique record is available.')
        elif not exact_patch(row) or row['version']!=matches[0][1]:
            lines.append('Ship identity lacking a consistent exact patch across local snapshots; stock resource and signature advisors held until a unique versioned record is available.')
        else:
            lines.append('Resolved stock snapshot: '+matches[0][0]+' ['+str(matches[0][1])+']. Installed configuration remains unknown.')
            lines.append(engineering_priorities(kb,row))
            for verb in ('/maintenance','/resources','/ship-signatures'):
                lines.append(command(kb,verb+' '+ship)[:1800])
            role={'pilot':'combat','engineer':'engineering','gunner':'combat','medic':'medical','trader':'hauling','explorer':'exploration'}.get(p.get('role'))
            if role:lines.append(command(kb,'/ship-readiness '+ship+' | '+role)[:1800])
    else:lines.append('Declare your exact ship to review recorded resource and maintenance information.')
    lines.append('Review each individual advisor version tag. This is a bounded local review, not permission to depart.')
    return '\n\n'.join(lines)


def command(kb,verb,args):
    if verb not in ('/operation-context','/operation-preflight'):return None
    if args:raise ValueError('Operation context and preflight take no arguments.')
    return report(kb) if verb=='/operation-context' else preflight(kb)
