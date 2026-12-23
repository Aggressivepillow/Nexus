"""Reviewed commodity and archival metadata indexes; preserve original rich records."""
import hashlib,json,re,time,urllib.request
from pathlib import Path
from urllib.parse import urlencode
from .core import NoRedirect, strict_small_json
from .delta import fingerprint,LIMIT
from .provider_retry import RetryBudget

INDEXES={'commodities_index':('commodities',True,'uuid','name'),
         'blueprints_index':('blueprints',True,'uuid','name'),
         'galactapedia_index':('galactapedia',False,'id','title'),
         'comm_links_index':('comm-links',False,'id','title')}


def fetch_index(category,version='',*,opener=None,max_pages=200,pause=.1):
    if category not in INDEXES:raise ValueError('Choose a supported index category.')
    endpoint,versioned,id_key,name_key=INDEXES[category]
    if versioned and not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.\-]{0,79}',version):raise ValueError('Exact requested game version required.')
    if not versioned and version:raise ValueError('Archive indexes are not game-versioned; leave version blank.')
    opener=opener or urllib.request.build_opener(NoRedirect(),urllib.request.ProxyHandler({})); rows=[]; seen=set(); expected=None; transferred=0; nameless=0
    retry=RetryBudget()
    for page in range(1,max_pages+1):
        params={'page[number]':page,'page[size]':100}
        if versioned:params['version']=version
        # The list carries every full article text; in all languages (about 120 MB on 2026-12-23) it passes LIMIT.
        if category=='comm_links_index':params['locale']='en'
        url='https://api.star-citizen.wiki/api/'+endpoint
        req=urllib.request.Request(url+'?'+urlencode(params),headers={'Accept':'application/json','User-Agent':'SC-CoPilot/preview'})
        raw=retry.read(opener,req,timeout=30,limit=16*1024*1024)
        transferred+=len(raw)
        if len(raw)>16*1024*1024 or transferred>LIMIT:raise ValueError('Index collection size limit exceeded.')
        payload=strict_small_json(raw.decode("utf-8"), max_depth=64)
        if not isinstance(payload,dict) or not isinstance(payload.get('data'),list) or not isinstance(payload.get('meta'),dict):raise ValueError('Unexpected index schema.')
        m=payload['meta']; last,total=m.get('last_page'),m.get('total')
        if type(last) is not int or not 1<=last<=max_pages or type(total) is not int or total<=0 or type(m.get('current_page')) is not int or m.get('current_page')!=page:raise ValueError('Invalid pagination; no index produced.')
        if expected is not None and expected!=(last,total):raise ValueError('Pagination changed during acquisition.')
        expected=(last,total)
        if not payload['data']:raise ValueError('Empty index page; incomplete collection.')
        for record in payload['data']:
            if not isinstance(record,dict):raise ValueError('Invalid record.')
            if category=='blueprints_index':
                from .blueprint_knowledge import normalize
                record=normalize(record)
            ident=record.get(id_key); name=record.get(name_key)
            if not isinstance(ident,(int,str)) or isinstance(ident,bool) or not str(ident).strip() or str(ident) in seen:raise ValueError('Missing or duplicate index identity.')
            if category=='commodities_index' and name=='':
                # Unfinished game entries (EvidenceBox, VIPCryopod, Vlk_Limpet in 4.10.3) have an empty name: nothing to look up.
                seen.add(str(ident));nameless+=1
                continue
            if not isinstance(name,str) or not name.strip():raise ValueError('Missing or duplicate index identity.')
            tags=[record[k] for k in ('version','game_version') if k in record and record[k] is not None]
            if versioned and any(t!=version for t in tags):raise ValueError('Returned record version does not match request.')
            actual=tags[0] if tags else None
            # Metadata only, never replace original lore bodies or claim a patch for archival data.
            row={k:record[k] for k in (id_key,name_key,'slug','key','channel','category','series','created_at','web_url','rsi_url','api_url','link','tier','kind','density_g_per_cc','instability','resistance') if k in record}
            if category=='blueprints_index':
                row.update({k:record[k] for k in ('output','ingredients','dismantle_returns','craft_time_seconds','missions','unlocking_missions','tiers','is_default','is_available_by_default','unlocking_missions_count') if k in record})
            row['provider']='Star Citizen Wiki API';row['api_url']=row.get('api_url') or url
            if versioned:
                row['requested_version']=version
                if actual:row['version']=actual
            rows.append(row);seen.add(str(ident))
        if len(rows)+nameless>total:raise ValueError('Index count mismatch.')
        if page==last:
            if len(rows)+nameless!=total:raise ValueError('Index count mismatch.')
            if not rows:raise ValueError('No named index entries; no index produced.')
            return rows
        if pause:time.sleep(pause)
    raise ValueError('Index pagination limit reached.')


def merge_index(category,existing,incoming,version):
    if category not in INDEXES:raise ValueError('Choose a supported index category.')
    _,versioned,key,_=INDEXES[category]
    def identity(row):
        if not isinstance(row,dict):raise ValueError('Invalid index record.')
        ident=row.get(key);scope=row.get('requested_version','') if versioned else ''
        if type(ident) not in (int,str) or not str(ident).strip() or not isinstance(scope,str):raise ValueError('Invalid index identity.')
        return str(ident),scope
    merged={};seen=set()
    for row in existing:
        k=identity(row)
        if k in merged:raise ValueError('Conflicting local index identities; audit first.')
        merged[k]=row
    retained=0
    for row in incoming:
        k=identity(row)
        if k in seen:raise ValueError('Duplicate provider index identity.')
        seen.add(k)
        old=merged.get(k,{})
        updated={**old,**row}
        if category=='blueprints_index':
            # A missing relationship on a new observation is not evidence that
            # the old recipe is still valid. Keep historical scopes and undo
            # records, but withhold absent recipe fields from the active record.
            for field in ('output','ingredients','dismantle_returns','craft_time_seconds','missions','unlocking_missions','tiers','is_default','is_available_by_default','unlocking_missions_count'):
                if field in old and field not in row:updated[field]=None
        # Preserve historical version evidence, never call an untagged new observation confirmed.
        if versioned and 'version' not in row:
            updated.pop('version',None)
            updated.pop('game_version',None)
        merged[k]=updated
    retained=sum(k not in seen for k in merged)
    return list(merged.values()),retained

def export_index(kb,category,version,destination,*,opener=None,unlocks=True):
    if category not in INDEXES:raise ValueError('Choose a supported index category.')
    path=Path(destination)
    if path.exists():raise FileExistsError('Choose a new output filename.')
    with kb.connect() as db:
        db.execute('BEGIN')
        base=fingerprint(db,category)
        existing=[];size=0
        for body, in db.execute('SELECT body FROM records WHERE category=? ORDER BY rowid',(category,)):
            size+=len(body.encode('utf-8'))
            if size>LIMIT:raise ValueError('Retained index exceeds size limit.')
            existing.append(json.loads(body))
    rows=fetch_index(category,version,opener=opener)
    note=''
    if category=='blueprints_index' and unlocks:   # Which missions unlock each blueprint: one Wiki page per blueprint.
        from .blueprint_unlocks import attach
        note=' '+attach(rows,version,existing,opener=opener)
    merged,retained=merge_index(category,existing,rows,version)
    if merged==existing:return 'No index differences; no proposal written. Original rich data retained.'+note
    raw=json.dumps({'format':'sc-copilot-category-delta-v1','categories':{category:{'base_sha256':base,'records':merged}}},ensure_ascii=False,allow_nan=False).encode('utf-8')
    if len(raw)>LIMIT:raise ValueError('Index update too large.')
    with path.open('xb') as out:
        try:out.write(raw)
        except OSError:out.close();path.unlink(missing_ok=True);raise
    return f'{len(rows)} metadata entries in {category} ({retained} absent or other-scope entries retained); SHA-256 {hashlib.sha256(raw).hexdigest()}. Original rich data retained; no changes applied. Requested version is not an observed version when the provider omits it.'+note
