"""Explicit local speech preferences; no audio, speaker identity or acoustic model."""
import json
import re
from .voice_vocabulary import valid_term,hint_text

MAX_PROFILES=10
MAX_RULES=50

def name_key(name):
    if not isinstance(name,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9 _-]{0,39}',name):
        raise ValueError('Profile name must be 1–40 ordinary letters, digits, spaces, underscores or hyphens.')
    return name.casefold()

def validate(terms,rules):
    if not isinstance(terms,(list,tuple)) or len(terms)>24 or any(not valid_term(t) for t in terms):
        raise ValueError('Invalid vocabulary terms.')
    if len(set(t.casefold() for t in terms))!=len(terms) or (terms and hint_text(terms).split(', ')!=list(terms)):
        raise ValueError('Duplicate terms or vocabulary limit exceeded.')
    if not isinstance(rules,(list,tuple)) or len(rules)>MAX_RULES:raise ValueError('Too many correction rules.')
    clean=[];seen=set()
    for pair in rules:
        if not isinstance(pair,(list,tuple)) or len(pair)!=2:raise ValueError('Expected a recognized and replacement phrase.')
        src,dst=pair
        if not valid_term(src) or not valid_term(dst) or src.casefold()==dst.casefold() or src.casefold() in seen:
            raise ValueError('Invalid, duplicate or unchanged correction.')
        seen.add(src.casefold());clean.append((src,dst))
    return tuple(terms),tuple(clean)

def exists(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='voice_profiles'").fetchone() is not None

def names(kb):
    with kb.connect() as db:
        return tuple(r[0] for r in db.execute('SELECT name FROM voice_profiles ORDER BY key LIMIT 10')) if exists(db) else ()

def save(kb,name,terms,rules):
    key=name_key(name);terms,rules=validate(terms,rules)
    with kb.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS voice_profiles (key TEXT PRIMARY KEY,name TEXT NOT NULL,terms TEXT NOT NULL,rules TEXT NOT NULL)')
        if not db.execute('SELECT 1 FROM voice_profiles WHERE key=?',(key,)).fetchone() and db.execute('SELECT count(*) FROM voice_profiles').fetchone()[0]>=MAX_PROFILES:
            raise ValueError('Profile limit reached; remove a saved profile.')
        db.execute('INSERT INTO voice_profiles VALUES (?,?,?,?) ON CONFLICT(key) DO UPDATE SET name=excluded.name,terms=excluded.terms,rules=excluded.rules',(key,name,json.dumps(terms),json.dumps(rules)))

def load(kb,name):
    key=name_key(name)
    with kb.connect() as db:
        row=db.execute('SELECT terms,rules FROM voice_profiles WHERE key=?',(key,)).fetchone() if exists(db) else None
    if row is None:raise ValueError('Voice profile not found.')
    if any(not isinstance(v,str) or len(v)>12000 for v in row):raise ValueError('Invalid stored profile.')
    return validate(json.loads(row[0]),json.loads(row[1]))

def delete(kb,name=None):
    with kb.connect() as db:
        db.execute('PRAGMA secure_delete=ON')
        if not exists(db):return 0
        if name is None:return db.execute('DELETE FROM voice_profiles').rowcount
        return db.execute('DELETE FROM voice_profiles WHERE key=?',(name_key(name),)).rowcount

def corrected(text,rules):
    """Single-pass, whole-phrase matching; never execute or recursively substitute."""
    if not isinstance(text,str) or len(text)>4000:raise ValueError('Invalid transcript.')
    _,rules=validate((),rules)
    if not rules:return text
    mapping={a.casefold():b for a,b in rules}
    pattern=r'(?<!\w)(?:'+'|'.join(re.escape(a) for a in sorted(mapping,key=len,reverse=True))+r')(?!\w)'
    result=re.sub(pattern,lambda m:mapping.get(m.group().casefold(),m.group()),text,flags=re.IGNORECASE)
    return result if len(result)<=4000 else text
