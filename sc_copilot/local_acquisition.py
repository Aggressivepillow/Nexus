"""Explicit offline acquisition from independently hash-verified JSON category records."""
import hashlib
import re
from pathlib import Path
from .core import strict_small_json
from .reconciliation import export,validate_scope
from .delta import LIMIT


def propose(kb,source,expected,version,destination):
    if not isinstance(expected,str) or not re.fullmatch(r'[0-9a-fA-F]{64}',expected):
        raise ValueError('Independently trusted source SHA-256 required.')
    path=Path(source)
    if path.resolve()==Path(destination).resolve() or path.resolve()==kb.path.resolve():
        raise ValueError('Select distinct source and proposal files.')
    with path.open('rb') as f:raw=f.read(LIMIT+1)
    if len(raw)>LIMIT:raise ValueError('Source exceeds size limit.')
    if hashlib.sha256(raw).hexdigest()!=expected.lower():raise ValueError('Source checksum mismatch; no proposal created.')
    payload=strict_small_json(raw.decode('utf-8'),max_depth=64)
    if not isinstance(payload,dict) or not 1<=len(payload)<=10:
        raise ValueError('Expected an object mapping 1–10 categories to record lists.')
    for category,rows in payload.items():
        validate_scope(category,version)
        if not isinstance(rows,list) or not rows:raise ValueError('Each selected category requires nonempty records.')
        for r in rows:
            if not isinstance(r,dict) or not isinstance(r.get('name') or r.get('title'),str) or not (r.get('name') or r.get('title')).strip():
                raise ValueError('Source record missing a name or title.')
            if r.get('version') and r.get('game_version') and r['version']!=r['game_version']:
                raise ValueError('Conflicting source version fields.')
    return 'Verified local source SHA-256: '+expected.lower()+'. No network request.\n'+export(kb,list(payload),version,destination,fetcher=lambda category,v:payload[category])
