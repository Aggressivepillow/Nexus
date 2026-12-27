"""Bounded crafting reference from version-scoped public blueprint records."""
import json
import math
import sqlite3
from .exploration import label,patch
from .location_intelligence import name,text

def fallback_name(record):
    """A few Wiki blueprints (3 of 1,634 for 4.10.3) have no output name; one such record used to fail the whole
    blueprint download. Name them from the output class or blueprint key instead, e.g. BP_CRAFT_RADR_RSI_S04_Polaris."""
    output=record.get('output') if isinstance(record.get('output'),dict) else {}
    raw=text(record.get('output_name')) or text(record.get('key')) or text(output.get('class')) or text(record.get('output_class'))
    raw=raw[9:] if raw.upper().startswith('BP_CRAFT_') else raw
    return text(raw.replace('_',' '))

def normalize(record):
    if not isinstance(record,dict):raise ValueError('Invalid blueprint.')
    output=record.get('output')
    title=name(output) or text(record.get('name')) or fallback_name(record)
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
    for key in ('kind','quantity','quantity_scu','amount','unit','quality','tier'):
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
        for title,body,source,stored in db.execute("SELECT name,body,source,version FROM records WHERE category='blueprints_index' AND lower(name)=lower(?) AND (version=? OR version IN ('','Unknown') OR version IS NULL)"+extra+" ORDER BY rowid LIMIT 101",(item,version,*params)):
            total+=len(body.encode('utf-8'))
            if total>16*1024*1024:raise ValueError('Blueprint lookup exceeds review limit.')
            r=json.loads(body)
            if not isinstance(r,dict) or r.get('requested_version')!=version:continue
            tags=[r[k] for k in ('version','game_version') if r.get(k) is not None]
            if any(v!=version for v in tags) or (tags and stored!=version) or (not tags and stored not in ('Unknown','',None)):continue
            rows.append((title,r,source,bool(tags)))
    return rows

def newest_version(kb,item):
    """Choose by patch and build, regardless of the order snapshots arrived."""
    from .gameplay import patch as version_numbers
    item=label(item)
    with kb.connect() as db:
        versions=db.execute("SELECT DISTINCT version FROM records WHERE category='blueprints_index' AND lower(name)=lower(?) AND version NOT IN ('','Unknown')",(item,))
        return max((v for v, in versions if isinstance(v,str) and len(v)<=160),key=lambda v:(version_numbers(v),v),default=None)

def unlock_lines(kb,version,r):
    """'Unlocked by:' lines: each mission with its reward type, faction, standing, systems and drop chance."""
    from .blueprint_unlocks import line,missions_by_id
    values=r.get('unlocking_missions');count=r.get('unlocking_missions_count')
    if isinstance(values,list) and values:
        try:missions=missions_by_id(kb,version)
        except (sqlite3.Error,ValueError):missions={}   # Faction details are extra; a damaged missions table must not hide the unlocks.
        out=[f'Unlocked by {len(values)} mission'+('s' if len(values)!=1 else '')+' (Star Citizen Wiki, from game files):']
        out.extend('  '+line(v,missions) for v in values[:20])
        if len(values)>20:out.append(f'  …and {len(values)-20} more.')
        return out
    if r.get('is_available_by_default') is True:return ['Unlocked by: available by default, no mission needed.']
    if isinstance(values,list) or count==0:return ['Unlocked by: no unlocking mission recorded.']
    if type(count) is int and count>0:return [f'Unlocked by: {count} mission'+('s' if count!=1 else '')+' (names not downloaded yet; refresh knowledge).']
    return ['Unlocked by: not recorded or unknown.']

def report(kb,version,item=None):
    """report(kb, version, item), or report(kb, item) for the newest stored game version of that blueprint."""
    if item is None:
        item=version;version=newest_version(kb,item)
        if version is None:return f'No local blueprint named {label(item)}. Blueprints download with the knowledge base (Diagnostics); check the exact crafted item name. No recipe inferred.'
    rows=matching_records(kb,version,item)
    lines=[f'{len(rows)} matching local blueprint records for {item}; requested patch {version}.']
    for title,r,source,confirmed in rows[:10]:
        lines.append(f'{title} | UUID {str(r.get("uuid","unknown"))[:100]} | source: {source[:160]} | '+('returned exact-version tag' if confirmed else 'requested version only; unverified'))
        t=r.get('craft_time_seconds')
        if type(t) in (int,float) and math.isfinite(t) and t>=0:lines.append(f'Recorded craft time: {t:g} seconds.')
        if type(r.get('is_available_by_default')) is bool:lines.append('Available by default: '+('yes' if r['is_available_by_default'] else 'no, must be unlocked')+'.')
        for field in ('ingredients','dismantle_returns','missions','tiers'):
            values=r.get(field)
            lines.append(field.replace('_',' ').title()+':')
            if isinstance(values,list) and values:
                lines.extend('  '+relation(v) for v in values[:20])
            else:lines.append('  not recorded or unknown')
        lines.extend(unlock_lines(kb,version,r))
    if not rows:lines.append('Acquire the blueprint index in automatic knowledge synchronization; no recipe inferred.')
    lines.append('Snapshot relationships only. Verify actual recipe, required units, quality, unlock status and availability in game. No crafting actions performed.')
    return '\n'.join(lines)
