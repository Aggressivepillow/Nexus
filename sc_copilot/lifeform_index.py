"""Community creature/character index, not a live spawn or game-patch database."""
import hashlib
import json
import time
import urllib.request
from pathlib import Path
from urllib.parse import quote, urlencode
from .core import NoRedirect,strict_small_json
from .delta import fingerprint,LIMIT
from .lifeform_profiles import enrich
from .provider_retry import RetryBudget

BASE='https://starcitizen.tools/'
API=BASE+'api.php'
ROOTS={'creatures':('Fauna',),'npcs':('Characters','Mission Givers')}
# Explicitly reviewed character subcategories, never an unrestricted recursive crawl.
EXTRA_ROOTS={'creatures':(), 'npcs':('Human Characters','Tevarin Characters','Vanduul Characters',"Xi'an Characters",'Living Characters','Deceased Characters','Outlaw Faction Characters','UEE Faction Characters')}
# Our stored labels stay as above. The Wiki renamed these categories (Mission givers on 2026-12-22); titles are
# case-sensitive after the first letter and an unknown title answers with an empty list, not an error.
WIKI_TITLES={label:label[0]+label[1:].replace(' Givers',' givers').replace(' Faction',' faction').replace(' Characters',' characters')
             for label in ROOTS['npcs']+EXTRA_ROOTS['npcs']}
# Without its main category an update is refused. The others only add labels, so a missing one must not block it.
REQUIRED={'creatures':'Fauna','npcs':'Characters'}
PROVIDER='Star Citizen Wiki (MediaWiki)'
MAX_ROWS=3000
SEED={
    'creatures':('Aloprat','Banded Fessle','Boreal Stalker','Cave Kopion','Chestnut Beetle','Duck','Flo-Pet','Kopion',"Ma'xy.un",'Marok','Menarik','Midas Fish','Oshi',"Phare's Ape",'Quasi Grazer','Ranta','Ribbon Fish','Stormwal','Thorshu Grey','Tokyai','Tundra kopion','Valakkar','Vindel','Xiphopod','Yormandi'),
    'npcs':('Clovus Darneely','Constantine Hurston','Devin Bautista','Eddie Parr','Lisa Gibbs','Luca Brunt','Miles Eckhart','Recco Battaglia','Rowena Dulli','Ruto','Tecia Pacheco','Tessa Bannister','Vaughn','Wallace Klim','Wikelo')
}


def entry(category,title,memberships,*,pageid=None,description='',revision=None):
    if category not in ROOTS or not isinstance(title,str) or not title.strip() or len(title)>200 or any(ord(c)<32 for c in title):
        raise ValueError('Invalid creature or character title.')
    if not memberships or not set(memberships)<=set(ROOTS[category]+EXTRA_ROOTS[category]):raise ValueError('Invalid source membership.')
    row={'name':title,'provider':PROVIDER,'web_url':BASE+quote(title.replace(' ','_'),safe=''),
         'wiki_categories':sorted(memberships),'availability':'unknown; archive listing, not confirmed in current game',
         'classification':'fauna archive' if category=='creatures' else 'character archive',
         'description':description,'license_note':'Wiki content: attribution/share-alike where applicable; underlying game assets may have separate rights.'}
    if pageid is not None:row['pageid']=pageid
    if revision is not None:row['wiki_revision']=revision
    return enrich(category,row)


def starter(category):
    membership='Fauna' if category=='creatures' else 'Mission Givers'
    if category not in SEED:raise ValueError('Choose creatures or npcs.')
    return [entry(category,name,[membership]) for name in SEED[category]]


def fetch(category,*,opener=None,pause=.3,max_requests=80,expanded=True):
    if category not in ROOTS:raise ValueError('Choose creatures or npcs.')
    if type(max_requests) is not int or not 1<=max_requests<=100:raise ValueError('Invalid request limit.')
    opener=opener or urllib.request.build_opener(NoRedirect(),urllib.request.ProxyHandler({}));requests=0;transferred=0
    rows={};retry=RetryBudget()
    def get(params):
        nonlocal requests,transferred
        if requests>=max_requests:raise ValueError('Wiki request limit exceeded; no update exported.')
        if requests and pause:time.sleep(pause)
        requests+=1
        req=urllib.request.Request(API+'?'+urlencode({'action':'query','format':'json','formatversion':2,**params}),
                                   headers={'Accept':'application/json','User-Agent':'SC-CoPilot/preview (personal read-only wiki index)'})
        raw=retry.read(opener,req,timeout=20,limit=2*1024*1024)
        transferred+=len(raw)
        if len(raw)>2*1024*1024 or transferred>LIMIT:raise ValueError('Wiki response size exceeded.')
        data=strict_small_json(raw.decode('utf-8'),max_depth=32)
        if not isinstance(data,dict) or 'error' in data or 'warnings' in data:raise ValueError('Unexpected Wiki response.')
        return data
    roots=ROOTS[category]+(EXTRA_ROOTS[category] if expanded else ())
    def collect(root,wiki_title):
        continuation={};seen=set();root_ids=set()
        while True:
            data=get({'list':'categorymembers','cmtitle':'Category:'+wiki_title,'cmnamespace':0,'cmtype':'page','cmlimit':100,**continuation})
            query=data.get('query')
            if not isinstance(query,dict) or not isinstance(query.get('categorymembers'),list):raise ValueError('Missing category members.')
            for member in query['categorymembers']:
                if not isinstance(member,dict) or member.get('ns')!=0 or type(member.get('pageid')) is not int or member['pageid']<=0:raise ValueError('Unexpected category member.')
                ident=member['pageid'];title=member.get('title')
                if ident in root_ids:raise ValueError('Duplicate page within category pagination.')
                root_ids.add(ident)
                entry(category,title,[root],pageid=ident)
                if ident in rows:
                    if rows[ident]['name']!=title:raise ValueError('Page identity changed during fetch.')
                    rows[ident]['wiki_categories'].append(root);rows[ident]['wiki_categories'].sort()
                else:rows[ident]=entry(category,title,[root],pageid=ident)
                if len(rows)>MAX_ROWS:raise ValueError('Index row limit exceeded.')
            continuation=data.get('continue')
            if continuation is None:break
            if not isinstance(continuation,dict) or not set(continuation)<= {'continue','cmcontinue'} or 'cmcontinue' not in continuation or any(not isinstance(v,str) or len(v)>1000 for v in continuation.values()):raise ValueError('Invalid continuation.')
            token=tuple(sorted(continuation.items()))
            if token in seen:raise ValueError('Repeated continuation.')
            seen.add(token)
        return bool(root_ids)
    for root in roots:
        # Current title first, then the one it had before, in case the Wiki moves it back.
        found=any(collect(root,title) for title in dict.fromkeys((WIKI_TITLES.get(root,root),root)))
        if not found and root==REQUIRED[category]:raise ValueError('Empty required category; no destructive update.')
    ids=sorted(rows)
    for i in range(0,len(ids),50):
        batch=ids[i:i+50]
        data=get({'prop':'info|description','pageids':'|'.join(map(str,batch))})
        query=data.get('query')
        pages=query.get('pages') if isinstance(query,dict) else None
        if not isinstance(pages,list):raise ValueError('Missing article details.')
        found=set()
        for page in pages:
            if not isinstance(page,dict):raise ValueError('Invalid article details.')
            ident=page.get('pageid')
            if type(ident) is not int or ident not in batch or ident in found or page.get('ns')!=0 or 'missing' in page or page.get('title')!=rows[ident]['name']:raise ValueError('Article identity mismatch.')
            found.add(ident)
            desc=page.get('description','');rev=page.get('lastrevid')
            if not isinstance(desc,str) or len(desc)>500 or any(ord(c)<32 for c in desc) or type(rev) is not int or rev<=0:raise ValueError('Invalid article metadata.')
            rows[ident]['description']=desc;rows[ident]['wiki_revision']=rev
        if found!=set(batch):raise ValueError('Incomplete article metadata.')
    return sorted(rows.values(),key=lambda r:r['name'].casefold())


def export(kb,destination,*,offline=False,opener=None,pause=.3):
    if not offline:
        return export_additive(kb,destination,fetcher=lambda category:fetch(category,opener=opener,pause=pause))
    path=Path(destination).resolve()
    if path==kb.path.resolve() or path.exists():raise ValueError('Choose a new delta filename.')
    changes={};counts={}
    with kb.connect() as db:
        db.execute('BEGIN')
        for category in ROOTS:
            base=fingerprint(db,category)
            retained=[];size=0
            for body, in db.execute('SELECT body FROM records WHERE category=?',(category,)):
                size+=len(body.encode('utf-8'))
                if size>LIMIT:raise ValueError('Existing category too large.')
                row=json.loads(body)
                # Preserve curated/manual and exact-patch records. Offline seed never overwrites a live index.
                if offline or row.get('provider')!=PROVIDER or row.get('version') or row.get('game_version'):
                    retained.append(enrich(category,row) if row.get('provider')==PROVIDER and not row.get('version') and not row.get('game_version') else row)
            changes[category]={'base_sha256':base,'records':retained}
    for category,change in changes.items():
        rows=starter(category) if offline else fetch(category,opener=opener,pause=pause)
        retained=change['records']
        known={str(r.get('name') or r.get('title','')).casefold() for r in retained} if offline else set()
        added=[r for r in rows if r['name'].casefold() not in known]
        change['records']=retained+added;counts[category]=len(added)
    raw=json.dumps({'format':'sc-copilot-category-delta-v1','categories':changes},ensure_ascii=False).encode('utf-8')
    if len(raw)>LIMIT:raise ValueError('Index update too large.')
    with path.open('xb') as out:
        try:out.write(raw)
        except OSError:out.close();path.unlink(missing_ok=True);raise
    digest=hashlib.sha256(raw).hexdigest()
    return f'Creature index: {counts["creatures"]}; NPC index: {counts["npcs"]} newly staged rows. SHA-256: {digest}. Apply via verified delta. Community archive, not confirmed current game availability.'


def lookup(kb,category,query):
    if category not in ROOTS or not isinstance(query,str) or not query.strip() or len(query)>200:raise ValueError('Enter a creature or NPC name or search terms (maximum 200 characters).')
    # Exact name gets structured profile details instead of a truncated FTS snippet.
    with kb.connect() as db:
        exact=db.execute('SELECT body,source,version FROM records WHERE category=? AND lower(name)=lower(?) ORDER BY rowid LIMIT 21',(category,query.strip())).fetchall()
    if len(exact)==1:
        body,source,version=exact[0]
        row=json.loads(body)
        lines=[f'{row.get("name",query)} [{version}] — {source[:300]}','Archive record; current spawn, availability and stats require in-game verification.']
        fields=('description','wiki_categories','species','origin','habitats','diet','behavior','locations','faction','role','activities','missions','aliases','availability','profile_scope')
        for key in fields:
            value=row.get(key)
            if isinstance(value,str) and value:lines.append(f'{key.replace("_"," ").title()}: {value[:500]}')
            elif isinstance(value,list):
                strings=[v[:200] for v in value[:20] if isinstance(v,str)]
                if strings:lines.append(f'{key.title()}: '+', '.join(strings))
        if archive_identity(row) is not None and type(row.get('wiki_revision')) is int:
            lines.append('Wiki revision: '+str(row['wiki_revision'])+'; historical/category membership is not a spawn guarantee.')
        for url in row.get('reference_urls',[])[:5] if isinstance(row.get('reference_urls'),list) else []:
            if isinstance(url,str) and url.startswith(BASE):lines.append('Reference: '+url[:300])
        from .lore import excerpt
        lore=excerpt(kb,str(row.get('name') or query))
        if lore:lines.append('Lore (Galactapedia): '+lore+' Use /lore for the full article.')
        return '\n'.join(lines)
    rows=kb.search(query,limit=10,category=category)
    if not rows:
        from .lore import excerpt,lookup as lore_lookup
        if excerpt(kb,query.strip()):return 'No wiki '+category+' entry; Galactapedia article found.\n'+lore_lookup(kb,query.strip())
        return 'No matching local '+category+' records. Install the offline starter or import a reviewed Wiki index; no live spawn inferred.'
    lines=['Creature / NPC knowledge results — community archive and local records; current spawn, availability and stats require in-game verification.']
    for _,name,snippet,source,version in rows:
        lines.append(f'{name} [{version}] — {source[:300]}')
        lines.append(snippet[:500])
    return '\n'.join(lines)


def associations(kb,kind,query,*,db=None):
    """Exact declared relationships only, no full-text inference or spatial containment."""
    if kind not in ('location','mission','faction','habitat') or not isinstance(query,str) or not query.strip() or len(query)>200 or any(ord(c)<32 for c in query):
        raise ValueError('Use location, mission, faction or habitat with an exact name.')
    query=query.strip()
    if db is None:
        with kb.connect() as connection:
            connection.execute('BEGIN')
            return associations(kb,kind,query,db=connection)
    mapping={'location':('locations','habitats'),'mission':('missions',),'faction':('faction',),'habitat':('habitats',)}
    rows=db.execute("SELECT category,name,body,source,version FROM records WHERE category IN ('creatures','npcs') ORDER BY category,name,rowid LIMIT 6001").fetchall()
    if len(rows)>6000:return 'Creature/NPC association index exceeds review limit; narrow or reconcile the local archive.'
    matches=[]
    for category,name,body,source,version in rows:
        obj=json.loads(body)
        if not isinstance(obj,dict):continue
        fields=[]
        for field in mapping[kind]:
            values=obj.get(field,[])
            if isinstance(values,str):values=[values]
            if isinstance(values,list) and any(isinstance(v,str) and v.strip().casefold()==query.casefold() for v in values):
                fields.append(field)
        if fields:
            matches.append((category,name,version,', '.join(fields),source))
    matches=list(dict.fromkeys(matches))
    lines=[f'Archive associations for {kind}: {query}. Exact recorded labels only; not verified current encounters or contract availability.']
    for category,name,version,fields,source in matches[:30]:
        lines.append(f'{name} ({category}) [{version}] | {fields} | {source[:200]}')
    if not matches:lines.append('No explicit association recorded. Absence does not establish that no creatures or NPCs are present.')
    if len(matches)>30:lines.append(f'{len(matches)-30} additional matches omitted.')
    if kind in ('location','mission'):
        target='locations' if kind=='location' else 'missions'
        versions=db.execute('SELECT DISTINCT version FROM records WHERE category=? AND lower(name)=lower(?) ORDER BY version LIMIT 11',(target,query)).fetchall()
        lines.append('Matching snapshot '+kind+' version tags: '+(', '.join(v for v, in versions[:10]) if versions else 'none')+(' (additional tags omitted)' if len(versions)>10 else '')+'. Name match alone does not establish patch validity of archive associations.')
    return '\n'.join(lines)


def archive_identity(row):
    """Stable provider identity only. Names do not establish article identity."""
    pageid=row.get('pageid')
    if row.get('provider')==PROVIDER and not row.get('version') and not row.get('game_version') and type(pageid) is int and pageid>0:
        return pageid
    return None


def additive_rows(category,existing,incoming):
    """Keep every absent or local row. Update only monotonic provider revisions."""
    if category not in ROOTS or not incoming:raise ValueError('Expected a nonempty archive index.')
    by_id={};by_name={}
    for row in incoming:
        uid=archive_identity(row)
        rev=row.get('wiki_revision')
        name=row.get('name')
        if uid is None or uid in by_id or type(rev) is not int or rev<=0 or not isinstance(name,str) or not name.strip():
            raise ValueError('Invalid or duplicate archive identity.')
        key=name.strip().casefold()
        if key in by_name:raise ValueError('Conflicting archive names.')
        by_id[uid]=row;by_name[key]=uid
    result=[];matched=set();existing_ids=set()
    for row in existing:
        uid=archive_identity(row)
        if uid is not None:
            if uid in existing_ids:raise ValueError('Ambiguous existing archive identity; review manually.')
            existing_ids.add(uid)
        old_name=row.get('name')
        # Upgrade the bundled unversioned starter only if the title matches exactly.
        seed=uid is None and row.get('provider')==PROVIDER and not row.get('version') and not row.get('game_version') and 'pageid' not in row and isinstance(old_name,str) and old_name in SEED[category]
        incoming_id=by_name.get(old_name.casefold()) if seed else uid
        new=by_id.get(incoming_id)
        if new is None:
            result.append(row);continue
        if incoming_id in matched:raise ValueError('Multiple local records match one provider identity.')
        matched.add(incoming_id)
        old_rev=row.get('wiki_revision',0)
        if type(old_rev) is not int or old_rev<0:raise ValueError('Invalid existing archive revision.')
        if new['wiki_revision']<old_rev:
            result.append(row);continue
        if new['wiki_revision']==old_rev:
            # Category membership can be discovered independently of page revision.
            old_members=row.get('wiki_categories',[]);new_members=new.get('wiki_categories',[])
            if not isinstance(old_members,list) or not isinstance(new_members,list) or not all(isinstance(v,str) for v in old_members+new_members):raise ValueError('Invalid archive memberships.')
            combined=sorted(set(old_members+new_members))
            result.append({**row,'wiki_categories':combined} if combined!=sorted(set(old_members)) else row);continue
        # Only provider-owned metadata can replace existing values. Curated fields survive.
        merged={**new,**row}
        for key in ('pageid','wiki_revision','name','web_url','wiki_categories','description'):
            if key in new and new[key] not in ('',None,[]):merged[key]=new[key]
        result.append(merged)
    result.extend(row for uid,row in by_id.items() if uid not in matched)
    return result


def export_additive(kb,destination,*,fetcher=None):
    """Stage a complete non-destructive archive reconciliation."""
    path=Path(destination).resolve()
    if path.exists() or path==kb.path.resolve():raise ValueError('Choose a new proposal filename.')
    fetcher=fetcher or fetch
    changes={};size=0
    with kb.connect() as db:
        db.execute('BEGIN')
        for category in ROOTS:
            original=[]
            for body, in db.execute('SELECT body FROM records WHERE category=? ORDER BY rowid',(category,)):
                size+=len(body.encode('utf-8'))
                if size>LIMIT:raise ValueError('Archive exceeds reconciliation limit.')
                original.append(json.loads(body))
            changes[category]={'base_sha256':fingerprint(db,category),'records':original}
    for category in list(changes):
        old=changes[category]['records']
        rows=additive_rows(category,old,fetcher(category))
        if rows==old:del changes[category]
        else:changes[category]['records']=rows
    if not changes:return 'Archive already matches received revisions; no proposal written.'
    raw=json.dumps({'format':'sc-copilot-category-delta-v1','categories':changes},ensure_ascii=False,allow_nan=False).encode('utf-8')
    if len(raw)>LIMIT:raise ValueError('Archive proposal exceeds size limit.')
    with path.open('xb') as out:
        try:out.write(raw)
        except OSError:out.close();path.unlink(missing_ok=True);raise
    return 'Additive creature/NPC archive proposal; no database changes.'
