"""Local knowledge quality review; no network, mutation or completeness score."""
import json
import re
from collections import Counter,defaultdict
from urllib.parse import urlsplit
from .reconciliation import validate_scope,CATEGORY
from .wiki_refresh import matches_version
from .provider_details import DETAILS,detail_coverage

MAX_ROWS=100000
MAX_BYTES=256*1024*1024
MAX_CATEGORIES=512

def source_kind(source):
    if not isinstance(source,str) or not source.strip() or source.strip().casefold() in ('unknown','imported snapshot','none'):
        return 'unspecified'
    try:
        url=urlsplit(source)
        if url.scheme=='https' and url.hostname and url.username is None and url.password is None:
            return 'HTTPS reference'
    except ValueError:pass
    return 'other local source label'

def report(kb,patch):
    validate_scope('ships',patch)
    stats=defaultdict(Counter);sources=Counter();identities=Counter()
    total=transferred=0
    with kb.connect() as db:
        db.execute('BEGIN')
        for cat,name,body,source,version,size in db.execute('SELECT category,name,body,source,version,length(CAST(body AS BLOB)) FROM records LIMIT ?',(MAX_ROWS+1,)):
            total+=1;transferred+=size
            if total>MAX_ROWS or transferred>MAX_BYTES:raise ValueError('Quality scan limit exceeded; use narrower category audits.')
            s=stats[cat];s['rows']+=1
            if len(stats)>MAX_CATEGORIES:raise ValueError('Quality scan category limit exceeded.')
            kind=source_kind(source);sources[kind]+=1
            if kind=='unspecified':s['unspecified source']+=1
            if version==patch:s['exact tags']+=1
            elif not isinstance(version,str) or version.strip().casefold() in ('','unknown','unversioned'):s['unversioned']+=1
            else:s['other version']+=1
            try:row=json.loads(body)
            except (ValueError,RecursionError):s['invalid body']+=1;continue
            if not isinstance(row,dict):s['invalid body']+=1;continue
            expected=str(row.get('version') or row.get('game_version') or 'Unknown')
            tags=[row[k] for k in ('version','game_version') if k in row and row[k] is not None]
            if expected!=version or any(t!=expected for t in tags):
                s['metadata mismatch']+=1;continue
            if re.fullmatch(CATEGORY,cat):
                uid=row.get('uuid')
                if not isinstance(uid,str) or not uid.strip() or uid!=uid.strip() or len(uid)>200:
                    s['missing UUID']+=1;continue
                identities[(cat,version,uid.casefold())]+=1
                if cat.startswith('items_') and row.get('type')!=cat[6:]:
                    s['type mismatch']+=1;continue
                if version==patch and matches_version(row,patch):s['valid exact rows']+=1
            elif cat in ('creatures','npcs'):
                pageid=row.get('pageid')
                if type(pageid) is int and pageid>0:
                    identities[(cat,version,str(pageid))]+=1
                else:s['no archive page ID']+=1
        details=[]
        for cat,(_,_,_,versioned) in DETAILS.items():
            try:details.append((cat,detail_coverage(kb,cat,patch if versioned else '',db=db)))
            except ValueError:details.append((cat,None))
    for (cat,version,_),count in identities.items():
        if count>1:
            stats[cat]['repeated IDs']+=1
            if version==patch:stats[cat]['target repeated IDs']+=1
    lines=[f'Knowledge quality report — selected patch {patch}.',
           f'{total:,} local rows across {len(stats)} categories; scan is local evidence, not provider completeness.',
           f"Source labels: {sources['HTTPS reference']} HTTPS references; {sources['other local source label']} other local labels; {sources['unspecified']} unspecified. URLs are not authenticated or fetched.",
           'Patch-scoped acquisition priorities (core categories first within each group):']
    candidates=[]
    for cat in sorted(set(stats)|{'ships','locations','missions'}):
        if not re.fullmatch(CATEGORY,cat):continue
        s=stats[cat]
        defects=sum(s[k] for k in ('invalid body','metadata mismatch','type mismatch','missing UUID','repeated IDs'))
        if defects:priority=0;action='audit identity/schema before refresh'
        elif not s['valid exact rows']:priority=1;action='acquire selected patch from authorized source'
        else:priority=2;action='compare against trusted reference/provider inventory'
        candidates.append((priority,0 if cat in ('ships','locations','missions') else 1,cat,action))
    for _,_,cat,action in sorted(candidates)[:40]:
        s=stats[cat]
        lines.append(f"{cat}: {s['valid exact rows']}/{s['rows']} valid exact rows; {s['other version']} other-version; {s['unversioned']} unversioned; {s['missing UUID']} missing UUID; {s['repeated IDs']} repeated groups; {s['metadata mismatch']} metadata mismatch; {s['type mismatch']} type mismatch; {s['invalid body']} invalid body; {s['unspecified source']} unspecified source — {action}.")
    if len(candidates)>40:lines.append(f'{len(candidates)-40} additional patch categories omitted; use category-level diagnostics.')
    lines.append('Reviewed archive details:')
    for cat,c in details:
        if c is None:lines.append(f'{cat}: coverage withheld; audit identity, version metadata or scan limits.');continue
        if not c['indexed']:lines.append(f"{cat}: no matching index; {c['outside_index']} details outside index; coverage unknown.");continue
        suffix=f"; {c['confirmed']} returned exact-version; {c['requested_only']} requested-only" if c['confirmed'] is not None else ''
        lines.append(f"{cat}: {c['covered']}/{c['indexed']} indexed identities with details; {c['missing']} missing; {c['outside_index']} outside index{suffix}. Next IDs: "+(', '.join(c['next_ids']) or 'none'))
    for cat in ('creatures','npcs'):
        s=stats[cat]
        lines.append(f"{cat}: {s['rows']} archive rows; {s['no archive page ID']} without stable page ID; {s['repeated IDs']} repeated page ID groups. No spawn or patch inference.")
    lines.append('Historical versions may be intentionally retained. Valid exact rows are row counts, not unique entities; repeated groups require review. No automatic deletion, source rights verification, live availability or completeness percentage. No network request.')
    return '\n'.join(lines)
