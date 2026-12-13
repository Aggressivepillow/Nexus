"""Explicit version-pinned vehicle refresh, exported for review; never auto-applies."""
import hashlib,json,re,urllib.request,time
from urllib.parse import urlencode
from pathlib import Path
from .core import NoRedirect
from .delta import fingerprint,LIMIT

BASE='https://api.star-citizen.wiki/api/vehicles'

def fetch_vehicles(version,*,opener=None,max_pages=100,pause=0.25):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.\-]{0,79}',version):raise ValueError('Enter an exact Wiki game-version code.')
    opener=opener or urllib.request.build_opener(NoRedirect())
    seen=set(); rows=[]; total_bytes=0; last=None; total=None
    for page in range(1,max_pages+1):
        params={'version':version,'page[number]':page,'page[size]':50,'include':'ports,hardpoints','sort':'name'}
        request=urllib.request.Request(BASE+'?'+urlencode(params),headers={'Accept':'application/json','User-Agent':'SC-CoPilot/preview'})
        with opener.open(request,timeout=30) as response: raw=response.read(16*1024*1024+1)
        total_bytes+=len(raw)
        if len(raw)>16*1024*1024 or total_bytes>LIMIT:raise ValueError('Wiki response size limit exceeded.')
        data=json.loads(raw)
        if not isinstance(data,dict) or not isinstance(data.get('data'),list) or not isinstance(data.get('meta'),dict):raise ValueError('Unexpected Wiki response.')
        meta=data['meta']; count=meta.get('last_page'); expected=meta.get('total')
        if type(count) is not int or not 1<=count<=max_pages or type(expected) is not int or expected<=0 or meta.get('current_page')!=page:raise ValueError('Invalid or incomplete pagination metadata.')
        if last is not None and (last!=count or total!=expected):raise ValueError('Pagination changed during collection.')
        last,total=count,expected
        for row in data['data']:
            if not isinstance(row,dict) or not isinstance(row.get('uuid'),str) or not row['uuid'] or row['uuid'] in seen or not isinstance(row.get('name'),str) or not row['name'] or row.get('version')!=version or not isinstance(row.get('ports'),list):raise ValueError('Duplicate, incomplete, or mismatched version vehicle record.')
            rows.append(row);seen.add(row['uuid'])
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
