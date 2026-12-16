"""Read-only cross-source material discovery; explicit relationships, never inferred spawns."""
import json
import math
import time
from collections import defaultdict
from .exploration import patch,label
from .location_intelligence import name
from .wiki_refresh import matches_version
from .community_cache import TTL

MAX_ROWS=20000
MAX_BYTES=32*1024*1024

def numeric(v):
    return type(v) in (int,float) and math.isfinite(v)

def material_name(value):
    if isinstance(value,dict):
        return name(value.get('commodity')) or name(value.get('resource')) or name(value.get('item')) or name(value)
    return name(value)

def contains_material(values,material):
    return isinstance(values,list) and any(material_name(v).casefold()==material.casefold() for v in values[:500])

def market_leads(db,version,material,now):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='market_cache'").fetchone():return ['No local market cache.']
    record=db.execute('SELECT fetched,body FROM market_cache WHERE commodity=? COLLATE NOCASE',(material,)).fetchone()
    if not record:return ['No matching cached commodity reports.']
    fetched,body=record
    if not numeric(fetched) or not 0<=now-fetched<=TTL:return ['Matching market cache is expired or invalid.']
    if len(body.encode('utf-8'))>MAX_BYTES:raise ValueError('Market report exceeds review limit.')
    rows=json.loads(body)
    if not isinstance(rows,list) or len(rows)>500:raise ValueError('Invalid market report set.')
    groups=defaultdict(list)
    for row in rows:
        if not isinstance(row,dict) or row.get('game_version')!=version or name(row.get('commodity_name')).casefold()!=material.casefold():continue
        terminal=name(row.get('terminal_name'))
        if terminal:groups[terminal.casefold()].append(row)
    eligible=[];conflicts=0
    for group in groups.values():
        fields=('price_buy','scu_buy')
        projections={tuple(row.get(k) if numeric(row.get(k)) else None for k in fields) for row in group}
        if len(projections)!=1:
            conflicts+=1;continue
        fresh=[r for r in group if numeric(r.get('date_modified')) and 0<=now-r['date_modified']<=TTL]
        if not fresh:continue
        r=max(fresh,key=lambda r:r['date_modified'])
        price,stock=tuple(r.get(k) for k in fields)
        if numeric(price) and numeric(stock) and price>0 and stock>0:
            eligible.append((price,name(r['terminal_name']),stock,(now-r['date_modified'])/60))
    lines=[f'{len(eligible)} recent exact-patch reported buy leads; {conflicts} conflicting terminal groups excluded.']
    for price,terminal,stock,age in sorted(eligible)[:10]:
        lines.append(f'  {terminal}: reported buy {price:g} aUEC/SCU; reported stock {stock:g} SCU; source age {age:.1f} min.')
    if not eligible:lines.append('No eligible recent buy report; no availability inferred.')
    return lines

def report(kb,version,material,*,now=None):
    version=patch(version);material=label(material,200)
    now=time.time() if now is None else now
    if not numeric(now) or now<=0:raise ValueError('Invalid clock.')
    metadata=[];recipes=[];locations=[];generic=0;scanned=0;size=0
    with kb.connect() as db:
        db.execute('BEGIN')
        query="""SELECT category,name,body,source,version FROM records WHERE
         (category IN ('commodities_index','commodities_details') AND lower(name)=lower(?))
         OR (category IN ('blueprints_index','locations') AND version IN (?, 'Unknown'))
         ORDER BY category,name,rowid LIMIT ?"""
        for category,title,body,source,stored in db.execute(query,(material,version,MAX_ROWS+1)):
            scanned+=1;size+=len(body.encode('utf-8'))
            if scanned>MAX_ROWS or size>MAX_BYTES:raise ValueError('Material discovery scan exceeds review limit.')
            row=json.loads(body)
            if not isinstance(row,dict):continue
            if category=='locations':
                if stored!=version or not matches_version(row,version):continue
                if row.get('has_resources') is True:generic+=1
                if contains_material(row.get('resources'),material):locations.append((title,source))
                continue
            if row.get('requested_version')!=version:continue
            tags=[row[k] for k in ('version','game_version') if row.get(k) is not None]
            if any(t!=version for t in tags) or (tags and stored!=version) or (not tags and stored!='Unknown'):continue
            scope='returned exact-version tag' if tags else 'requested scope only; unverified'
            if category=='blueprints_index':
                for field in ('ingredients','dismantle_returns'):
                    if contains_material(row.get(field),material):recipes.append((title,field,scope,source))
            else:
                detail=row.get('detail') if category=='commodities_details' else row
                if not isinstance(detail,dict):continue
                if category=='commodities_details':
                    if detail.get('uuid')!=row.get('uuid') or any(detail[k]!=version for k in ('version','game_version') if detail.get(k) is not None):continue
                fields=[]
                for key in ('kind','tier','density_g_per_cc','instability','resistance'):
                    v=detail.get(key)
                    if numeric(v) or name(v):fields.append(f'{key}: {v}')
                metadata.append((category,scope,source,', '.join(fields) or 'no selected characteristics recorded'))
        market=market_leads(db,version,material,now)
    lines=[f'Material discovery: {material} [{version}]. Local evidence only.',
           'Commodity metadata:']
    lines.extend(f'  {cat} | {scope} | {fields} | {source[:120]}' for cat,scope,source,fields in metadata[:10])
    if not metadata:lines.append('  No matching scoped commodity records.')
    lines.append(f'Blueprint relationships ({len(recipes)} recorded matches):')
    lines.extend(f'  {title} | {field} | {scope} | {source[:120]}' for title,field,scope,source in recipes[:20])
    if not recipes:lines.append('  No explicit recipe relationship found.')
    lines.append(f'Location resource relationships ({len(locations)} exact named matches):')
    lines.extend(f'  {title} | {source[:120]}' for title,source in locations[:20])
    lines.append(f'  {generic} locations have a general resource flag; this does not identify a deposit of {material}.')
    lines.append('Community market purchase leads (cache and source age ≤60 min):')
    lines.extend(market)
    lines.append('No current deposit, mining yield, salvage return, route, stock, access, or recipe unlock is guaranteed. Explicit stored relationships are not proof of live availability.')
    return '\n'.join(lines)
