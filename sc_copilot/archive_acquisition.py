"""Explicit local archive acquisition; separate from provider-returned detail evidence."""
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlsplit
from .core import strict_small_json
from .delta import fingerprint,LIMIT

CATEGORIES=('galactapedia_local','comm_links_local')
MAX_ROWS=50000

def canonical(row):
    return json.dumps(row,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(',',':'))

def validate(row):
    if not isinstance(row,dict) or set(row)!={'id','title','text','link','source'}:
        raise ValueError('Archive records require id, title, text, link and source.')
    for key,limit in [('id',128),('title',300),('text',100000),('link',2048),('source',300)]:
        v=row[key]
        if not isinstance(v,str) or not v.strip() or len(v)>limit:
            raise ValueError('Invalid archive field: '+key)
        if key!='text' and any(ord(c)<32 for c in v):raise ValueError('Invalid archive metadata.')
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,127}',row['id']):
        raise ValueError('Use a stable archive identifier.')
    url=urlsplit(row['link'])
    if url.scheme!='https' or not url.hostname or url.username or url.password or url.query or url.fragment:
        raise ValueError('Use a public HTTPS source link without credentials, query or fragment.')
    return row['id']

def propose(kb,source,expected,destination):
    if not isinstance(expected,str) or not re.fullmatch(r'[0-9a-fA-F]{64}',expected):
        raise ValueError('Independently trusted source SHA-256 required.')
    src,dest=Path(source),Path(destination)
    if src.resolve()==dest.resolve() or kb.path.resolve() in (src.resolve(),dest.resolve()):
        raise ValueError('Choose separate source, proposal and database files.')
    if dest.exists():raise FileExistsError('Choose a new proposal filename.')
    with src.open('rb') as f:raw=f.read(LIMIT+1)
    if len(raw)>LIMIT or hashlib.sha256(raw).hexdigest()!=expected.lower():
        raise ValueError('Archive size or checksum mismatch.')
    payload=strict_small_json(raw.decode('utf-8'),max_depth=64)
    if not isinstance(payload,dict) or not payload or not set(payload)<=set(CATEGORIES):
        raise ValueError('Select galactapedia_local and/or comm_links_local record lists.')
    changes={};lines=['Verified local archive proposal; no network or database changes.'];total=0
    with kb.connect() as db:
        db.execute('BEGIN')
        for category,incoming in sorted(payload.items()):
            if not isinstance(incoming,list) or not 1<=len(incoming)<=MAX_ROWS:raise ValueError('Invalid archive record count.')
            existing={};base=fingerprint(db,category)
            for body,version in db.execute('SELECT body,version FROM records WHERE category=?',(category,)):
                total+=len(body.encode('utf-8'))
                if total>LIMIT or len(existing)>=MAX_ROWS:raise ValueError('Archive collection exceeds limit.')
                row=strict_small_json(body,max_depth=64);ident=validate(row)
                if version!='Unknown' or ident in existing:raise ValueError('Conflicting local archive identity or version.')
                existing[ident]=row
            added=0;seen=set()
            for row in incoming:
                ident=validate(row)
                if ident in seen:raise ValueError('Duplicate source archive identifier.')
                seen.add(ident)
                if ident in existing:
                    if canonical(row)!=canonical(existing[ident]):raise ValueError('Conflicting archive identity; review manually.')
                else:
                    existing[ident]=row;added+=1
                    if len(existing)>MAX_ROWS:raise ValueError('Archive record limit exceeded.')
            lines.append(f'{category}: {added} added, {len(existing)-added} retained.')
            if added:changes[category]={'base_sha256':base,'records':list(existing.values())}
    if not changes:return '\n'.join(lines+['No changes; no proposal written.'])
    output=canonical({'format':'sc-copilot-category-delta-v1','categories':changes}).encode('utf-8')
    if len(output)>LIMIT:raise ValueError('Archive proposal exceeds size limit.')
    with dest.open('xb') as f:
        try:f.write(output)
        except OSError:f.close();dest.unlink(missing_ok=True);raise
    return '\n'.join(lines+['Source SHA-256: '+expected.lower(),'Proposal SHA-256: '+hashlib.sha256(output).hexdigest(),
        'Archive records are unversioned and separate from provider indexes. Source labels and checksum do not establish authenticity, rights or completeness.'])
