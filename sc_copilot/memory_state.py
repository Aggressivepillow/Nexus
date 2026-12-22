"""Memory boundaries shared by local answer workers and administrative operations."""
import uuid

def exists(db,table):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone() is not None

def private(db):
    return exists(db,'preferences') and db.execute("SELECT 1 FROM preferences WHERE key='private' AND value='on'").fetchone() is not None

def generation(db):
    if not exists(db,'memory_generation'):return ''
    row=db.execute('SELECT token FROM memory_generation WHERE id=1').fetchone()
    return row[0] if row else ''

def advance(db):
    """Caller holds write transaction; random token avoids reuse after deletion."""
    db.execute('CREATE TABLE IF NOT EXISTS memory_generation (id INTEGER PRIMARY KEY CHECK(id=1),token TEXT NOT NULL)')
    db.execute('INSERT INTO memory_generation VALUES (1,?) ON CONFLICT(id) DO UPDATE SET token=excluded.token',(uuid.uuid4().hex,))

def clear_personal(kb):
    """One commit or rollback, preserving explicitly unrelated operational records."""
    with kb.connect() as db:
        db.execute('PRAGMA secure_delete=ON')
        db.execute('BEGIN IMMEDIATE')
        for table in ('history','conversation_scope','context_slots','operational_lessons','voice_profiles','own_character','crew_members'):
            if exists(db,table):
                db.execute('DELETE FROM '+table)
        if exists(db,'preferences'):
            db.execute("DELETE FROM preferences WHERE key<>'private'")
        advance(db)
