"""Explicit version-pinned vehicle refresh, exported for review; never auto-applies."""
import hashlib,json,re,urllib.request,time
from urllib.parse import urlencode
from pathlib import Path
from .core import NoRedirect, strict_small_json
from .delta import fingerprint,LIMIT
from .provider_retry import RetryBudget

BASE='https://api.star-citizen.wiki/api/vehicles'

def matches_version(row,version):
    """Reject contradictory version tags rather than silently preferring one."""
    tags=[row[key] for key in ('version','game_version') if key in row and row[key] is not None]
    return bool(tags) and all(isinstance(tag,str) and tag==version for tag in tags)


def fetch_vehicles(version,*,opener=None,max_pages=100,pause=0.1):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.\-]{0,79}',version):raise ValueError('Enter an exact Wiki game-version code.')
    opener=opener or urllib.request.build_opener(NoRedirect(),urllib.request.ProxyHandler({}))
    retry=RetryBudget()
    seen=set(); rows=[]; total_bytes=0; last=None; total=None
    for page in range(1,max_pages+1):
        params={'version':version,'page[number]':page,'page[size]':50,'include':'ports,hardpoints','sort':'name'}
        request=urllib.request.Request(BASE+'?'+urlencode(params),headers={'Accept':'application/json','User-Agent':'SC-CoPilot/preview'})
        raw=retry.read(opener,request,timeout=30,limit=16*1024*1024)
        total_bytes+=len(raw)
        if len(raw)>16*1024*1024 or total_bytes>LIMIT:raise ValueError('Wiki response size limit exceeded.')
        data=strict_small_json(raw.decode("utf-8"), max_depth=64)
        if not isinstance(data,dict) or not isinstance(data.get('data'),list) or not isinstance(data.get('meta'),dict):raise ValueError('Unexpected Wiki response.')
        meta=data['meta']; count=meta.get('last_page'); expected=meta.get('total')
        if type(count) is not int or not 1<=count<=max_pages or type(expected) is not int or expected<=0 or type(meta.get('current_page')) is not int or meta.get('current_page')!=page:raise ValueError('Invalid or incomplete pagination metadata.')
        if last is not None and (last!=count or total!=expected):raise ValueError('Pagination changed during collection.')
        last,total=count,expected
        for row in data['data']:
            if not isinstance(row,dict) or not isinstance(row.get('uuid'),str) or not row['uuid'] or row['uuid'].casefold() in seen or not isinstance(row.get('name'),str) or not row['name'] or row.get('version')!=version or not matches_version(row,version) or not isinstance(row.get('ports'),list):raise ValueError('Duplicate, incomplete, or mismatched version vehicle record.')
            rows.append(row);seen.add(row['uuid'].casefold())
        if len(rows)>total or not data['data']:raise ValueError('Empty page or excess records; no complete collection.')
        if page==last:
            if len(rows)!=total:raise ValueError('Vehicle count does not match API total.')
            return rows
        if pause:time.sleep(pause)
    raise ValueError('Incomplete vehicle collection; no package generated.')


def export_vehicle_delta(kb,version,destination,*,opener=None):
    from .reconciliation import export
    result=export(kb,['ships'],version,destination,fetcher=lambda category,patch:fetch_vehicles(patch,opener=opener))
    return 'VEHICLES ONLY; No knowledge changed. '+result


ITEM_GROUPS=('weapons','weapon-attachments','clothes','armor','food','medical','mining-modifiers','fps-items','vehicle-weapons','vehicle-items','vehicle-flair-items','vehicle-components')

# Item types the Wiki lists under none of the groups above (checked 2026-12-21): salvage heads (/salvage needs them),
# ship modules, life support generators, ground vehicle missile launchers and removable chips. Fetched by exact type.
UNGROUPED_ITEMS=('items_SalvageHead','items_Module','items_LifeSupportGenerator','items_GroundVehicleMissileLauncher','items_RemovableChip')

# The provider paginates with OFFSET over non-unique sort keys, so rows that tie
# at a page boundary can be returned twice while a neighbour is skipped. Each
# pass uses a different provider-supported order; the union of passes is
# accepted only once it reaches the provider's declared total.
PASS_SORTS={'locations':('name','-name','type_name','-type_name','size','-size','child_count','-child_count'),
            'missions':('title','-title','mission_giver','-mission_giver','rank_index','-rank_index','reward_max','-reward_max'),
            'items':('class_name','-class_name','name','-name')}


def fetch_category(category,version,*,opener=None,max_pages=200,pause=0.1,item_group=None,max_passes=8):
    """Strict versioned indexes only, fail closed on missing version/identity or an incomplete union."""
    if category=='ships':return fetch_vehicles(version,opener=opener,max_pages=max_pages,pause=pause)
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.\-]{0,79}',version):raise ValueError('Enter an exact Wiki game-version code.')
    params={'version':version,'page[size]':50};kind=None
    if category in ('locations','missions'):
        endpoint=category;params['page[size]']=100
        if category=='missions':params['filter[grouped]']='false'
    elif category=='items_group' and item_group in ITEM_GROUPS:
        endpoint='items';params['filter[category]']=item_group;params['include']='shops';params['page[size]']=100
    elif re.fullmatch(r'items_[A-Za-z0-9_]{1,80}',category):
        endpoint='items';kind=category[6:];params['filter[type]']=kind;params['include']='shops';params['page[size]']=100
    else:raise ValueError('Supported: ships, locations, missions or exact items_TYPE category.')
    if type(max_passes) is not int or not 1<=max_passes<=8:raise ValueError('Invalid pass limit.')
    opener=opener or urllib.request.build_opener(NoRedirect(),urllib.request.ProxyHandler({}))
    retry=RetryBudget();rows={};declared=None;size=0;requests=0
    for sort in PASS_SORTS[endpoint][:max_passes]:
        last=total=None
        for page in range(1,max_pages+1):
            if requests and pause:time.sleep(pause)
            requests+=1
            query={**params,'sort':sort,'page[number]':page}
            req=urllib.request.Request('https://api.star-citizen.wiki/api/'+endpoint+'?'+urlencode(query),headers={'Accept':'application/json','User-Agent':'SC-CoPilot/preview'})
            raw=retry.read(opener,req,timeout=30,limit=16*1024*1024)
            size+=len(raw)
            if len(raw)>16*1024*1024 or size>4*LIMIT:raise ValueError('Wiki response exceeds size limit.')
            data=strict_small_json(raw.decode("utf-8"), max_depth=64)
            if not isinstance(data,dict) or not isinstance(data.get('data'),list) or not isinstance(data.get('meta'),dict):raise ValueError('Unexpected response.')
            meta=data['meta'];pages,count=meta.get('last_page'),meta.get('total')
            if type(pages) is not int or not 1<=pages<=max_pages or type(count) is not int or count<=0 or type(meta.get('current_page')) is not int or meta.get('current_page')!=page:raise ValueError('Empty or invalid pagination; no destructive update generated.')
            if last is not None and (pages,count)!=(last,total):raise ValueError('Pagination changed during retrieval.')
            if declared is not None and count!=declared:raise ValueError('Provider total changed between passes.')
            last,total=pages,count
            if not data['data']:raise ValueError('Empty page or excess records; no complete collection.')
            for row in data['data']:
                if not isinstance(row,dict):raise ValueError('Invalid record.')
                uid=row.get('uuid');name=row.get('name') or row.get('title')
                if not isinstance(uid,str) or not uid or not isinstance(name,str) or not name or not matches_version(row,version) or (kind and row.get('type')!=kind):raise ValueError('Duplicate, incomplete, incorrect category or version mismatch.')
                key=uid.casefold();previous=rows.get(key)
                # A boundary repeat must be the same record; conflicting content is never merged.
                if previous is not None and previous!=row:raise ValueError('Duplicate, incomplete, incorrect category or version mismatch.')
                rows[key]=row
            if len(rows)>total:raise ValueError('Empty page or excess records; no complete collection.')
            if page==last:break
        else:raise ValueError('Page limit exceeded.')
        declared=total
        if len(rows)==total:return list(rows.values())
    raise ValueError(f'Incomplete collection after {max_passes} ordered passes ({len(rows)}/{declared}); no update generated.')


def export_categories_delta(kb,categories,version,destination,*,opener=None):
    from .reconciliation import export
    result=export(kb,categories,version,destination,fetcher=lambda category,patch:fetch_category(category,patch,opener=opener))
    return 'No knowledge changed. '+result


def discover_default_version(*,opener=None):
    """Provider default, not necessarily the player's live game build."""
    opener=opener or urllib.request.build_opener(NoRedirect(),urllib.request.ProxyHandler({}))
    req=urllib.request.Request('https://api.star-citizen.wiki/api/game-versions?'+urlencode({'filter[is_default]':1,'page[size]':10}),headers={'Accept':'application/json','User-Agent':'SC-CoPilot/preview'})
    raw=RetryBudget().read(opener,req,timeout=15,limit=1024*1024)
    if len(raw)>1024*1024:raise ValueError('Version response exceeds limit.')
    data=strict_small_json(raw.decode("utf-8"), max_depth=64)
    if not isinstance(data,dict) or not isinstance(data.get('data'),list) or not isinstance(data.get('meta'),dict) or data['meta'].get('total')!=1 or len(data['data'])!=1:raise ValueError('Expected one provider default version.')
    row=data['data'][0]
    if not isinstance(row,dict) or row.get('is_default') is not True or not isinstance(row.get('code'),str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.\-]{0,79}',row['code']):raise ValueError('Invalid default version metadata.')
    return row['code']
