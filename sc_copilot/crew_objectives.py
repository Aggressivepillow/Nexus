"""Explicit local crew objectives. Received objectives never mutate local assignments."""
import math
import time
import re
import json

STATES=('planned','active','done','cancelled')
TRANSITIONS={'planned':('active','cancelled'),'active':('done','cancelled'),'done':(),'cancelled':()}


def text(value,limit):
    if not isinstance(value,str) or not value.strip() or len(value)>limit or any(ord(c)<32 for c in value):
        raise ValueError('Invalid objective text.')
    return value.strip()


def tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS crew_objectives (
        id INTEGER PRIMARY KEY, title TEXT NOT NULL, role TEXT NOT NULL,
        state TEXT NOT NULL, updated REAL NOT NULL)""")
    db.execute('CREATE TABLE IF NOT EXISTS peer_objectives (fingerprint TEXT PRIMARY KEY, created REAL NOT NULL, body TEXT NOT NULL)')


def snapshot(db):
    tables(db)
    return db.execute("SELECT id,title,role,state,updated FROM crew_objectives WHERE state IN ('planned','active') ORDER BY id LIMIT 51").fetchall()


def validate(rows,now):
    if not isinstance(rows,list) or len(rows)>50:raise ValueError('Invalid shared objectives.')
    clean=[];seen=set()
    for row in rows:
        if not isinstance(row,list) or len(row)!=5:raise ValueError('Invalid objective row.')
        ident,title,role,state,updated=row
        if type(ident) is not int or not 1<=ident<10**18 or ident in seen or state not in ('planned','active'):
            raise ValueError('Invalid objective identity or state.')
        if type(updated) not in (int,float) or not 0<=updated<=now+60 or not math.isfinite(updated):
            raise ValueError('Invalid objective timestamp.')
        seen.add(ident);clean.append([ident,text(title,200),text(role,100),state,updated])
    return clean


def command(kb,verb,args):
    if verb not in ('/crew-objective-add','/crew-objective-state','/crew-objectives'):return None
    with kb.connect() as db:
        db.execute('BEGIN IMMEDIATE');tables(db)
        if verb=='/crew-objective-add' and len(args)==2:
            title,role=text(args[0],200),text(args[1],100)
            if db.execute("SELECT count(*) FROM crew_objectives WHERE state IN ('planned','active')").fetchone()[0]>=50:
                raise ValueError('Open objective limit reached.')
            if db.execute('SELECT count(*) FROM crew_objectives').fetchone()[0]>=1000:raise ValueError('Objective history limit reached.')
            ident=db.execute("INSERT INTO crew_objectives(title,role,state,updated) VALUES (?,?,'planned',?)",(title,role,time.time())).lastrowid
            return f'Local crew objective #{ident} planned; no game action.'
        if verb=='/crew-objective-state' and len(args)==2:
            if not re.fullmatch(r'[1-9][0-9]{0,17}',args[0]):raise ValueError('Invalid objective ID.')
            ident=int(args[0]);state=args[1]
            old=db.execute('SELECT state FROM crew_objectives WHERE id=?',(ident,)).fetchone()
            if not old or state not in TRANSITIONS.get(old[0],()):raise ValueError('Invalid objective transition.')
            db.execute('UPDATE crew_objectives SET state=?,updated=? WHERE id=?',(state,time.time(),ident))
            return f'Local crew objective #{ident} marked {state}.'
        if verb=='/crew-objectives' and not args:
            rows=db.execute('SELECT id,title,role,state FROM crew_objectives ORDER BY id DESC LIMIT 100').fetchall()
            return 'Local crew objectives (manual; latest 100):\n'+('\n'.join(f'#{i} | {title} | {role} | {state}' for i,title,role,state in rows) or 'None.')
    raise ValueError('Use /crew-objective-add title | role, /crew-objective-state ID | active/done/cancelled, or /crew-objectives.')
