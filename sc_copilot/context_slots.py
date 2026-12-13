"""Explicit named gameplay context presets, not isolated accounts or chat histories."""
import json
from .operations import label
from .intelligence import FIELDS

KEYS=('ship','location','goal','role')


def command(kb,verb,args):
    if verb not in ('/context-save','/context-load','/context-list','/context-remove'):return None
    if len(args)!=(0 if verb=='/context-list' else 1):raise ValueError('Use /context-save, /context-load or /context-remove with one name; /context-list has no arguments.')
    name=label(args[0]) if args else None
    with kb.connect() as db:
        if verb=='/context-list':
            exists=db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='context_slots'").fetchone()
            names=[r[0] for r in db.execute('SELECT name FROM context_slots ORDER BY name LIMIT 100')] if exists else []
            return 'Saved gameplay context presets (shared history, fleet and settings):\n'+('\n'.join(names) or 'None')
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS preferences (key TEXT PRIMARY KEY,value TEXT NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS context_slots (name TEXT PRIMARY KEY COLLATE NOCASE, body TEXT NOT NULL)')
        if verb=='/context-save':
            if db.execute('SELECT 1 FROM context_slots WHERE name=?',(name,)).fetchone():raise ValueError('Preset already exists; remove it or use a new name.')
            if db.execute('SELECT count(*) FROM context_slots').fetchone()[0]>=100:raise ValueError('100 preset limit.')
            values={k:v for k,v in db.execute('SELECT key,value FROM preferences') if k in KEYS}
            db.execute('INSERT INTO context_slots VALUES (?,?)',(name,json.dumps(values,ensure_ascii=False)))
            return 'Saved gameplay context '+name+'. No history, privacy, model or fleet changes.'
        row=db.execute('SELECT body FROM context_slots WHERE name=?',(name,)).fetchone()
        if row is None:raise ValueError('Preset not found.')
        if verb=='/context-remove':
            db.execute('DELETE FROM context_slots WHERE name=?',(name,));return 'Removed preset '+name+'. Active context unchanged.'
        from .core import strict_small_json
        values=strict_small_json(row[0]);roles=('pilot','engineer','gunner','medic','trader','explorer')
        if not isinstance(values,dict) or any(k not in KEYS or not isinstance(v,str) or not v.strip() or len(v)>FIELDS[k] or any(ord(c)<32 for c in v) or (k=='role' and v not in roles) for k,v in values.items()):raise ValueError('Invalid stored gameplay context.')
        db.executemany('DELETE FROM preferences WHERE key=?',((k,) for k in KEYS))
        db.executemany('INSERT INTO preferences VALUES (?,?)',values.items())
        return 'Loaded gameplay context '+name+'. Previous ship/location/goal/role replaced. History, hangar, privacy and model settings remain shared.\n'+json.dumps(values,ensure_ascii=False)
