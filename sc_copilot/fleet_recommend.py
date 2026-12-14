"""Read-only declared hangar and historical performance matching."""
import json
from .gameplay import at,numeric
from .condition_planner import name
from .activity_history import statistics,patch
from .engineering import decode

METRICS={'cargo':'cargo_capacity','shield':'shield_hp','hull':'health',
         'speed':'speed.scm','pilot_dps':'weaponry.pilot_dps','sustained_dps':'weaponry.pilot_sustained_dps'}


def compare(kb,version,metric,location,*,available_only=False):
    version=patch(version);location=name(location)
    if metric not in METRICS:raise ValueError('Choose metric: '+', '.join(METRICS))
    with kb.connect() as db:
        db.execute('BEGIN')
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='hangar'").fetchone():
            return [],[]
        entries=db.execute('SELECT id,name,location FROM hangar ORDER BY id LIMIT 1001').fetchall()
        if len(entries)>1000:raise ValueError('Hangar report supports at most 1000 entries.')
        from .hangar_availability import current
        states=current(db) if available_only else {}
        candidates=[];unresolved=[]
        for ident,ship,loc in entries:
            if location.casefold()!='any' and loc.casefold()!=location.casefold():continue
            if available_only and states.get(ident,('unknown',))[0]!='available':
                unresolved.append((ident,ship,loc,'not currently declared available'));continue
            records=db.execute("SELECT body FROM records WHERE category='ships' AND version=? AND lower(name)=lower(?) LIMIT 2",(version,ship)).fetchall()
            if len(records)!=1:
                unresolved.append((ident,ship,loc,'absent or ambiguous exact-patch record'));continue
            row=json.loads(records[0][0])
            value=at(row,*METRICS[metric].split('.'))
            if row.get('version',row.get('game_version'))!=version or not numeric(value) or not 0<=value<=1e12:
                unresolved.append((ident,ship,loc,'version or metric unknown'));continue
            candidates.append((ident,ship,loc,value))
    return sorted(candidates,key=lambda r:(-r[3],r[1].casefold(),r[0])),unresolved


def render(kb,version,metric,location,*,available_only=False):
    candidates,unknown=compare(kb,version,metric,location,available_only=available_only)
    lines=[f'Player-declared hangar [{version}] — ranked by recorded stock {METRICS[metric]}; no availability or installed-fit claim.']
    if available_only:lines.append('Filtered to unexpired player-declared available entries; verify actual availability.')
    for ident,ship,loc,value in candidates[:20]:lines.append(f'#{ident} {ship} @ {loc}: {value:g}')
    if not candidates:lines.append('No eligible recorded candidates.')
    if len(candidates)>20:lines.append(f'{len(candidates)-20} further candidates omitted.')
    for ident,ship,loc,why in unknown[:20]:lines.append(f'#{ident} {ship} @ {loc}: unranked ({why})')
    if len(unknown)>20:lines.append(f'{len(unknown)-20} further unresolved entries.')
    lines.append('Historical measured activity rates (all declared ships; not predicted income):')
    measured=[r for r in statistics(kb,version) if r['attempts']>=3 and r['net_per_hour']>0]
    for r in measured[:3]:lines.append(f"{r['activity']}: {r['net_per_hour']:,.0f} aUEC/hour across {r['attempts']} attempts")
    if not measured:lines.append('No repeated positive historical observations.')
    lines.append('Verify ownership, claim status, location, crew, fitted gear, game version and mission requirements before departure. A stock metric alone is not a role suitability score.')
    return '\n'.join(lines)


def command(kb,verb,args):
    if verb not in ('/hangar-recommend','/hangar-available-compare'):return None
    if len(args)!=3:raise ValueError('Use /hangar-recommend exact patch | cargo/shield/hull/speed/pilot_dps/sustained_dps | location or any.')
    return render(kb,*args,available_only=verb=='/hangar-available-compare')
