"""Which saved records a newer copy has replaced, so that answers use one record per ship or part.

A new game version adds its own records beside the older ones (reconciliation.py and stats_file.py keep both, under one
UUID), so that nothing saved is lost and patches can be compared. The table `superseded` lists the rows of the older copies.
Lookups of the present game add CURRENT to their query; anything that compares patches, asks for one version or updates the
records reads them all. No record is ever changed or deleted here.

Which copy wins, for one UUID in one category: the newest patch; within a patch the Wiki's record over a stats file's (the
Wiki's is fuller); then the newest build. A record without a UUID, or with no newer copy, is never superseded.
"""
import json
import zlib

CURRENT = 'records.rowid NOT IN (SELECT id FROM superseded)'
RULE = '1'   # change when the rule above changes, so that every database is worked out again


def _stamp(db):
    """Changes with every write to the records. Kept in the database header (user_version), so it is not a row of anything."""
    blocks = b''.join(bytes(b) for b, in db.execute('SELECT block FROM main.records_data WHERE id IN (1,10) ORDER BY id'))
    return (zlib.crc32(RULE.encode() + blocks) & 0x7fffffff) or 1


def _replaced(db, category):
    if db.execute('SELECT min(version)=max(version) FROM records WHERE category=?', (category,)).fetchone()[0] != 0:
        return []
    from .gameplay import patch
    ranked = []
    for rowid, body in db.execute('SELECT rowid,body FROM records WHERE category=?', (category,)):
        try:
            row = json.loads(body)
            uid = row.get('uuid')
        except (ValueError, TypeError, AttributeError, RecursionError):
            continue
        if isinstance(uid, str) and uid:
            number = patch(row.get('version') or row.get('game_version'))
            ranked.append((uid, (number[:3], not row.get('stats_file'), number), rowid))
    best = {}
    for uid, rank, _ in ranked:
        if uid not in best or rank > best[uid]:
            best[uid] = rank
    return [rowid for uid, rank, rowid in ranked if rank < best[uid]]


def refresh(db, categories=None):
    """Work the list out again, inside the caller's write transaction. categories: those just written; None: all of them."""
    db.execute('CREATE TABLE IF NOT EXISTS superseded (id INTEGER PRIMARY KEY, category TEXT)')
    if categories is None:
        db.execute('DELETE FROM superseded')
        categories = [c for c, in db.execute('SELECT DISTINCT category FROM records')]
    for category in categories:
        db.execute('DELETE FROM superseded WHERE category=?', (category,))
        db.executemany('INSERT OR REPLACE INTO superseded VALUES (?,?)', [(rowid, category) for rowid in _replaced(db, category)])
    db.execute(f'PRAGMA main.user_version={int(_stamp(db))}')


def ensure(db):
    """Bring the list up to date when the records changed without it: a database from before it, or a restored backup."""
    if db.execute("SELECT 1 FROM main.sqlite_master WHERE type='table' AND name='superseded'").fetchone() \
            and db.execute('PRAGMA main.user_version').fetchone()[0] == _stamp(db):
        return
    if not db.in_transaction:
        db.execute('BEGIN IMMEDIATE')
    refresh(db)
