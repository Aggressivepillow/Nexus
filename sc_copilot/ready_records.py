"""Knowledge records kept unpacked in memory while the player is in the game.

The database file on disk stays the only real copy; nothing is ever written from here. Reading the file is fast already
(Windows keeps it in memory by itself), but each record is a JSON text that has to be unpacked again for every question.
`load` unpacks them once, `drop` lets go of them. Without a loaded shelf, and for anything the shelf doesn't hold,
`entries` reads the database as before, so an answer never depends on this and never waits for it.

An update during play is noticed by the state of the search index, which changes with every write to the records. Then a
category is read again at its next use, and only the records whose text changed are unpacked again.

Rows are shared between questions: never change one you got from here (tests/test_ready_records.py checks the advisors).
"""
from .superseded import CURRENT
import gc
import json
import sqlite3
import threading
import time

MAX_TEXT=600_000_000      # characters of record text held at most; about 120 million are in the 4.10.3 records
NEEDED=8*1024**3          # free memory below which nothing is loaded
FREEZE_EVERY=1500         # records between two gc.freeze calls while loading
_shelf=None


class Shelf:
    def __init__(self,path):
        self.path=path;self.lock=threading.Lock();self.kept={}      # category -> (stamp, [(rowid, name, size, row)], {(hash, size): row}, size)
        self.names=(None,());self.closed=False            # names: the categories there were at that stamp
    def text(self):return sum(k[3] for k in list(self.kept.values()))
    def count(self):return sum(len(k[1]) for k in list(self.kept.values()))


def stamp(db):
    """Changes with every committed write to the records: the index's totals and its list of segments. None when unknown."""
    try:return tuple(bytes(b) for b, in db.execute('SELECT block FROM main.records_data WHERE id IN (1,10) ORDER BY id'))
    except sqlite3.Error:return None


def _file(db):
    return next((path for _,name,path in db.execute('PRAGMA database_list') if name=='main'),'')


def _unpack(body):
    try:row=json.loads(body)
    except (ValueError,TypeError,RecursionError):return None
    return row if isinstance(row,dict) else None


def _read(shelf,db,category,now,pause=False):
    """Fill one category of the shelf. The caller holds shelf.lock."""
    old=shelf.kept.get(category);known=old[2] if old else {}
    room=MAX_TEXT-shelf.text()+(old[3] if old else 0);start=room
    entries=[];rows={}
    for n,(rowid,name,body) in enumerate(db.execute('SELECT rowid,name,body FROM records WHERE category=? AND '+CURRENT+' ORDER BY rowid',(category,)),1):
        if shelf.closed or not isinstance(body,str):return None
        room-=len(body)
        if room<0:shelf.kept.pop(category,None);return None
        key=(hash(body),len(body));row=known[key] if key in known else _unpack(body)
        rows[key]=row
        if row is not None:entries.append((rowid,name,len(body),row))
        if pause and n%25==0:time.sleep(.001)       # let the window draw
        if pause and n%FREEZE_EVERY==0:gc.freeze()  # or each full collection would walk all of this and stall the window
    shelf.kept[category]=(now,entries,rows,start-room)
    return entries


def _held(db,category):
    """The category from memory, or None to read the database instead."""
    shelf=_shelf
    # Inside a transaction the records may be half changed, so nothing seen there is kept or trusted.
    if shelf is None or shelf.closed or db.in_transaction or _file(db)!=shelf.path:return None
    now=stamp(db)
    if not now:return None
    kept=shelf.kept.get(category)
    if kept is not None and kept[0]==now:return kept[1]
    if not shelf.lock.acquire(blocking=False):return None      # still loading
    try:return _read(shelf,db,category,now)
    finally:shelf.lock.release()


def entries(db,category,limit=20000):
    """[(rowid, name column, text size, row)] of one exact category, in stored order. Broken records are left out."""
    kept=_held(db,category)
    if kept is not None:return kept if len(kept)<=limit else kept[:limit]
    return _fresh(db,category,limit)


def _fresh(db,category,limit):
    for rowid,name,body in db.execute('SELECT rowid,name,body FROM records WHERE category=? AND '+CURRENT+' ORDER BY rowid LIMIT ?',(category,limit)):
        row=_unpack(body)
        if row is not None:yield rowid,name,len(body),row


def rows(db,category,limit=20000):
    for _,_,_,row in entries(db,category,limit):yield row


def group(db,prefix):
    """The entries of every category that starts with prefix, in stored order, when all of them are in memory; else None."""
    shelf=_shelf
    if not loaded(db):return None
    now=stamp(db)
    if shelf.names[0]!=now:shelf.names=(now,_categories(db))
    found=[]
    for category in shelf.names[1]:
        if not category.startswith(prefix):continue
        kept=_held(db,category)
        if kept is None:return None
        found.extend(kept)
    return sorted(found,key=lambda e:e[0])


def _categories(db):return tuple(c for c, in db.execute('SELECT DISTINCT category FROM records') if isinstance(c,str))


def loaded(db):
    """True when questions about this database can be answered from memory right now."""
    shelf=_shelf
    return shelf is not None and not shelf.closed and not db.in_transaction and not shelf.lock.locked() and _file(db)==shelf.path


def load(kb,cancel=None):
    """Unpack every category, the ships first. Returns (records, characters of text) held. Runs on a background thread."""
    global _shelf
    with kb.connect() as db:
        now=stamp(db);path=_file(db)
        if not now:return 0,0
        shelf=_shelf
        if shelf is None or shelf.closed or shelf.path!=path:shelf=_shelf=Shelf(path)
        shelf.names=(now,_categories(db))
        first=('ships','locations','missions')
        for category in sorted(shelf.names[1],key=lambda c:(first.index(c) if c in first else len(first),c)):
            if shelf.closed or cancel is not None and cancel.is_set():break
            with shelf.lock:
                now=stamp(db);kept=shelf.kept.get(category)
                if now and (kept is None or kept[0]!=now):_read(shelf,db,category,now,pause=True)
    if shelf.closed:return 0,0
    gc.freeze()
    return shelf.count(),shelf.text()


def drop():
    """Give the memory back. Safe while a question still uses its rows: they go when it is done."""
    global _shelf
    shelf,_shelf=_shelf,None
    if shelf is None:return False
    shelf.closed=True
    with shelf.lock:
        while shelf.kept:
            shelf.kept.popitem();time.sleep(.001)
    gc.unfreeze()
    return True


def current(kb):
    """Is everything in memory as the database has it now? False after an update, until load ran again."""
    shelf=_shelf
    if shelf is None:return False
    with kb.connect() as db:
        now=stamp(db)
        return bool(now) and _file(db)==shelf.path and shelf.names[0]==now and all(c in shelf.kept and shelf.kept[c][0]==now for c in shelf.names[1])


class Watch:
    """When to load and when to let go: in memory from the moment the game is seen until it has been gone for a while."""
    LINGER=300            # seconds; a crash or a quick restart of the game doesn't unload anything
    def __init__(self):self.seen=None
    def wanted(self,playing,now):
        """True: have it in memory, False: let go, None: leave it as it is. playing is None when Windows didn't say."""
        if playing:self.seen=now;return True
        if self.seen is None:return False
        return None if playing is None or now-self.seen<self.LINGER else False
