"""Integrated manual expedition review and local patch acquisition priorities."""
from .engineering import decode
from .crew_assignment import plan as crew_plan, render as crew_render
from .expedition import render as expedition_render, plan as expedition_plan
from .reconciliation import validate_scope,CATEGORY
import re


def review(obj):
    if not isinstance(obj,dict) or set(obj)!={'crew','expedition'}:
        raise ValueError('Expected crew and expedition scenario objects.')
    crew=crew_plan(obj['crew'])
    expedition=expedition_plan(obj['expedition'])
    feasible=any(r['feasible'] for r in expedition['destinations'])
    lines=['Integrated manual operation review.',
           f"Required simultaneous crew slots: {crew['required_filled']}/{crew['required_total']}."]
    for a in crew['assignments']:lines.append(f"{a['slot']}: {a['player'] or 'UNFILLED'}")
    if not crew['all_required_filled']:
        lines.append('HOLD: required crew coverage incomplete; expedition estimates below are conditional.')
    elif not feasible:lines.append('HOLD: no feasible entered expedition endpoint.')
    else:lines.append('Entered crew and route constraints matched; independently verify ship, equipment, conditions and access before proceeding.')
    for r in expedition['destinations']:
        lines.append(f"{r['destination']}: "+(f"{r['minutes']} min; net {r['net']:,} aUEC; {r['fuel']} arrival fuel ticks; objectives "+(', '.join(r['tasks']) or 'none') if r['feasible'] else 'unreachable in entered model'))
        if r['feasible']:
            lines.extend(f"  {s['action']} | {s['elapsed']} min | {s['fuel']} fuel ticks" for s in r['steps'])
    lines.append('No automatic departure, crew assignment or game actions. Individual role skills and route/task data are manual; ship fit and actual safety are not verified.')
    return '\n'.join(lines)


def patch_priorities(kb,version):
    validate_scope('ships',version)
    with kb.connect() as db:
        rows=db.execute("""SELECT category,count(*),
            sum(CASE WHEN version=? THEN 1 ELSE 0 END),
            sum(CASE WHEN version IS NULL OR trim(version)='' OR lower(version)='unknown' THEN 1 ELSE 0 END)
            FROM records GROUP BY category ORDER BY category LIMIT 257""",(version,)).fetchall()
    if len(rows)>256:raise ValueError('Category inventory exceeds 256; review narrower snapshot.')
    by_cat={c:(n,e,u) for c,n,e,u in rows}
    candidates=[]
    for c in set(by_cat)|{'ships','locations','missions'}:
        if not re.fullmatch(CATEGORY,c):continue
        n,e,u=by_cat.get(c,(0,0,0))
        if not e or e<n:
            candidates.append((0 if not e else 1,0 if c in ('ships','locations','missions') else 1,c,n,e,u))
    candidates.sort()
    lines=[f'Local acquisition review priorities for exact patch {version}. Missing exact rows first; core categories prioritized within each group.']
    for _,_,c,n,e,u in candidates[:30]:
        lines.append(f'{c}: {e}/{n} exact-tagged rows; {u} unversioned; '+('no exact patch coverage' if not e else 'mixed local versions'))
    if not candidates:lines.append('No gaps under this limited version-count heuristic.')
    if len(candidates)>30:lines.append(f'{len(candidates)-30} additional candidates omitted.')
    lines.append('Use reviewed additive reconciliation for selected supported categories. Historical records may be intentionally retained, and mixed versions do not prove missing entities. No internet request or automatic update; unsupported lore/commodity categories require separate acquisition.')
    return '\n'.join(lines)


def command(kb,verb,args):
    if verb=='/operation-review':
        if len(args)!=1:raise ValueError('Use /operation-review JSON scenario.')
        return review(decode(args[0]))
    if verb=='/patch-priorities':
        if len(args)!=1:raise ValueError('Use /patch-priorities exact patch.')
        return patch_priorities(kb,args[0])
    return None
