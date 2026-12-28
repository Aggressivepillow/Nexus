"""Atomic, bounded rollback of verified category deltas (not full database imports)."""
import json,time,hashlib
from . import eastern
from .delta import fingerprint

MAX_BYTES=128*1024*1024
MAX_BATCHES=3

def tables(db):
    db.execute('CREATE TABLE IF NOT EXISTS knowledge_updates (id INTEGER PRIMARY KEY AUTOINCREMENT, stamp REAL NOT NULL, checksum TEXT NOT NULL, state TEXT NOT NULL)')
    db.execute('CREATE TABLE IF NOT EXISTS knowledge_undo (batch INTEGER, category TEXT, after_hash TEXT NOT NULL, previous TEXT NOT NULL, PRIMARY KEY(batch,category))')

def capture(db,prepared,checksum,*,article_ids=None):
    tables(db)
    batch=db.execute("INSERT INTO knowledge_updates(stamp,checksum,state) VALUES (?,?,'applied')",(time.time(),checksum)).lastrowid
    size=0
    for category in prepared:
        rows=[]
        query='SELECT name,body,source,version FROM records WHERE category=?'
        params=[category]
        if article_ids is not None:
            if category!='comm_links_details' or not 1<=len(article_ids)<=8:raise ValueError('Invalid article selection.')
            query+=" AND CAST(json_extract(body,'$.id') AS TEXT) IN ("+','.join('?' for _ in article_ids)+")"
            params.extend(article_ids)
        for row in db.execute(query+' ORDER BY rowid',params):
            size+=sum(len(str(x).encode('utf-8')) for x in row)
            if size>MAX_BYTES:raise ValueError('Rollback history exceeds size limit; use smaller category updates.')
            rows.append(row)
        packed=json.dumps(rows if article_ids is None else dict(article_ids=article_ids,rows=rows),ensure_ascii=False)
        db.execute('INSERT INTO knowledge_undo VALUES (?,?,?,?)',(batch,category,'pending',packed))
    return batch

def finish(db,batch,prepared):
    for category in prepared:db.execute('UPDATE knowledge_undo SET after_hash=? WHERE batch=? AND category=?',(fingerprint(db,category),batch,category))
    # Retain at most three batches and 128 MiB of serialized history.
    ids=db.execute('SELECT id FROM knowledge_updates ORDER BY id DESC').fetchall()
    for (old,) in ids[MAX_BATCHES:]:
        db.execute('DELETE FROM knowledge_undo WHERE batch=?',(old,));db.execute('DELETE FROM knowledge_updates WHERE id=?',(old,))
    while db.execute('SELECT coalesce(sum(length(CAST(previous AS BLOB))),0) FROM knowledge_undo').fetchone()[0]>MAX_BYTES:
        old=db.execute('SELECT min(batch) FROM knowledge_undo').fetchone()[0]
        if old==batch:raise ValueError('Rollback payload exceeds size limit.')
        db.execute('DELETE FROM knowledge_undo WHERE batch=?',(old,));db.execute('DELETE FROM knowledge_updates WHERE id=?',(old,))

def rollback_latest(kb):
    with kb.connect() as db:
        db.execute('BEGIN IMMEDIATE');tables(db)
        latest=db.execute("SELECT id FROM knowledge_updates WHERE state='applied' ORDER BY id DESC LIMIT 1").fetchone()
        if not latest:raise ValueError('No retained category update to roll back.')
        batch=latest[0]; rows=db.execute('SELECT category,after_hash,previous FROM knowledge_undo WHERE batch=?',(batch,)).fetchall()
        if not rows or any(fingerprint(db,c)!=h for c,h,_ in rows):raise ValueError('Current category differs from recorded update; rollback refused.')
        for category,_,previous in rows:
            saved=json.loads(previous)
            if isinstance(saved,dict):
                from .comm_link_sync import CATEGORY,remove_selected
                ids=saved.get('article_ids')
                if category!=CATEGORY or not isinstance(ids,list) or not 1<=len(ids)<=8 or any(not isinstance(i,str) or not i.isdigit() for i in ids):
                    raise ValueError('Invalid article history.')
                if remove_selected(db,ids)!=len(ids):raise ValueError('Article history no longer matches.')
                saved=saved['rows']
            else:
                db.execute('DELETE FROM records WHERE category=?',(category,))
            db.executemany('INSERT INTO records VALUES (?,?,?,?,?)',((category,*r) for r in saved))
        if not db.execute('SELECT 1 FROM records LIMIT 1').fetchone():raise ValueError('Rollback would empty knowledge database.')
        from .superseded import refresh
        refresh(db,[c for c,_,_ in rows])
        db.execute("UPDATE knowledge_updates SET state='rolled back' WHERE id=?",(batch,));db.execute('DELETE FROM knowledge_undo WHERE batch=?',(batch,))
    return f'Rolled back category update {batch}; player records retained.'

def history(kb):
    with kb.connect() as db:
        tables(db); rows=db.execute('SELECT id,stamp,checksum,state FROM knowledge_updates ORDER BY id DESC').fetchall()
    return '\n'.join(f'Update {i}: {eastern.stamp(t)} ET | {s} | SHA-256 {h}' for i,t,h,s in rows) or 'No retained category update history.'
