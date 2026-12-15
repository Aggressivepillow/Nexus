"""Explicit version-pinned vehicle refresh, exported for review; never auto-applies."""
import hashlib,json,re,urllib.request,time
from urllib.parse import urlencode
from pathlib import Path
from .core import NoRedirect, strict_small_json
from .delta import fingerprint,LIMIT

BASE='https://api.star-citizen.wiki/api/vehicles'

def matches_version(row,version):
    """Reject contradictory version tags rather than silently preferring one."""
    tags=[row[key] for key in ('version','game_version') if key in row and row[key] is not None]
    return bool(tags) and all(isinstance(tag,str) and tag==version for tag in tags)


def fetch_vehicles(version,*,opener=None,max_pages=100,pause=0.25):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.\-]{0,79}',version):raise ValueError('Enter an exact Wiki game-version code.')
    opener=opener or urllib.request.build_opener(NoRedirect(),urllib.request.ProxyHandler({}))
    seen=set(); rows=[]; total_bytes=0; last=None; total=None
    for page in range(1,max_pages+1):
        params={'version':version,'page[number]':page,'page[size]':50,'include':'ports,hardpoints','sort':'name'}
        request=urllib.request.Request(BASE+'?'+urlencode(params),headers={'Accept':'application/json','User-Agent':'SC-CoPilot/preview'})
        with opener.open(request,timeout=30) as response: raw=response.read(16*1024*1024+1)
        total_bytes+=len(raw)
        if len(raw)>16*1024*1024 or total_bytes>LIMIT:raise ValueError('Wiki response size limit exceeded.')
        data=strict_small_json(raw.decode("utf-8"), max_depth=64)
        if not isinstance(data,dict) or not isinstance(data.get('data'),list) or not isinstance(data.get('meta'),dict):raise ValueError('Unexpected Wiki response.')
        meta=data['meta']; count=meta.get('last_page'); expected=meta.get('total')
        if type(count) is not int or not 1<=count<=max_pages or type(expected) is not int or expected<=0 or type(meta.get('current_page')) is not int or meta.get('current_page')!=page:raise ValueError('Invalid or incomplete pagination metadata.')
        if last is not None and (last!=count or total!=expected):raise ValueError('Pagination changed during collection.')
        last,total=count,expected
        for row in data['data']:
            if not isinstance(row,dict) or not isinstance(row.get('uuid'),str) or not row['uuid'] or row['uuid'] in seen or not isinstance(row.get('name'),str) or not row['name'] or row.get('version')!=version or not matches_version(row,version) or not isinstance(row.get('ports'),list):raise ValueError('Duplicate, incomplete, or mismatched version vehicle record.')
            rows.append(row);seen.add(row['uuid'])
        if len(rows)>total or not data['data']:raise ValueError('Empty page or excess records; no complete collection.')
        if page==last:
            if len(rows)!=total:raise ValueError('Vehicle count does not match API total.')
            return rows
        if pause:time.sleep(pause)
    raise ValueError('Incomplete vehicle collection; no package generated.')


def export_vehicle_delta(kb,version,destination,*,opener=None):
    destination=Path(destination)
    if destination.exists():raise FileExistsError('Select a new output filename.')
    with kb.connect() as db: baseline=fingerprint(db,'ships')
    rows=fetch_vehicles(version,opener=opener)
    payload={'format':'sc-copilot-category-delta-v1','categories':{'ships':{'base_sha256':baseline,'records':rows}}}
    raw=json.dumps(payload,ensure_ascii=False).encode('utf-8')
    if len(raw)>LIMIT:raise ValueError('Generated delta exceeds size limit.')
    # Exclusive creation; remove incomplete output on write failure.
    with destination.open('xb') as output:
        try:output.write(raw)
        except OSError:
            output.close();destination.unlink(missing_ok=True);raise
    return f'VEHICLES ONLY: {len(rows)} rows for {version}. Review the package before applying; component categories may remain on older patches. SHA-256: {hashlib.sha256(raw).hexdigest()}. No knowledge changed.'


def fetch_category(category,version,*,opener=None,max_pages=200,pause=0.25):
    """Strict versioned indexes only, fail closed on missing version/identity."""
    if category=='ships':return fetch_vehicles(version,opener=opener,max_pages=max_pages,pause=pause)
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.\-]{0,79}',version):raise ValueError('Enter an exact Wiki game-version code.')
    params={'version':version,'page[size]':50};kind=None
    if category in ('locations','missions'):
        endpoint=category
        if category=='missions':params['filter[grouped]']='false'
    elif re.fullmatch(r'items_[A-Za-z0-9_]{1,80}',category):
        endpoint='items';kind=category[6:];params['filter[type]']=kind
    else:raise ValueError('Supported: ships, locations, missions or exact items_TYPE category.')
    opener=opener or urllib.request.build_opener(NoRedirect(),urllib.request.ProxyHandler({}));rows=[];seen=set();last=total=None;size=0
    for page in range(1,max_pages+1):
        params['page[number]']=page
        req=urllib.request.Request('https://api.star-citizen.wiki/api/'+endpoint+'?'+urlencode(params),headers={'Accept':'application/json','User-Agent':'SC-CoPilot/preview'})
        with opener.open(req,timeout=30) as response:raw=response.read(16*1024*1024+1)
        size+=len(raw)
        if len(raw)>16*1024*1024 or size>LIMIT:raise ValueError('Wiki response exceeds size limit.')
        data=strict_small_json(raw.decode("utf-8"), max_depth=64)
        if not isinstance(data,dict) or not isinstance(data.get('data'),list) or not isinstance(data.get('meta'),dict):raise ValueError('Unexpected response.')
        meta=data['meta'];pages,count=meta.get('last_page'),meta.get('total')
        if type(pages) is not int or not 1<=pages<=max_pages or type(count) is not int or count<=0 or type(meta.get('current_page')) is not int or meta.get('current_page')!=page:raise ValueError('Empty or invalid pagination; no destructive update generated.')
        if last is not None and (pages,count)!=(last,total):raise ValueError('Pagination changed during retrieval.')
        last,total=pages,count
        for row in data['data']:
            if not isinstance(row,dict):raise ValueError('Invalid record.')
            uid=row.get('uuid');name=row.get('name') or row.get('title')
            if not isinstance(uid,str) or not uid or uid in seen or not isinstance(name,str) or not name or not matches_version(row,version) or (kind and row.get('type')!=kind):raise ValueError('Duplicate, incomplete, incorrect category or version mismatch.')
            rows.append(row);seen.add(uid)
        if len(rows)>total or not data['data']:raise ValueError('Empty page or excess records; no complete collection.')
        if page==last:
            if len(rows)!=total:raise ValueError('Count mismatch.')
            return rows
        if pause:time.sleep(pause)
    raise ValueError('Page limit exceeded.')


def export_categories_delta(kb,categories,version,destination,*,opener=None):
    categories=list(dict.fromkeys(categories))
    if not 1<=len(categories)<=10:raise ValueError('Choose 1–10 categories per reviewed update.')
    destination=Path(destination)
    if destination.exists():raise FileExistsError('Select a new filename.')
    with kb.connect() as db:baselines={c:fingerprint(db,c) for c in categories}
    changes={};total=0;size=0
    for category in categories:
        rows=fetch_category(category,version,opener=opener)
        size+=len(json.dumps(rows,ensure_ascii=False).encode('utf-8'))
        if size>LIMIT:raise ValueError('Generated package exceeds size limit.')
        changes[category]={'base_sha256':baselines[category],'records':rows};total+=len(rows)
    raw=json.dumps({'format':'sc-copilot-category-delta-v1','categories':changes},ensure_ascii=False).encode('utf-8')
    if len(raw)>LIMIT:raise ValueError('Generated package exceeds size limit.')
    with destination.open('xb') as output:
        try:output.write(raw)
        except OSError:
            output.close();destination.unlink(missing_ok=True);raise
    return f'Exported {total} records across {len(changes)} selected categories, version {version}. SHA-256: {hashlib.sha256(raw).hexdigest()}. No knowledge changed; other categories remain unchanged.'


def discover_default_version(*,opener=None):
    """Provider default, not necessarily the player's live game build."""
    opener=opener or urllib.request.build_opener(NoRedirect(),urllib.request.ProxyHandler({}))
    req=urllib.request.Request('https://api.star-citizen.wiki/api/game-versions?'+urlencode({'filter[is_default]':1,'page[size]':10}),headers={'Accept':'application/json','User-Agent':'SC-CoPilot/preview'})
    with opener.open(req,timeout=15) as response:raw=response.read(1024*1024+1)
    if len(raw)>1024*1024:raise ValueError('Version response exceeds limit.')
    data=strict_small_json(raw.decode("utf-8"), max_depth=64)
    if not isinstance(data,dict) or not isinstance(data.get('data'),list) or not isinstance(data.get('meta'),dict) or data['meta'].get('total')!=1 or len(data['data'])!=1:raise ValueError('Expected one provider default version.')
    row=data['data'][0]
    if not isinstance(row,dict) or row.get('is_default') is not True or not isinstance(row.get('code'),str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.\-]{0,79}',row['code']):raise ValueError('Invalid default version metadata.')
    return row['code']
