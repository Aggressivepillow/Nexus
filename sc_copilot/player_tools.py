"""Explicit, local player records and deterministic gameplay planning helpers."""
import json
import math
from datetime import datetime, timezone
from pathlib import Path

PROFESSIONS = {
    'mining': 'Verify extraction equipment, ore composition, refinery options, cargo and sale destination.',
    'salvage': 'Verify contract eligibility, salvage tools, storage and sale destination.',
    'bounty': 'Verify contract eligibility, target identification, equipment and escape options in game.',
    'hacking': 'Check in-game mission authorization, required tools and objectives.',
    'medical': 'Verify rescue equipment, patient recovery point and evacuation plan.',
    'towing': 'Verify tractor capability, target mass, destination and crew coordination.',
    'hauling': 'Verify cargo size, capacity, pickup, delivery and contract time limits.',
    'exploration': 'Verify navigation, fuel, access and a return plan.',
    'racing': 'Check course rules, ship suitability, fuel and practice opportunities.',
    'data running': 'Check whether the mission and mechanics exist in the current patch.',
}
HELP = ('/jobs; /job profession; /reputation; /reputation-set faction | declared rank; '
        '/shopping; /shopping-set item | quantity; /claim-set ship | minutes; /claims; '
        '/claim-clear ship; /range fuel | reserve | fuel-per-distance; '
        '/signature IR | EM | cross-section; /systems-check; /debrief; /explore-mode on/off; /daily-briefing; /profile-set formality/humor/verbosity/confidence | low/medium/high; /profile-set role | pilot/engineer/gunner/medic/trader/explorer')


def label(value):
    value = str(value).strip()
    if not value or len(value) > 120 or any(ord(c) < 32 for c in value):
        raise ValueError('Expected 1–120 printable characters.')
    return value


def amount(value):
    n = float(value)
    if not math.isfinite(n) or not 0 <= n <= 1e12:
        raise ValueError('Expected finite nonnegative number at most 1e12.')
    return n


def records_table(db):
    db.execute('CREATE TABLE IF NOT EXISTS player_records (kind TEXT, name TEXT COLLATE NOCASE, value TEXT NOT NULL, PRIMARY KEY(kind,name))')


def player_records(kb, kind, name=None, value=None):
    with kb.connect() as db:
        records_table(db)
        if name is not None:
            name = label(name)
            if kind in ('reputation','standing','org'):
                db.execute('BEGIN IMMEDIATE')
                from .record_history import append
                old=db.execute('SELECT value FROM player_records WHERE kind=? AND name=?',(kind,name)).fetchone()
                previous=old[0] if old else None
                new=label(value) if value is not None else None
                if previous!=new:append(db,kind,name,'set' if new is not None else 'clear',{'before':previous,'after':new})
            if value is None:
                db.execute('DELETE FROM player_records WHERE kind=? AND name=?', (kind,name))
            else:
                db.execute('INSERT INTO player_records VALUES (?,?,?) ON CONFLICT(kind,name) DO UPDATE SET value=excluded.value', (kind,name,label(value)))
        return db.execute('SELECT name,value FROM player_records WHERE kind=? ORDER BY name', (kind,)).fetchall()


def render(rows):
    return '\n'.join(f'{n}: {v}' for n,v in rows) or 'No local entries.'


def command(kb, verb, args):
    if verb == '/jobs' and not args:
        return 'Profession checklists (not confirmed current mechanics):\n' + ', '.join(PROFESSIONS)
    if verb == '/job' and len(args)==1:
        job=args[0].casefold()
        if job not in PROFESSIONS: raise ValueError('Choose a listed profession with /jobs.')
        return f'{job.title()}: {PROFESSIONS[job]} Check current patch and availability.'
    if verb in ('/reputation','/shopping') and not args:
        return 'Player-declared records, not synced with game:\n'+render(player_records(kb,verb[1:]))
    if verb == '/reputation-set' and len(args)==2:
        return render(player_records(kb,'reputation',args[0],args[1] or None))
    if verb == '/shopping-set' and len(args)==2:
        n=int(args[1])
        if not 0<=n<=1000000: raise ValueError('Quantity out of range.')
        return render(player_records(kb,'shopping',args[0],str(n) if n else None))
    if verb == '/claim-set' and len(args)==2:
        mins=amount(args[1])
        if not 0<mins<=10080: raise ValueError('Claim estimate must be 0–10080 minutes.')
        player_records(kb,'claim',args[0],str(datetime.now(timezone.utc).timestamp()+mins*60))
        return 'Manual claim timer saved. Verify actual claim status in game.'
    if verb == '/claim-clear' and len(args)==1:
        player_records(kb,'claim',args[0]);return 'Manual claim timer cleared.'
    if verb == '/claims' and not args:
        now=datetime.now(timezone.utc).timestamp()
        return 'Manual estimates only:\n'+render([(n,f'{max(0,math.ceil((float(v)-now)/60))} min remaining') for n,v in player_records(kb,'claim')])
    if verb == '/range' and len(args)==3:
        fuel,reserve,rate=map(amount,args)
        if reserve>fuel or rate<=0: raise ValueError('Reserve cannot exceed fuel; rate must be positive.')
        distance=(fuel-reserve)/rate
        if not math.isfinite(distance): raise ValueError('Range exceeds numeric limits.')
        return f'Estimated range: {distance:g} distance units using your stated fuel per distance. No live fuel or route data; confirm refueling in game.'
    if verb == '/signature' and len(args)==3:
        ir,em,cross=map(amount,args)
        return f'User-entered signature readings: IR {ir:g}; EM {em:g}; cross-section {cross:g}. Distinct channels; detection range cannot be derived without sensor and patch data.'
    if verb == '/systems-check' and not args:
        return 'Manual systems check: verify hull and component damage, shields, power/cooling, fuel, ammunition, repairs and claim status in the game. No live damage observation.'
    if verb == '/debrief' and not args:
        from .advanced import command as journal
        return 'After-action review (local recorded events and manual notes only):\n'+journal(kb,'/journal',[])+'\nReview objectives, expenses, repairs, lessons and next actions.'
    return None


def import_hangar(kb, path):
    """Accept a normalized local export only; never log in or scrape RSI."""
    path=Path(path)
    if path.stat().st_size>4*1024*1024: raise ValueError('Hangar export exceeds 4 MiB.')
    data=json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(data,dict) or not isinstance(data.get('ships'),list) or len(data['ships'])>1000:
        raise ValueError('Expected a normalized JSON object with a ships array (up to 1000).')
    ships=[]
    for entry in data['ships']:
        if isinstance(entry,str): name=entry
        elif isinstance(entry,dict) and isinstance(entry.get('name'),str): name=entry['name']
        else: raise ValueError('Each ship must be a name or object with a name.')
        ships.append(label(name))
    with kb.connect() as db:
        db.execute('CREATE TABLE IF NOT EXISTS hangar (id INTEGER PRIMARY KEY, name TEXT NOT NULL, location TEXT NOT NULL)')
        added=0
        for name in ships:
            if db.execute('SELECT 1 FROM hangar WHERE name=? COLLATE NOCASE AND location=?',(name,'Imported pledge; in-game location unknown')).fetchone(): continue
            db.execute('INSERT INTO hangar(name,location) VALUES (?,?)',(name,'Imported pledge; in-game location unknown'));added+=1
    return f'Imported {added} distinct ship names. Ownership, quantities, availability and native exporter compatibility are not verified.'


def export_session(kb, path):
    """Explicit user-selected export of session journal only (not chat or logs)."""
    from .advanced import tables
    with kb.connect() as db:
        tables(db)
        rows=db.execute('SELECT stamp,kind,note FROM session_journal ORDER BY id').fetchall()
    payload={'format':'sc-copilot-journal-v1','entries':[dict(zip(('timestamp','kind','note'),r)) for r in rows]}
    with Path(path).open('x',encoding='utf-8') as f: json.dump(payload,f,ensure_ascii=False,indent=2)
    return len(rows)
