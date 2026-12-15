"""Opt-in authenticated encrypted crew board exchange; no listener or cloud account.
A shared key authenticates group membership, not individual identity. Never merges into local crew.
"""
import base64
import binascii
import json
import time
from pathlib import Path
from .core import strict_small_json
from .operations import label, tables as plan_tables
from .fleet_tools import tables, stamp

MAX_PACKET=256*1024
TTL=3600


def generate_key():
    from cryptography.fernet import Fernet
    return Fernet.generate_key().decode('ascii')


def decode_key(key):
    if not isinstance(key,str) or len(key)!=44:
        raise ValueError('Expected a canonical 44-character key.')
    try:
        raw=base64.b64decode(key,altchars=b'-_',validate=True)
    except (ValueError,binascii.Error) as exc:
        raise ValueError('Invalid key encoding.') from exc
    if len(raw)!=32 or base64.urlsafe_b64encode(raw).decode('ascii')!=key:
        raise ValueError('Expected a canonical 32-byte key.')
    return raw


def cipher(key):
    from cryptography.fernet import Fernet
    decode_key(key)
    return Fernet(key.encode('ascii'))


def export_board(kb,path,key,sender):
    sender=label(sender)
    with kb.connect() as db:
        plan_tables(db);tables(db)
        rows=db.execute('SELECT c.role,c.player,r.state,r.observed FROM plan_crew c LEFT JOIN crew_readiness r ON r.role=c.role AND r.player=c.player ORDER BY c.role').fetchall()
    if len(rows)>100:raise ValueError('Crew limit exceeded.')
    packet={'format':'sc-copilot-encrypted-crew-v1','sender':sender,'created':time.time(),'crew':[dict(zip(('role','player','state','observed'),r)) for r in rows]}
    token=cipher(key).encrypt(json.dumps(packet,ensure_ascii=False,allow_nan=False).encode())
    if len(token)>MAX_PACKET:raise ValueError('Crew packet too large.')
    with Path(path).open('xb') as f:f.write(token)
    return 'Encrypted crew snapshot exported. Transfer file and shared key through separate trusted channels; any key holder can impersonate a group member.'


def receive_board(kb,path,key):
    from cryptography.fernet import InvalidToken
    with Path(path).open('rb') as f:token=f.read(MAX_PACKET+1)
    if len(token)>MAX_PACKET:raise ValueError('Crew packet too large.')
    try:packet=strict_small_json(cipher(key).decrypt(token,ttl=TTL).decode("utf-8"))
    except (InvalidToken,UnicodeError,ValueError,RecursionError) as e:raise ValueError('Invalid, expired or unauthenticated crew packet.') from e
    if not isinstance(packet,dict) or packet.get('format')!='sc-copilot-encrypted-crew-v1':raise ValueError('Invalid crew format.')
    if not isinstance(packet.get('sender'),str):raise ValueError('Invalid sender.')
    sender=label(packet['sender']); created=packet.get('created'); now=time.time()
    if type(created) not in (int,float) or not now-TTL<=created<=now+60:raise ValueError('Crew packet timestamp outside allowed window.')
    crew=packet.get('crew');seen=set();clean=[]
    if not isinstance(crew,list) or len(crew)>100:raise ValueError('Invalid crew rows.')
    for row in crew:
        if not isinstance(row,dict) or not isinstance(row.get('role'),str) or not isinstance(row.get('player'),str):raise ValueError('Invalid crew row.')
        role,player=label(row['role']),label(row['player']); state,t=row.get('state'),row.get('observed')
        if role.casefold() in seen or state not in (None,'ready','busy','offline') or (state is None)!=(t is None) or (t is not None and (type(t) not in (int,float) or not 0<=t<=now+60)):raise ValueError('Invalid readiness.')
        seen.add(role.casefold());clean.append(dict(role=role,player=player,state=state,observed=t))
    with kb.connect() as db:
        db.execute('CREATE TABLE IF NOT EXISTS remote_crew (sender TEXT PRIMARY KEY COLLATE NOCASE, created REAL NOT NULL, body TEXT NOT NULL)')
        db.execute('BEGIN IMMEDIATE')
        previous=db.execute('SELECT created FROM remote_crew WHERE sender=?',(sender,)).fetchone()
        if previous and created<=previous[0]:raise ValueError('Replay or older crew snapshot rejected.')
        if not previous and db.execute('SELECT count(*) FROM remote_crew').fetchone()[0]>=100:raise ValueError('Remote board limit reached.')
        db.execute('INSERT OR REPLACE INTO remote_crew VALUES (?,?,?)',(sender,created,json.dumps(clean,ensure_ascii=False,allow_nan=False)))
    return f'Authenticated group-key snapshot received from declared sender {sender}. Remote records separate from local crew. Individual identity not verified.'


def remote_boards(kb):
    with kb.connect() as db:
        db.execute('CREATE TABLE IF NOT EXISTS remote_crew (sender TEXT PRIMARY KEY COLLATE NOCASE, created REAL NOT NULL, body TEXT NOT NULL)')
        rows=db.execute('SELECT sender,created,body FROM remote_crew ORDER BY sender').fetchall()
    now=time.time();lines=['Remote crew boards; group-key authenticated, manually declared; no live game state.']
    for sender,created,body in rows:
        lines.append(f'{sender}: {stamp(created)}')
        if now-created>TTL:lines.append('Expired; readiness unknown.');continue
        if created>now:lines.append('Future timestamp; review clock before trusting board.');continue
        for r in json.loads(body):
            observed=r.get("observed")
            state=r["state"] if observed is not None and 0<=now-observed<=TTL else None
            lines.append(f"{r['role']}: {r['player']} — {state or 'unknown'}")
    return '\n'.join(lines if rows else lines+['No remote boards.'])
