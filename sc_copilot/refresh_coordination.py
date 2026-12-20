"""Scheduled refresh admission, shared per local database path.

The separate SQLite transaction is a cross-process scheduled-job lock; it does
not lock the knowledge database. No credentials, URLs or player data stored.
"""
import math
import sqlite3
import threading
import time
from contextvars import ContextVar
from pathlib import Path
from urllib.parse import urlsplit

ACTIVE=ContextVar('scheduled_provider_state',default=None)
HOSTS={'api.star-citizen.wiki':'wiki-api','starcitizen.tools':'wiki-archive','api.uexcorp.uk':'uex'}
DEFAULT_COOLDOWN=900
# Parallel knowledge downloads (bootstrap_knowledge.acquire) share one coordination connection across threads.
_LOCK=threading.Lock()

def provider(request):
    return HOSTS.get(urlsplit(getattr(request,'full_url','')).hostname)

def remaining(db,key,now):
    row=db.execute('SELECT until FROM cooldown WHERE provider=?',(key,)).fetchone()
    if row is None:return 0
    until=row[0]
    if type(until) not in (int,float) or not math.isfinite(until):
        raise ValueError('Invalid provider cooldown state; inspect coordination database.')
    return max(0,until-now)

def check(request,now):
    db=ACTIVE.get();key=provider(request)
    if db is None or key is None:return
    with _LOCK:wait=remaining(db,key,now)
    if wait>0:
        from .provider_retry import RateLimited
        raise RateLimited(f'Provider cooldown active ({key}); retry after {math.ceil(wait)} seconds.')

def defer(request,wait,now):
    db=ACTIVE.get();key=provider(request)
    if db is None or key is None:return
    if type(wait) not in (int,float) or not math.isfinite(wait) or wait<0:
        wait=DEFAULT_COOLDOWN
    until=now+max(60,wait)
    with _LOCK:db.execute('INSERT INTO cooldown VALUES (?,?) ON CONFLICT(provider) DO UPDATE SET until=max(until,excluded.until)',(key,until))

def path_for(kb):
    path=Path(kb.path).resolve()
    return path.with_name(path.name+'.refresh-state.sqlite')

def coordinated(kb,operation):
    """Run an already-authorized scheduled job, or defer without network access."""
    if ACTIVE.get() is not None:return operation()
    db=sqlite3.connect(path_for(kb),timeout=.1,check_same_thread=False)
    try:
        try:
            db.execute('BEGIN IMMEDIATE')
            db.execute('CREATE TABLE IF NOT EXISTS cooldown (provider TEXT PRIMARY KEY, until REAL NOT NULL)')
        except sqlite3.OperationalError as exc:
            if getattr(exc,'sqlite_errorcode',None) in (sqlite3.SQLITE_BUSY,sqlite3.SQLITE_LOCKED):
                return 'Scheduled refresh deferred: another scheduled job holds the local coordination lock.'
            raise
        token=ACTIVE.set(db)
        try:
            try:return operation()
            except OSError as exc:
                from .provider_retry import RateLimited
                if isinstance(exc,RateLimited):return 'Scheduled refresh deferred: '+str(exc)
                raise
        finally:
            ACTIVE.reset(token)
            # Persist provider deferral even when collection fails; no knowledge writes here.
            db.commit()
    finally:
        db.close()
