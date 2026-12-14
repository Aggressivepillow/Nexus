"""Manual availability by local hangar row; never infer live account state."""
import re,time
from datetime import datetime,timezone

STATES=('available','unavailable','unknown')
MAX_AGE=86400

def table(db):
    db.execute("""CREATE TABLE IF NOT EXISTS hangar_availability (
        hangar_id INTEGER PRIMARY KEY, state TEXT NOT NULL, observed REAL NOT NULL,
        expires REAL NOT NULL, name TEXT NOT NULL, location TEXT NOT NULL)""")

def ident(value):
    if not re.fullmatch(r'[1-9][0-9]{0,17}',value):raise ValueError('Enter a valid hangar ID.')
    return int(value)

def record(kb,entry,state,minutes,*,now=None):
    i=ident(entry)
    if state not in STATES:raise ValueError('Choose available, unavailable or unknown.')
    if not re.fullmatch(r'[1-9][0-9]{0,3}',minutes) or not 1<=int(minutes)<=1440:raise ValueError('Validity must be 1–1440 minutes.')
    now=time.time() if now is None else now
    with kb.connect() as db:
        db.execute('BEGIN IMMEDIATE');table(db)
        db.execute('CREATE TABLE IF NOT EXISTS hangar (id INTEGER PRIMARY KEY, name TEXT NOT NULL, location TEXT NOT NULL)')
        row=db.execute('SELECT name,location FROM hangar WHERE id=?',(i,)).fetchone()
        if not row:raise ValueError('Unknown hangar ID.')
        db.execute('INSERT OR REPLACE INTO hangar_availability VALUES (?,?,?,?,?,?)',(i,state,now,now+60*int(minutes),*row))
    return f'Hangar #{i}: {state} (player declaration, valid for {minutes} minutes). Not live game state.'

def current(db,*,now=None):
    now=time.time() if now is None else now
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='hangar'").fetchone():return {}
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='hangar_availability'").fetchone():return {}
    return {i:(state,observed,expires) for i,state,observed,expires in db.execute(
        """SELECT h.id,a.state,a.observed,a.expires FROM hangar h JOIN hangar_availability a
        ON h.id=a.hangar_id AND h.name=a.name AND h.location=a.location
        WHERE a.observed<=? AND a.expires>? AND a.expires-a.observed<=?""",(now,now,MAX_AGE))
        if state in STATES}

def board(kb):
    with kb.connect() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='hangar'").fetchone():return 'Hangar is empty.'
        rows=db.execute('SELECT id,name,location FROM hangar ORDER BY id LIMIT 1001').fetchall()
        states=current(db)
    lines=['Manual hangar availability — unknown when missing or expired.']
    for i,n,l in rows[:1000]:
        status=states.get(i)
        detail=status[0]+' until '+datetime.fromtimestamp(status[2],timezone.utc).strftime('%Y-%m-%d %H:%M UTC') if status else 'unknown'
        lines.append(f'#{i} {n} @ {l}: {detail}')
    if len(rows)>1000:lines.append('Additional entries omitted.')
    return '\n'.join(lines)

def command(kb,verb,args):
    if verb=='/hangar-availability':
        if args:raise ValueError('Use /hangar-availability without arguments.')
        return board(kb)
    if verb=='/hangar-availability-set':
        if len(args)!=3:raise ValueError('Use /hangar-availability-set ID | available/unavailable/unknown | validity minutes.')
        return record(kb,*args)
    return None


def expiry_notices(kb,ship,*,now=None):
    """Reminder only for matching unexpired available declarations nearing expiry."""
    if not ship:return {}
    now=time.time() if now is None else now
    with kb.connect() as db:
        db.execute('BEGIN')
        states=current(db,now=now)
        if not states:return {}
        rows=db.execute('SELECT id,name FROM hangar WHERE lower(name)=lower(?) ORDER BY id LIMIT 1000',(ship,)).fetchall()
    result={}
    for ident,name in rows:
        entry=states.get(ident)
        if entry and entry[0]=='available' and 0<entry[2]-now<=300:
            result[f'availability:{ident}:{entry[1]}:{entry[2]}']=f'Manual availability declaration for {name} (hangar #{ident}) expires within five minutes. Recheck actual status in game.'
            if len(result)>=3:break
    return result
