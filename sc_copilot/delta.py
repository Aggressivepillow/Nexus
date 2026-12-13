"""Explicit, transactional category updates; trusted checksum is required."""
import hashlib
import json
import re
from pathlib import Path

LIMIT = 64 * 1024 * 1024


def fingerprint(db, category):
    h = hashlib.sha256()
    for (body,) in db.execute('SELECT body FROM records WHERE category=? ORDER BY body', (category,)):
        data = body.encode('utf-8')
        h.update(len(data).to_bytes(8, 'big')); h.update(data)
    return h.hexdigest()


def manifest(kb):
    with kb.connect() as db:
        return {c: fingerprint(db,c) for (c,) in db.execute('SELECT DISTINCT category FROM records ORDER BY category').fetchall()}


def apply_delta(kb, path, checksum):
    if not re.fullmatch('[a-fA-F0-9]{64}', checksum or ''):
        raise ValueError('Trusted SHA-256 required.')
    with Path(path).open('rb') as f: raw=f.read(LIMIT+1)
    if len(raw)>LIMIT or hashlib.sha256(raw).hexdigest()!=checksum.lower():
        raise ValueError('Delta exceeds size limit or checksum mismatch.')
    payload=json.loads(raw)
    if not isinstance(payload,dict) or payload.get('format')!='sc-copilot-category-delta-v1': raise ValueError('Unsupported delta format.')
    changes=payload.get('categories')
    if not isinstance(changes,dict) or not 1<=len(changes)<=200: raise ValueError('Invalid categories.')
    prepared={}
    for category,change in changes.items():
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',category) or not isinstance(change,dict): raise ValueError('Invalid category.')
        base=change.get('base_sha256'); rows=change.get('records')
        if not isinstance(base,str) or not re.fullmatch('[a-f0-9]{64}',base) or not isinstance(rows,list): raise ValueError('Invalid baseline or records.')
        if not all(isinstance(row,dict) for row in rows): raise ValueError('Invalid record.')
        prepared[category]=(base,rows)
    with kb.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        for category,(base,rows) in prepared.items():
            if fingerprint(db,category)!=base: raise ValueError('Baseline mismatch for '+category+'; no changes applied.')
        for category,(base,rows) in prepared.items():
            db.execute('DELETE FROM records WHERE category=?',(category,))
            for row in rows:
                name=str(row.get('name') or row.get('title') or row.get('uuid') or 'Unnamed')
                source=str(row.get('web_url') or row.get('rsi_url') or row.get('api_url') or row.get('link') or 'Imported snapshot')
                version=str(row.get('version') or row.get('game_version') or 'Unknown')
                db.execute('INSERT INTO records VALUES (?,?,?,?,?)',(category,name,json.dumps(row,ensure_ascii=False),source,version))
        if not db.execute('SELECT 1 FROM records LIMIT 1').fetchone(): raise ValueError('Delta would empty knowledge database.')
    return sum(len(rows) for _,rows in prepared.values())
