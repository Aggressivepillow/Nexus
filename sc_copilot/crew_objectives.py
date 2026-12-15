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



def objective_readiness(db,now):
    """Join only local role declarations; never use peer data as local readiness."""
    from .fleet_tools import CREW_READINESS_MAX_AGE
    from collections import defaultdict
    existing={n for n, in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if 'plan_crew' not in existing:return {}
    if 'crew_readiness' in existing:
        rows=db.execute('SELECT c.role,r.state,r.observed FROM plan_crew c LEFT JOIN crew_readiness r ON c.role=r.role AND c.player=r.player ORDER BY c.role LIMIT 101').fetchall()
    else:
        rows=[(r,None,None) for r, in db.execute('SELECT role FROM plan_crew ORDER BY role LIMIT 101')]
    if len(rows)>100:return None
    grouped=defaultdict(list)
    for role,state,observed in rows:
        fresh=(type(observed) in (int,float) and math.isfinite(observed) and 0<=now-observed<=CREW_READINESS_MAX_AGE)
        grouped[role.casefold()].append(state if fresh and state in ('ready','busy','offline') else 'unknown')
    return {role:states[0] if len(states)==1 else 'ambiguous' for role,states in grouped.items()}


def readiness_label(role,readiness):
    if readiness is None:return 'role review withheld (crew roster exceeds review limit)'
    state=readiness.get(role.casefold())
    return {'ready':'role manually reported ready; verify now',
            'busy':'role manually reported busy',
            'offline':'role manually reported offline',
            'unknown':'role readiness unknown or stale',
            'ambiguous':'ambiguous local role assignments',
            None:'no local role assignment'}.get(state,'role readiness unknown')



def operation_briefing(kb,now=None):
    """Read-only local operation summary; peer overlap is advisory, never merged."""
    from collections import Counter
    from .crew_peer import objective_overlaps
    from .crew_secure import TTL
    now=time.time() if now is None else now
    with kb.connect() as db:
        db.execute('BEGIN')
        existing={n for n, in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        local=db.execute("SELECT id,title,role,state,updated FROM crew_objectives WHERE state IN ('planned','active') ORDER BY CASE state WHEN 'active' THEN 0 ELSE 1 END,id LIMIT 51").fetchall() if 'crew_objectives' in existing else []
        if len(local)>50:raise ValueError('Open objective review exceeds 50 records.')
        readiness=objective_readiness(db,now)
        peers=[]
        if 'signed_peers' in existing and 'peer_objectives' in existing:
            peers=db.execute('SELECT s.fingerprint,s.created,o.body FROM signed_peers s LEFT JOIN peer_objectives o ON o.fingerprint=s.fingerprint AND o.created=s.created ORDER BY s.fingerprint LIMIT 101').fetchall()
        if len(peers)>100:raise ValueError('Peer review exceeds 100 records.')
    fresh=[(fp,body) for fp,created,body in peers if 0<=now-created<=TTL]
    remote=[(fp,[r for r in json.loads(body) if r[4]<=now]) for fp,body in fresh if body is not None]
    overlaps=objective_overlaps(local,remote)
    disputes=sum(bool(reasons) for _,reasons in overlaps)
    statuses=Counter((readiness.get(r[2].casefold(),'unassigned') if readiness is not None else 'withheld') for r in local)
    active=sum(r[3]=='active' for r in local)
    lines=['Crew operational briefing — local manual records and separate signed peer declarations.',
           f'Local open objectives: {len(local)} ({active} active, {len(local)-active} planned).',
           'Local objective role coverage: '+(', '.join(f'{k} {v}' for k,v in sorted(statuses.items())) or 'none')+'.',
           f'Signed peer boards: {len(fresh)}/{len(peers)} within time window; {len(remote)} include objective snapshots.',
           f'Potential cross-source title overlaps: {len(overlaps)}; role/state disagreements: {disputes}.']
    if not local:lines.append('No local open objectives; operational coverage is unknown.')
    elif statuses.get('ready',0)!=len(local):lines.append('REVIEW: one or more local objectives lack fresh ready role declarations.')
    else:lines.append('All open objectives have fresh ready role declarations; verify actual crew and simultaneous staffing.')
    if disputes:lines.append('REVIEW: resolve potential shared objective disagreements with crew.')
    priority={'offline':0,'busy':1,'ambiguous':2,'unassigned':3,'unknown':4,'withheld':5,'ready':6}
    ordered=sorted(local,key=lambda r:(priority.get(readiness.get(r[2].casefold(),'unassigned') if readiness is not None else 'withheld',5),r[3]!='active',r[0]))
    for ident,title,role,state,_ in ordered[:10]:
        lines.append(f'#{ident} {title} | {role} | {state} | {readiness_label(role,readiness)}')
    if len(local)>10:lines.append(f'{len(local)-10} additional local objectives; review /crew-objectives.')
    lines.append('Use the signed peer board to inspect individual overlaps. Matching titles do not prove task identity. No crew names, key material, live readiness, automatic merge or departure clearance.')
    return '\n'.join(lines)



def context_summary(kb,now=None):
    """Aggregate manual staffing coverage; exclude names, titles and peer content."""
    from collections import Counter
    now=time.time() if now is None else now
    if type(now) not in (int,float) or not math.isfinite(now):
        return ''
    with kb.connect() as db:
        db.execute('BEGIN')
        existing={n for n, in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if 'crew_objectives' not in existing:
            return ''
        rows=db.execute("SELECT role,state FROM crew_objectives WHERE state IN ('planned','active') LIMIT 51").fetchall()
        if not rows:
            return ''
        if len(rows)>50:
            return 'Manual crew objective coverage withheld: review limit exceeded.'
        readiness=objective_readiness(db,now)
    if readiness is None:
        return 'Manual crew objective coverage withheld: roster review limit exceeded.'
    counts=Counter(readiness.get(role.casefold(),'unassigned') for role,_ in rows)
    active=sum(state=='active' for _,state in rows)
    return (f'Manual crew plan: {len(rows)} open objectives, {active} active; '
            +', '.join(f'{key} {count}' for key,count in sorted(counts.items()))
            +'. Readiness is manually declared, not live; verify with crew before relying on coverage.')

def command(kb,verb,args):
    if verb=='/crew-operation-briefing':
        if args:raise ValueError('Crew operation briefing takes no arguments.')
        return operation_briefing(kb)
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
            readiness=objective_readiness(db,time.time())
            lines=['Local crew objectives (manual; latest 100):']
            for i,title,role,state in rows:
                line=f'#{i} | {title} | {role} | {state}'
                if state in ('planned','active'):line+=' | '+readiness_label(role,readiness)
                lines.append(line)
            if not rows:lines.append('None.')
            lines.append('Readiness uses only local role declarations within 15 minutes, not peer reports or live game state. Objective status is unchanged.')
            return '\n'.join(lines)
    raise ValueError('Use /crew-objective-add title | role, /crew-objective-state ID | active/done/cancelled, or /crew-objectives.')
