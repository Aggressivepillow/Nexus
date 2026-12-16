"""Bounded crafting reference from version-scoped public blueprint records."""
import json
import math
from .exploration import label,patch
from .location_intelligence import name,text

def normalize(record):
    if not isinstance(record,dict):raise ValueError('Invalid blueprint.')
    output=record.get('output')
    title=name(output) or text(record.get('name'))
    if not title or not isinstance(record.get('uuid'),str) or not record['uuid'].strip():raise ValueError('Missing blueprint identity or output name.')
    for key in ('ingredients','dismantle_returns','missions','unlocking_missions','tiers'):
        if key in record and record[key] is not None and (not isinstance(record[key],list) or len(record[key])>500):
            raise ValueError('Unexpected blueprint relationship shape: '+key)
    return {**record,'name':title}

def relation(item):
    if not isinstance(item,dict):return name(item) or 'unnamed recorded relationship'
    title=name(item.get('commodity')) or name(item.get('resource')) or name(item.get('item')) or name(item.get('mission')) or name(item)
    # Do not infer units from the numeric field.
    parts=[title or 'unnamed recorded relationship']
    for key in ('quantity','amount','unit','quality','tier'):
        v=item.get(key)
        if type(v) in (int,float) and math.isfinite(v):parts.append(f'{key}: {v:g}')
        elif text(v):parts.append(f'{key}: {v}')
    return ' | '.join(parts)

def matching_records(kb,version,item):
    version=patch(version);item=label(item)
    rows=[]
    total=0
    from .exact_index import exact_filter
    extra,params=exact_filter('blueprints_index',item)
    with kb.connect() as db:
        for title,body,source,stored in db.execute("SELECT name,body,source,version FROM records WHERE category='blueprints_index' AND lower(name)=lower(?)"+extra+" ORDER BY rowid LIMIT 101",(item,*params)):
            total+=len(body.encode('utf-8'))
            if total>16*1024*1024:raise ValueError('Blueprint lookup exceeds review limit.')
            r=json.loads(body)
            if not isinstance(r,dict) or r.get('requested_version')!=version:continue
            tags=[r[k] for k in ('version','game_version') if r.get(k) is not None]
            if any(v!=version for v in tags) or (tags and stored!=version) or (not tags and stored not in ('Unknown','',None)):continue
            rows.append((title,r,source,bool(tags)))
    return rows

def report(kb,version,item):
    rows=matching_records(kb,version,item)
    lines=[f'{len(rows)} matching local blueprint records for {item}; requested patch {version}.']
    for title,r,source,confirmed in rows[:10]:
        lines.append(f'{title} | UUID {str(r.get("uuid","unknown"))[:100]} | source: {source[:160]} | '+('returned exact-version tag' if confirmed else 'requested version only; unverified'))
        t=r.get('craft_time_seconds')
        if type(t) in (int,float) and math.isfinite(t) and t>=0:lines.append(f'Recorded craft time: {t:g} seconds.')
        for field in ('ingredients','dismantle_returns','missions','unlocking_missions','tiers'):
            values=r.get(field)
            lines.append(field.replace('_',' ').title()+':')
            if isinstance(values,list) and values:
                lines.extend('  '+relation(v) for v in values[:20])
            else:lines.append('  not recorded or unknown')
    if not rows:lines.append('Acquire the blueprint index in automatic knowledge synchronization; no recipe inferred.')
    lines.append('Snapshot relationships only. Verify actual recipe, required units, quality, unlock status and availability in game. No crafting actions performed.')
    return '\n'.join(lines)
