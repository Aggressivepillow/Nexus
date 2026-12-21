"""Reviewed, additive reconciliation. Provider absence is not evidence of deletion."""
import hashlib
import json
import re
from pathlib import Path
from .delta import fingerprint,LIMIT

CATEGORY=r'(?:ships|locations|missions|items_[A-Za-z0-9_]{1,80})'
VERSION=r'[A-Za-z0-9][A-Za-z0-9.\-]{0,79}'


def validate_scope(category,version):
    if not isinstance(category,str) or not re.fullmatch(CATEGORY,category):
        raise ValueError('Unsupported reconciliation category.')
    if not isinstance(version,str) or not re.fullmatch(VERSION,version) or version.lower() in ('unknown','any','unversioned'):
        raise ValueError('Exact known version required.')


def identity(row):
    uid=row.get('uuid')
    return uid if isinstance(uid,str) and uid.strip() else None


def reconcile(existing,incoming,category,version):
    """Replace only matched UUIDs at this patch; preserve other rows and missing entities."""
    validate_scope(category,version)
    from .wiki_refresh import matches_version
    proposed={};folded=set()
    for row in incoming:
        if not isinstance(row,dict):raise ValueError('Invalid provider row.')
        uid=identity(row)
        if not uid or uid.casefold() in folded or not matches_version(row,version):
            raise ValueError('Missing, duplicate or wrong-version provider identity.')
        if category.startswith('items_') and row.get('type')!=category[6:]:
            raise ValueError('Wrong provider item type.')
        proposed[uid]=row;folded.add(uid.casefold())
    if not proposed:raise ValueError('Empty provider result.')
    result=[];matched={};changed=unchanged=retained=missing=duplicates=0
    for row in existing:
        if not isinstance(row,dict):raise ValueError('Invalid local row.')
        uid=identity(row)
        if (row.get('version') or row.get('game_version'))==version:
            if not matches_version(row,version):raise ValueError('Conflicting local version tags; review before reconciliation.')
            if uid and uid.casefold() in folded and uid not in proposed:raise ValueError('Local UUID case differs from provider; review before reconciliation.')
        if (row.get('version') or row.get('game_version'))!=version or uid not in proposed:
            result.append(row);retained+=1
            if (row.get('version') or row.get('game_version'))==version and uid not in proposed:missing+=1
            continue
        canonical=json.dumps(row,sort_keys=True,ensure_ascii=False,allow_nan=False)
        if uid in matched:
            if matched[uid]!=canonical:raise ValueError('Conflicting local UUID in target patch; review manually before reconciliation.')
            duplicates+=1
            continue
        matched[uid]=canonical
        # Preserve local fields absent upstream; present upstream fields are replaced as a whole.
        merged={**row,**proposed[uid]}
        result.append(merged)
        if merged==row:unchanged+=1
        else:changed+=1
    new=[row for uid,row in proposed.items() if uid not in matched]
    result.extend(new)
    return result,{'added':len(new),'changed':changed,'unchanged':unchanged,'retained':retained,
                   'not_returned':missing,'exact_duplicates':duplicates}


def export(kb,categories,version,destination,*,fetcher=None):
    from .wiki_refresh import fetch_category
    live=fetcher is None;fetcher=fetcher or fetch_category
    categories=list(dict.fromkeys(categories))
    if not 1<=len(categories)<=10:raise ValueError('Choose 1–10 reconciliation categories.')
    for category in categories:validate_scope(category,version)
    path=Path(destination)
    if path.exists():raise FileExistsError('Choose a new proposal filename.')
    originals={};bases={};size=0
    with kb.connect() as db:
        db.execute('BEGIN')
        for category in categories:
            bases[category]=fingerprint(db,category)
            originals[category]=[]
            for body,stored_version in db.execute('SELECT body,version FROM records WHERE category=? ORDER BY rowid',(category,)):
                size+=len(body.encode('utf-8'))
                if size>LIMIT:raise ValueError('Local reconciliation exceeds size limit.')
                row=json.loads(body)
                if not isinstance(row,dict) or str(row.get('version') or row.get('game_version') or 'Unknown')!=stored_version:
                    raise ValueError('Local record version metadata differs from body; review database before reconciliation.')
                originals[category].append(row)
    changes={};lines=['Patch reconciliation proposal; no knowledge changed.']
    total=0
    for category in categories:
        incoming=fetcher(category,version)
        if live and category=='ships':   # The list has outer ports only; guns, racks and tool arms are on each ship's page.
            from .ship_ports import attach
            lines.append(attach(incoming,version,originals[category]))
        rows,counts=reconcile(originals[category],incoming,category,version)
        lines.append(category+': '+', '.join(f'{k}={v}' for k,v in counts.items()))
        if counts['added'] or counts['changed'] or counts['exact_duplicates']:
            total+=len(json.dumps(rows,ensure_ascii=False,allow_nan=False).encode('utf-8'))
            if total>LIMIT:raise ValueError('Reconciliation proposal exceeds size limit.')
            changes[category]={'base_sha256':bases[category],'records':rows}
    if not changes:return '\n'.join(lines+['No differences requiring a proposal; no file written.'])
    raw=json.dumps({'format':'sc-copilot-category-delta-v1','categories':changes},ensure_ascii=False,allow_nan=False).encode('utf-8')
    if len(raw)>LIMIT:raise ValueError('Reconciliation proposal exceeds size limit.')
    with path.open('xb') as out:
        try:out.write(raw)
        except OSError:out.close();path.unlink(missing_ok=True);raise
    return '\n'.join(lines+['SHA-256: '+hashlib.sha256(raw).hexdigest(),
        'Other versions, unversioned rows and absent provider entities retained. Review before applying.'])


def gaps(kb,version):
    validate_scope('ships',version)
    with kb.connect() as db:
        rows=db.execute("""SELECT category,count(*),sum(CASE WHEN version=? THEN 1 ELSE 0 END),
            sum(CASE WHEN version=? AND (json_type(body,'$.uuid') IS NULL OR json_type(body,'$.uuid')<>'text'
            OR trim(json_extract(body,'$.uuid'))='') THEN 1 ELSE 0 END)
            FROM records GROUP BY category ORDER BY category""",(version,version)).fetchall()
        duplicates=db.execute("""SELECT category,count(*) FROM (
            SELECT category,json_extract(body,'$.uuid') AS uid FROM records
            WHERE version=? AND json_type(body,'$.uuid')='text' AND trim(json_extract(body,'$.uuid'))<>''
            GROUP BY category,uid HAVING count(*)>1) GROUP BY category""",(version,)).fetchall()
    by_cat={c:(n,e,u) for c,n,e,u in rows}
    duplicate_counts=dict(duplicates)
    categories=sorted(set(by_cat)|{'ships','locations','missions'})
    lines=[f'Local knowledge gaps for {version}; no upstream completeness claim.']
    for category in categories[:256]:
        if not re.fullmatch(CATEGORY,category):continue
        n,e,u=by_cat.get(category,(0,0,0))
        d=duplicate_counts.get(category,0)
        if not e or u or d:
            lines.append(f'{category}: {e}/{n} exact rows; {u} missing UUID; {d} repeated UUID groups.'+
                         (' No exact patch records.' if not e else ''))
    if len(lines)==1:lines.append('No gaps detected by these limited identity and version checks.')
    return '\n'.join(lines)
