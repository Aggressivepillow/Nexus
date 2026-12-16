"""Exact-patch location and amenity lookup; no inferred routes or live access."""
import json
from .exploration import label,patch
from .wiki_refresh import matches_version

MAX_ROWS=20000
def text(value):
    return value.strip() if isinstance(value,str) and len(value)<=200 and value.strip() and not any(ord(c)<32 for c in value) else ''
def name(value):
    if isinstance(value,dict):return text(value.get('display_name')) or text(value.get('name'))
    return text(value)
def amenities(row):
    raw=row.get('amenities')
    if not isinstance(raw,list):return ()
    return tuple(sorted({v for item in raw[:200] if (v:=name(item))},key=str.casefold))
def records(kb,version):
    version=patch(version)
    from .exact_index import exact_filter
    extra,params=exact_filter('locations')
    with kb.connect() as db:
        rows=db.execute("SELECT name,body,source FROM records WHERE category='locations' AND version=?"+extra+" ORDER BY name,rowid LIMIT ?",(version,*params,MAX_ROWS+1)).fetchall()
    if len(rows)>MAX_ROWS:raise ValueError('Location snapshot exceeds review limit.')
    result=[]
    for title,body,source in rows:
        row=json.loads(body)
        if isinstance(row,dict) and matches_version(row,version):
            result.append((title,row,source))
    return result

def lookup(kb,version,location):
    version=patch(version);location=label(location)
    rows=[r for r in records(kb,version) if r[0].casefold()==location.casefold()]
    if len(rows)!=1:return 'Location absent or ambiguous in the exact tagged snapshot; no fallback.'
    title,row,source=rows[0]
    lines=[f'{title} [{version}] | source: {source[:180]}']
    for field in ('system','parent','type_name','type_classification','jurisdiction','affiliation','respawn_location_type'):
        lines.append(field.replace('_',' ').title()+': '+(name(row.get(field)) or 'unknown'))
    lines.append('Recorded amenities: '+(', '.join(amenities(row)) or 'none recorded or unknown'))
    for field in ('has_resources','block_travel','is_scannable'):
        value=row.get(field)
        lines.append(field.replace('_',' ').title()+': '+('yes' if value is True else 'no' if value is False else 'unknown'))
    lines.append('Exact stored patch, not verified player build. Amenities are snapshot metadata, not live access, inventory or operational status.')
    return '\n'.join(lines)

def find(kb,version,amenity,system=''):
    version=patch(version);amenity=label(amenity);system=label(system) if system else ''
    rows=records(kb,version)
    matches=[]
    available=set()
    for title,row,source in rows:
        sys=name(row.get('system'))
        if system and sys.casefold()!=system.casefold():continue
        tags=amenities(row)
        available.update(tags)
        if any(tag.casefold()==amenity.casefold() for tag in tags):
            matches.append((title,sys,name(row.get('parent')),source))
    lines=[f'{len(matches)} exact recorded amenity matches for {amenity} [{version}]'+(f' in {system}' if system else '')+'.']
    for title,sys,parent,source in matches[:40]:
        lines.append(f'{title} | system: {sys or "unknown"} | parent: {parent or "unknown"} | source: {source[:120]}')
    if not matches:lines.append('No exact match. Recorded amenity labels: '+(', '.join(sorted(available,key=str.casefold)[:40]) or 'none available')+'.')
    if len(matches)>40:lines.append('Additional results omitted; narrow by exact system.')
    lines.append('No distance ranking, current service availability, landing eligibility, fuel type or reachable route inferred.')
    return '\n'.join(lines)
