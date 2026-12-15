"""Reviewed commodity and archival metadata indexes; preserve original rich records."""
import hashlib,json,re,time,urllib.request
from pathlib import Path
from urllib.parse import urlencode
from .core import NoRedirect, strict_small_json
from .delta import fingerprint,LIMIT

INDEXES={'commodities_index':('commodities',True,'uuid','name'),
         'galactapedia_index':('galactapedia',False,'id','title'),
         'comm_links_index':('comm-links',False,'id','title')}


def fetch_index(category,version='',*,opener=None,max_pages=200,pause=.25):
    if category not in INDEXES:raise ValueError('Choose a supported index category.')
    endpoint,versioned,id_key,name_key=INDEXES[category]
    if versioned and not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.\-]{0,79}',version):raise ValueError('Exact requested game version required.')
    if not versioned and version:raise ValueError('Archive indexes are not game-versioned; leave version blank.')
    opener=opener or urllib.request.build_opener(NoRedirect(),urllib.request.ProxyHandler({})); rows=[]; seen=set(); expected=None; transferred=0
    for page in range(1,max_pages+1):
        params={'page[number]':page,'page[size]':100}
        if versioned:params['version']=version
        url='https://api.star-citizen.wiki/api/'+endpoint
        req=urllib.request.Request(url+'?'+urlencode(params),headers={'Accept':'application/json','User-Agent':'SC-CoPilot/preview'})
        with opener.open(req,timeout=30) as response:raw=response.read(16*1024*1024+1)
        transferred+=len(raw)
        if len(raw)>16*1024*1024 or transferred>LIMIT:raise ValueError('Index collection size limit exceeded.')
        payload=strict_small_json(raw.decode("utf-8"), max_depth=64)
        if not isinstance(payload,dict) or not isinstance(payload.get('data'),list) or not isinstance(payload.get('meta'),dict):raise ValueError('Unexpected index schema.')
        m=payload['meta']; last,total=m.get('last_page'),m.get('total')
        if type(last) is not int or not 1<=last<=max_pages or type(total) is not int or total<=0 or m.get('current_page')!=page:raise ValueError('Invalid pagination; no index produced.')
        if expected is not None and expected!=(last,total):raise ValueError('Pagination changed during acquisition.')
        expected=(last,total)
        for record in payload['data']:
            if not isinstance(record,dict):raise ValueError('Invalid record.')
            ident=record.get(id_key); name=record.get(name_key)
            if not isinstance(ident,(int,str)) or isinstance(ident,bool) or not str(ident).strip() or str(ident) in seen or not isinstance(name,str) or not name.strip():raise ValueError('Missing or duplicate index identity.')
            actual=record.get('version') or record.get('game_version')
            if versioned and actual is not None and actual!=version:raise ValueError('Returned commodity version does not match request.')
            # Metadata only, never replace original lore bodies or claim a patch for archival data.
            row={k:record[k] for k in (id_key,name_key,'slug','key','channel','category','series','created_at','web_url','rsi_url','api_url','link','tier','kind','density_g_per_cc','instability','resistance') if k in record}
            row['provider']='Star Citizen Wiki API';row['api_url']=row.get('api_url') or url
            if versioned:
                row['requested_version']=version
                if actual:row['version']=actual
            rows.append(row);seen.add(str(ident))
        if page==last:
            if len(rows)!=total:raise ValueError('Index count mismatch.')
            return rows
        if pause:time.sleep(pause)
    raise ValueError('Index pagination limit reached.')


def export_index(kb,category,version,destination,*,opener=None):
    path=Path(destination)
    if path.exists():raise FileExistsError('Choose a new output filename.')
    with kb.connect() as db:
        db.execute('BEGIN')
        base=fingerprint(db,category)
        retained=[]; retained_size=0
        if category=='commodities_index':
            for body, in db.execute('SELECT body FROM records WHERE category=?',(category,)):
                row=json.loads(body)
                if row.get('requested_version')!=version:
                    retained_size+=len(body.encode('utf-8'))
                    if retained_size>LIMIT:raise ValueError('Retained index history exceeds size limit.')
                    retained.append(row)
    rows=fetch_index(category,version,opener=opener)
    raw=json.dumps({'format':'sc-copilot-category-delta-v1','categories':{category:{'base_sha256':base,'records':retained+rows}}},ensure_ascii=False).encode('utf-8')
    if len(raw)>LIMIT:raise ValueError('Index update too large.')
    with path.open('xb') as out:
        try:out.write(raw)
        except OSError:out.close();path.unlink(missing_ok=True);raise
    return f'{len(rows)} metadata entries in {category} ({len(retained)} retained from other requested versions); SHA-256 {hashlib.sha256(raw).hexdigest()}. Original rich data retained; no changes applied. Requested version is not an observed version when the provider omits it.'
