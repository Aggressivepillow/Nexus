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
    """Normalized local imports only. v2 declares minimum counts, never ownership proof."""
    from .core import strict_small_json
    from collections import Counter
    with Path(path).open('rb') as source:raw=source.read(4*1024*1024+1)
    if len(raw)>4*1024*1024:raise ValueError('Hangar export exceeds 4 MiB.')
    text=raw.decode('utf-8-sig')
    if Path(path).suffix.casefold()=='.csv':
        from .hangar_formats import from_csv
        return import_hangarxplor(kb,from_csv(text),'shiplist.csv')
    data=strict_small_json(text)
    from .hangar_formats import is_json_export,from_json
    if is_json_export(data):return import_hangarxplor(kb,from_json(data),'shiplist.json')
    if not isinstance(data,dict) or not isinstance(data.get('ships'),list) or len(data['ships'])>1000:
        raise ValueError('Expected a normalized JSON object with a ships array (up to 1000).')
    v2=data.get('format')=='sc-copilot-hangar-v2'
    counts=Counter();names={}
    for entry in data['ships']:
        if v2:
            if not isinstance(entry,dict) or set(entry)!={'name','quantity'} or not isinstance(entry['name'],str) or type(entry['quantity']) is not int or not 1<=entry['quantity']<=1000:
                raise ValueError('v2 requires name and integer quantity (1–1000).')
            name=label(entry['name']);qty=entry['quantity']
        else:
            if isinstance(entry,str):name=label(entry)
            elif isinstance(entry,dict) and isinstance(entry.get('name'),str):name=label(entry['name'])
            else:raise ValueError('Each ship must be a name or object with a name.')
            qty=1
        key=name.casefold();names.setdefault(key,name)
        if v2 and key in counts:raise ValueError('Duplicate v2 ship name; combine quantities explicitly.')
        counts[key]=qty
    if sum(counts.values())>1000:raise ValueError('Import exceeds 1000 declared units.')
    location='Imported pledge; in-game location unknown'
    with kb.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS hangar (id INTEGER PRIMARY KEY, name TEXT NOT NULL, location TEXT NOT NULL)')
        existing=Counter(n.casefold() for n, in db.execute('SELECT name FROM hangar WHERE location=?',(location,)))
        added=sum(max(0,n-existing[k]) for k,n in counts.items())
        if db.execute('SELECT count(*) FROM hangar').fetchone()[0]+added>1000:raise ValueError('Hangar limit of 1000 rows would be exceeded.')
        for key,qty in counts.items():
            db.executemany('INSERT INTO hangar(name,location) VALUES (?,?)',[(names[key],location)]*max(0,qty-existing[key]))
    if v2:return f'Imported {added} additional declared ship units. Existing higher counts retained; no deletion, availability or account verification.'
    return f'Imported {added} distinct ship names. Ownership, quantities, availability and native exporter compatibility are not verified.'


def import_hangarxplor(kb, items, source):
    """One hangar row per exported ship, matched to knowledge-base names. Re-importing the same file adds nothing."""
    from collections import Counter
    from .hangar_formats import resolve,save_pledges
    location='Imported pledge; in-game location unknown'
    resolved=[(resolve(kb,item),item) for item in items]
    counts=Counter();names={};unmatched=[]
    for name,item in resolved:
        if name is None:unmatched.append(item.name);name=item.name
        key=name.casefold();names.setdefault(key,name);counts[key]+=1
    with kb.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS hangar (id INTEGER PRIMARY KEY, name TEXT NOT NULL, location TEXT NOT NULL)')
        existing=Counter(n.casefold() for n, in db.execute('SELECT name FROM hangar WHERE location=?',(location,)))
        added=sum(max(0,n-existing[k]) for k,n in counts.items())
        if db.execute('SELECT count(*) FROM hangar').fetchone()[0]+added>1000:raise ValueError('Hangar limit of 1000 rows would be exceeded.')
        for key,qty in counts.items():
            db.executemany('INSERT INTO hangar(name,location) VALUES (?,?)',[(names[key],location)]*max(0,qty-existing[key]))
        pledges=save_pledges(db,items)
    lti=sum(item.lti for item in items);warbond=sum(item.warbond for item in items)
    lines=[f'HangarXPLOR {source}: {len(items)} ships read, {added} added to your hangar (existing imported counts kept, nothing deleted), {pledges} pledge items recorded.',
           f'{lti} with lifetime insurance, {warbond} from warbond pledges.']
    if unmatched:lines.append('Not found in the knowledge base (kept under the export name; check spelling or refresh knowledge): '+', '.join(sorted(set(unmatched))[:20])+('…' if len(set(unmatched))>20 else ''))
    if source.endswith('.csv'):lines.append('The CSV lists custom ship names where you set one; the JSON export keeps the model name and is more reliable.')
    lines.append('Read from your exported file only. Ownership, location and claim status are not verified with RSI.')
    return '\n'.join(lines)


def export_session(kb, path):
    """Explicit user-selected export of session journal only (not chat or logs)."""
    from .advanced import tables
    with kb.connect() as db:
        tables(db)
        rows=db.execute('SELECT stamp,kind,note FROM session_journal ORDER BY id').fetchall()
    payload={'format':'sc-copilot-journal-v1','entries':[dict(zip(('timestamp','kind','note'),r)) for r in rows]}
    with Path(path).open('x',encoding='utf-8') as f: json.dump(payload,f,ensure_ascii=False,indent=2)
    return len(rows)
