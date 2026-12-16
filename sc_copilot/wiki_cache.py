"""Disposable cache for public Wiki GETs during automatic sync only."""
from contextlib import contextmanager, closing
from contextvars import ContextVar
from hashlib import sha256
import sqlite3
from urllib.request import Request

ACTIVE = ContextVar('wiki_page_cache', default=None)
CAP = 256 * 1024**2


@contextmanager
def during_sync(kb):
    state = {'path': kb.path.with_name(kb.path.name + '.wiki-cache.sqlite'),
             'reused': 0, 'bytes': 0, 'downloaded': 0}
    token = ACTIVE.set(state)
    try:
        yield state
    finally:
        ACTIVE.reset(token)


def validator(value):
    return value if isinstance(value, str) and 0 < len(value) <= 512 and all(' ' <= c <= '~' for c in value) else ''


def prepare(request, limit):
    state = ACTIVE.get()
    url = getattr(request, 'full_url', '')
    if not state or not url.startswith('https://api.star-citizen.wiki/api/') or request.get_method() != 'GET':
        return request, None
    headers = dict(request.header_items())
    if any(k.lower() not in ('accept', 'user-agent') for k in headers):
        return request, None
    key = sha256(repr((url, sorted(headers.items()))).encode()).hexdigest()
    entry = (state, key, None)
    try:
        with closing(sqlite3.connect(state['path'], timeout=.2)) as db:
            db.execute('CREATE TABLE IF NOT EXISTS pages (key TEXT PRIMARY KEY, etag TEXT, stamp TEXT, digest TEXT, body BLOB)')
            row = db.execute('SELECT etag,stamp,digest,body FROM pages WHERE key=? AND length(body)<=?', (key, limit)).fetchone()
    except sqlite3.Error:
        return request, None
    if not row:
        return request, entry
    etag, stamp, digest, body = row
    if not isinstance(body, bytes) or sha256(body).hexdigest() != digest:
        return request, entry
    if validator(etag):
        headers['If-None-Match'] = etag
    elif validator(stamp):
        headers['If-Modified-Since'] = stamp
    else:
        return request, entry
    return Request(url, headers=headers), (state, key, body)


def store(entry, headers, raw):
    if entry is None:
        return
    state, key, _ = entry
    state['downloaded'] += 1
    headers = headers or {}
    etag = validator(headers.get('ETag'))
    stamp = validator(headers.get('Last-Modified'))
    allowed = 'no-store' not in headers.get('Cache-Control', '').lower() and '*' not in headers.get('Vary', '')
    try:
        with closing(sqlite3.connect(state['path'], timeout=.2)) as db, db:
            db.execute('DELETE FROM pages WHERE key=?', (key,))
            if allowed and (etag or stamp) and 0 < len(raw) <= CAP:
                db.execute('INSERT INTO pages VALUES (?,?,?,?,?)', (key, etag, stamp, sha256(raw).hexdigest(), raw))
                excess = db.execute('SELECT sum(length(body)) FROM pages').fetchone()[0] - CAP
                if excess > 0:
                    for rowid, size in db.execute('SELECT rowid,length(body) FROM pages ORDER BY rowid').fetchall():
                        db.execute('DELETE FROM pages WHERE rowid=?', (rowid,))
                        excess -= size
                        if excess <= 0:
                            break
    except sqlite3.Error:
        pass  # Cache failures must never prevent a validated live update.


def reuse(entry):
    state, _, body = entry
    state['reused'] += 1
    state['bytes'] += len(body)
    return body
