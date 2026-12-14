"""Explicit player-record history. No external verification or game synchronization."""
import json
import time
from datetime import datetime,timezone
from .activity_history import patch, label, rows

KINDS=('reputation','standing','org','pledge','threat','condition')
LIMIT=10000

def tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS player_change_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, subject TEXT NOT NULL COLLATE NOCASE,
        stamp REAL NOT NULL, action TEXT NOT NULL, detail TEXT NOT NULL)""")

def append(db,kind,subject,action,detail):
    """Join caller's write transaction; never create an independent connection."""
    if kind not in KINDS or action not in ('set','clear'):raise ValueError('Invalid history operation.')
    subject=label(subject,250)
    raw=json.dumps(detail,ensure_ascii=False,allow_nan=False,separators=(',',':'))
    if len(raw.encode('utf-8'))>4096:raise ValueError('History entry exceeds size limit.')
    tables(db)
    if db.execute('SELECT count(*) FROM player_change_history').fetchone()[0]>=LIMIT:
        raise ValueError('Player history full; explicitly clear unneeded history before recording more changes.')
    db.execute('INSERT INTO player_change_history(kind,subject,stamp,action,detail) VALUES (?,?,?,?,?)',
               (kind,subject,time.time(),action,raw))

def history(kb,kind,subject):
    if kind not in KINDS:raise ValueError('Choose '+', '.join(KINDS)+'.')
    subject=label(subject,250)
    with kb.connect() as db:
        tables(db)
        entries=db.execute('SELECT id,subject,stamp,action,detail FROM player_change_history WHERE kind=? AND subject=? ORDER BY id DESC LIMIT 100',(kind,subject)).fetchall()
    lines=[f'{kind.title()} change history for {subject} — latest 100, player-entered; patch/scale unverified.']
    for ident,name,stamp,action,detail in entries:
        date=datetime.fromtimestamp(stamp,timezone.utc).isoformat(timespec='seconds')
        lines.append(f'#{ident} {date} | {action} | {detail}')
    return '\n'.join(lines if entries else lines+['No changes recorded since history tracking was enabled.'])

def clear(kb,kind,subject):
    if kind not in KINDS:raise ValueError('Invalid history kind.')
    subject=label(subject,250)
    with kb.connect() as db:
        db.execute('BEGIN IMMEDIATE');tables(db)
        db.execute('PRAGMA secure_delete=ON')
        count=db.execute('DELETE FROM player_change_history WHERE kind=? AND subject=?',(kind,subject)).rowcount
    return f'Removed {count} history entries; current player records unchanged. Backups may retain copies.'

def debrief(kb,version,ship):
    version=patch(version);ship=label(ship)
    entries=[r for r in rows(kb,version) if r[2].casefold()==ship.casefold()]
    lines=[f'After-action activity review [{version}] — {ship}; all matching manual attempts, not a single inferred session.']
    if not entries:return '\n'.join(lines+['No matching recorded attempts.'])
    minutes=sum(r[4] for r in entries);revenue=sum(r[5] for r in entries);cost=sum(r[6] for r in entries)
    outcomes={s:sum(r[7]==s for r in entries) for s in ('completed','failed','abandoned')}
    lines.append(f"{len(entries)} attempts; {outcomes['completed']} completed, {outcomes['failed']} failed, {outcomes['abandoned']} abandoned.")
    lines.append(f'{minutes} elapsed minutes; revenue {revenue:,}; expenses {cost:,}; net {revenue-cost:,} aUEC; {(revenue-cost)*60/minutes:,.0f} aUEC/hour.')
    for i,a,s,l,m,r,c,o in entries[:10]:lines.append(f'#{i} {a} at {l}: {o}; {m} min; net {r-c:,} aUEC')
    lines.append('Review failures, costs, component condition, equipment and next objectives. No automatic combat-end detection or causation inferred.')
    return '\n'.join(lines)

def command(kb,verb,args):
    if verb not in ('/record-history','/record-history-clear','/activity-debrief'):return None
    if len(args)!=2:raise ValueError('Use /record-history kind | subject; /record-history-clear kind | subject; /activity-debrief exact patch | ship.')
    if verb=='/record-history':return history(kb,*args)
    if verb=='/record-history-clear':return clear(kb,*args)
    return debrief(kb,*args)
