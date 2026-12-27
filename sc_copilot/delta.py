"""Explicit, transactional category updates; trusted checksum is required."""
import hashlib
import json
import re
import threading
from pathlib import Path

LIMIT = 64 * 1024 * 1024
# One knowledge write at a time in this process (parallel downloads in bootstrap_knowledge.acquire). Reentrant so a
# caller can hold it across its own baseline read and apply (knowledge_sync.group_update).
APPLY_LOCK = threading.RLock()


def fingerprint(db, category):
    h = hashlib.sha256()
    for (body,) in db.execute('SELECT body FROM records WHERE category=? ORDER BY body', (category,)):
        data = body.encode('utf-8')
        h.update(len(data).to_bytes(8, 'big')); h.update(data)
    return h.hexdigest()


def manifest(kb):
    with kb.connect() as db:
        return {c: fingerprint(db,c) for (c,) in db.execute('SELECT DISTINCT category FROM records ORDER BY category').fetchall()}


def read_delta(path, checksum):
    if not re.fullmatch('[a-fA-F0-9]{64}', checksum or ''):
        raise ValueError('Trusted SHA-256 required.')
    with Path(path).open('rb') as f: raw=f.read(LIMIT+1)
    if len(raw)>LIMIT or hashlib.sha256(raw).hexdigest()!=checksum.lower():
        raise ValueError('Delta exceeds size limit or checksum mismatch.')
    from .core import strict_small_json
    payload=strict_small_json(raw.decode("utf-8"),max_depth=64)
    if not isinstance(payload,dict) or payload.get('format')!='sc-copilot-category-delta-v1': raise ValueError('Unsupported delta format.')
    changes=payload.get('categories')
    if not isinstance(changes,dict) or not 1<=len(changes)<=200: raise ValueError('Invalid categories.')
    from .import_boundary import record_fields,MAX_RECORDS
    prepared={};count=0
    for category,change in changes.items():
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',category) or not isinstance(change,dict): raise ValueError('Invalid category.')
        base=change.get('base_sha256'); rows=change.get('records')
        if not isinstance(base,str) or not re.fullmatch('[a-f0-9]{64}',base) or not isinstance(rows,list): raise ValueError('Invalid baseline or records.')
        count+=len(rows)
        if count>MAX_RECORDS:raise ValueError('Delta record limit exceeded.')
        for row in rows:record_fields(row)
        prepared[category]=(base,rows)
    return prepared


def preview_delta(kb,path,checksum):
    """Read-only exact-byte and baseline verification; apply rechecks everything."""
    prepared=read_delta(path,checksum)
    lines=['Verified delta preview (no records changed):']
    with kb.connect() as db:
        db.execute('BEGIN')
        for category,(base,rows) in sorted(prepared.items()):
            count=db.execute('SELECT count(*) FROM records WHERE category=?',(category,)).fetchone()[0]
            status='matches' if fingerprint(db,category)==base else 'MISMATCH — application blocked'
            lines.append(f'{category}: {count} existing → {len(rows)} replacement rows; baseline {status}.')
    return '\n'.join(lines)+'\nChecksum verifies bytes, not authenticity. Application repeats verification and requires explicit approval.'


def apply_delta(kb, path, checksum, *, precommit=None, preflight=None):
    prepared=read_delta(path,checksum)
    with APPLY_LOCK, kb.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        for category,(base,rows) in prepared.items():
            if fingerprint(db,category)!=base: raise ValueError('Baseline mismatch for '+category+'; no changes applied.')
        if preflight is not None:preflight(db,prepared)
        from .knowledge_history import capture, finish
        batch=capture(db,prepared,checksum.lower())
        from .import_boundary import record_fields
        for category,(base,rows) in prepared.items():
            db.execute('DELETE FROM records WHERE category=?',(category,))
            for row in rows:
                name,body,source,version=record_fields(row)
                db.execute('INSERT INTO records VALUES (?,?,?,?,?)',(category,name,body,source,version))
        if not db.execute('SELECT 1 FROM records LIMIT 1').fetchone(): raise ValueError('Delta would empty knowledge database.')
        finish(db,batch,prepared)
        from .superseded import refresh
        refresh(db,prepared)
        if precommit is not None:precommit(db,prepared)
    return sum(len(rows) for _,rows in prepared.values())


def generate_delta(baseline, updated, destination):
    """Generate one atomic category delta from two already imported knowledge DBs.

    Does not download, mutate either database, or imply authenticity of input.
    """
    import os
    import tempfile
    destination = Path(destination).resolve()
    if destination in (baseline.path.resolve(), updated.path.resolve()):
        raise ValueError('Output must not replace a source database.')
    changes = {}
    with baseline.connect() as before, updated.connect() as after:
        before.execute('BEGIN'); after.execute('BEGIN')
        a = {c for c, in before.execute('SELECT DISTINCT category FROM records')}
        b = {c for c, in after.execute('SELECT DISTINCT category FROM records')}
        if not a or not b:
            raise ValueError('Both databases must contain knowledge records.')
        for c in sorted(a | b):
            old, new = fingerprint(before,c), fingerprint(after,c)
            if old == new: continue
            if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', c): raise ValueError('Invalid changed category.')
            changes[c] = old
        if not changes: return None
        if len(changes)>200: raise ValueError('Too many changed categories for one delta.')
        # Stream JSON to avoid materializing all changed records. Keep source read transactions open.
        digest = hashlib.sha256(); size = 0
        fd, temp = tempfile.mkstemp(prefix='.delta-', dir=destination.parent)
        try:
            with os.fdopen(fd,'wb') as out:
                def write(text):
                    nonlocal size
                    data = text.encode('utf-8'); size += len(data)
                    if size>LIMIT: raise ValueError('Generated delta exceeds 64 MiB; use verified full import.')
                    digest.update(data); out.write(data)
                write('{"format":"sc-copilot-category-delta-v1","categories":{')
                for index,(category,base) in enumerate(changes.items()):
                    if index: write(',')
                    write(json.dumps(category)+':{"base_sha256":'+json.dumps(base)+',"records":[')
                    for n,(body,) in enumerate(after.execute('SELECT body FROM records WHERE category=? ORDER BY body',(category,))):
                        if n: write(',')
                        row=json.loads(body)
                        if not isinstance(row,dict): raise ValueError('Invalid record in updated database.')
                        write(json.dumps(row,ensure_ascii=False))
                    write(']}')
                write('}}')
            os.link(temp,destination)
        finally:
            if os.path.exists(temp): os.unlink(temp)
    return {'categories':len(changes),'bytes':size,'sha256':digest.hexdigest()}
