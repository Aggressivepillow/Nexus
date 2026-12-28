"""Incremental Comm-Link writes. A growing archive must never become one giant transfer."""
import hashlib
import time

from .delta import APPLY_LOCK, LIMIT, fingerprint
from .import_boundary import record_fields
from .knowledge_history import capture, finish
from .provider_details import detail_coverage, fetch_detail
from .provider_retry import RetryBudget
from .superseded import refresh
from .automatic_refresh import integrity_gate

CATEGORY = 'comm_links_details'


def update(kb, ids, *, pause=1.1):
    if not 1 <= len(ids) <= 8 or any(not isinstance(i,str) or not i.isascii() or not i.isdigit() or len(i)>128 for i in ids) or len(set(ids)) != len(ids):
        raise ValueError('Expected up to eight distinct Comm-Link IDs.')
    with kb.connect() as db:
        db.execute('BEGIN')
        baseline = fingerprint(db, CATEGORY)
        index = fingerprint(db, 'comm_links_index')
        count = db.execute('SELECT count(*) FROM records WHERE category=?', (CATEGORY,)).fetchone()[0]
        marks = ','.join('?' for _ in ids)
        indexed = db.execute(f"SELECT count(*) FROM records WHERE category='comm_links_index' AND CAST(json_extract(body,'$.id') AS TEXT) IN ({marks})", ids).fetchone()[0]
        if indexed != len(ids):
            raise ValueError('Comm-Link index changed. Check coverage again.')

    # No write lock during network access. Nothing is committed until the complete batch validates.
    retry = RetryBudget()
    rows = []
    digest = hashlib.sha256()
    size = 0
    for n, ident in enumerate(ids):
        if n and pause:
            time.sleep(pause)
        article = fetch_detail(CATEGORY, ident, retry=retry)
        if str(article.get('id')) != ident or str(article['detail'].get('id')) != ident:
            raise ValueError('Unexpected Comm-Link identity.')
        row = record_fields(article)
        raw = row[1].encode('utf-8')
        size += len(raw)
        if size > LIMIT:
            raise ValueError('Comm-Link batch exceeds transfer limit.')
        digest.update(len(raw).to_bytes(8,'big'))
        digest.update(raw)
        rows.append(row)

    with APPLY_LOCK, kb.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        if fingerprint(db,CATEGORY) != baseline or fingerprint(db,'comm_links_index') != index:
            raise ValueError('Comm-Link records changed during download.')
        batch = capture(db, [CATEGORY], digest.hexdigest(), article_ids=ids)
        removed = remove_selected(db,ids)
        db.executemany('INSERT INTO records VALUES (?,?,?,?,?)', ((CATEGORY,*row) for row in rows))
        after = detail_coverage(kb,CATEGORY,db=db)
        finish(db,batch,[CATEGORY])
        refresh(db,[CATEGORY])
        integrity_gate(db,{CATEGORY:(baseline,range(count-removed+len(rows)))})
    return f'{len(rows)} Comm-Link articles saved.', after


def remove_selected(db,ids):
    marks = ','.join('?' for _ in ids)
    return db.execute(f"DELETE FROM records WHERE category=? AND CAST(json_extract(body,'$.id') AS TEXT) IN ({marks})",
                      (CATEGORY,*ids)).rowcount
