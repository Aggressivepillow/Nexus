"""Local coverage and freshness, never a claim of provider or live-game completeness."""
import json
import math
import time
from datetime import datetime,timezone
from .community_cache import TTL,CACHE_LIMIT

def exists(db,name):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(name,)).fetchone())

def timestamp(value,now):
    return type(value) in (int,float) and math.isfinite(value) and 0<value<=now

def age(value,now):
    return f'{(now-value)/60:.1f} min' if timestamp(value,now) else 'Unknown / invalid'

def knowledge(db):
    headers=('Category','Stored rows','Version tags','Unknown version','Latest retained update (UTC)','Scope')
    counts=db.execute("""SELECT category,count(*),count(DISTINCT CASE WHEN lower(trim(version)) NOT IN ('','unknown') THEN version END),
        sum(CASE WHEN version IS NULL OR lower(trim(version)) IN ('','unknown') THEN 1 ELSE 0 END)
        FROM records GROUP BY category ORDER BY category LIMIT 1000""").fetchall()
    updated={}
    if exists(db,'knowledge_undo') and exists(db,'knowledge_updates'):
        # This is retained application history, not a provider observation timestamp.
        updated=dict(db.execute("""SELECT u.category,max(k.stamp) FROM knowledge_undo u
            JOIN knowledge_updates k ON k.id=u.batch WHERE k.state='applied' GROUP BY u.category"""))
    now=time.time(); rows=[]
    for category,total,versions,unknown in counts:
        stamp=updated.get(category)
        try:when=datetime.fromtimestamp(stamp,timezone.utc).isoformat(timespec='minutes') if timestamp(stamp,now) else 'Not recorded'
        except (ValueError,OverflowError,OSError):when='Not recorded'
        scope='Unversioned archive' if unknown==total else 'Mixed / historical tags' if unknown or versions>1 else 'Single recorded version'
        rows.append((category,total,versions,unknown,when,scope))
    return headers,rows

def market(db,now=None):
    now=time.time() if now is None else now
    headers=('Commodity','Retrieval age','Cache eligibility','Reports','Recorded patches','Newest source age','Unknown / future source times')
    if not exists(db,'market_cache'):return headers,[]
    rows=[]
    for name,fetched,body in db.execute('SELECT commodity,fetched,body FROM market_cache ORDER BY commodity LIMIT ?',(CACHE_LIMIT,)):
        try:data=json.loads(body)
        except (ValueError,TypeError):data=None
        if not isinstance(data,list) or len(data)>500:
            rows.append((name,age(fetched,now),'Invalid data',0,'Unknown','Unknown',0));continue
        stamps=[];patches=set();invalid=0
        for r in data:
            if not isinstance(r,dict):invalid+=1;continue
            patch=r.get('game_version')
            if isinstance(patch,str) and patch.strip() and patch.casefold()!='unknown':patches.add(patch)
            stamp=r.get('date_modified')
            if timestamp(stamp,now):stamps.append(stamp)
            else:invalid+=1
        state='Within retrieval TTL' if timestamp(fetched,now) and now-fetched<=TTL else 'Expired / invalid'
        rows.append((name,age(fetched,now),state,len(data),', '.join(sorted(patches)) or 'Unknown',age(max(stamps),now) if stamps else 'Unknown',invalid))
    return headers,rows
