"""Explicit one-shot LAN transfer of encrypted, individually signed crew packets.
Public keys must be pinned out of band. No discovery, background listener or cloud.
"""
import base64, hashlib, ipaddress, json, socket, struct, time
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey,Ed25519PublicKey
from cryptography.hazmat.primitives import serialization
from cryptography.exceptions import InvalidSignature
from cryptography.fernet import InvalidToken
from .crew_secure import cipher,MAX_PACKET,TTL,decode_key
from .core import strict_small_json
from .operations import label,tables as plan_tables
from .fleet_tools import tables

PORT=29423
BOARD_DOMAIN=b'SC-COPILOT-CREW-BOARD-V2\x00'

def signed_body(body,group):
    # Bind the signature to its protocol and group, not just to the JSON bytes.
    return BOARD_DOMAIN+hashlib.sha256(dec(group)).digest()+body

def enc(b):return base64.urlsafe_b64encode(b).decode('ascii')
def dec(s):return decode_key(s)

def identity():
    key=Ed25519PrivateKey.generate()
    return enc(key.private_bytes(serialization.Encoding.Raw,serialization.PrivateFormat.Raw,serialization.NoEncryption())),enc(key.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw))

def packet(kb,private,group,sender,*,share_objectives=False):
    key=Ed25519PrivateKey.from_private_bytes(dec(private));sender=label(sender)
    with kb.connect() as db:
        plan_tables(db);tables(db)
        rows=db.execute('SELECT c.role,c.player,r.state,r.observed FROM plan_crew c LEFT JOIN crew_readiness r ON r.role=c.role AND r.player=c.player ORDER BY c.role LIMIT 101').fetchall()
        objectives=None
        if share_objectives:
            from .crew_objectives import snapshot
            objectives=snapshot(db)
    if len(rows)>100:raise ValueError('Crew limit reached')
    payload={'sender':sender,'created':time.time(),'crew':rows}
    if objectives is not None:
        if len(objectives)>50:raise ValueError('Shared objective limit reached')
        payload['objectives']=objectives
    body=json.dumps(payload,ensure_ascii=False,allow_nan=False).encode()
    token=cipher(group).encrypt(key.sign(signed_body(body,group))+body)
    if len(token)>MAX_PACKET:raise ValueError('Packet too large')
    return token

def accept(kb,token,group,public):
    if not isinstance(token,bytes) or len(token)>MAX_PACKET:raise ValueError('Invalid packet size')
    rawkey=dec(public)
    try:
        raw=cipher(group).decrypt(token,ttl=TTL)
        Ed25519PublicKey.from_public_bytes(rawkey).verify(raw[:64],signed_body(raw[64:],group))
        body=strict_small_json(raw[64:].decode("utf-8"))
    except (InvalidSignature,InvalidToken,ValueError,UnicodeError,RecursionError) as exc:raise ValueError('Invalid signature, key, or expired packet') from exc
    if not isinstance(body,dict) or set(body) not in ({'sender','created','crew'},{'sender','created','crew','objectives'}):raise ValueError('Invalid packet')
    if not isinstance(body['sender'],str):raise ValueError('Invalid sender')
    sender=label(body['sender']);created=body['created'];now=time.time()
    if type(created) not in (int,float) or not now-TTL<=created<=now+60:raise ValueError('Invalid timestamp')
    crew=body['crew'];seen=set();clean=[]
    if not isinstance(crew,list) or len(crew)>100:raise ValueError('Invalid crew')
    for row in crew:
        if not isinstance(row,list) or len(row)!=4:raise ValueError('Invalid row')
        role,player,state,observed=row
        if not isinstance(role,str) or not isinstance(player,str):raise ValueError('Invalid crew identity')
        role,player=label(role),label(player)
        if role.casefold() in seen or state not in (None,'ready','busy','offline') or (state is None)!=(observed is None) or (observed is not None and (type(observed) not in (int,float) or not 0<=observed<=now+60)):raise ValueError('Invalid readiness')
        seen.add(role.casefold());clean.append([role,player,state,observed])
    from .crew_objectives import validate,tables as objective_tables
    objectives=validate(body['objectives'],now) if 'objectives' in body else None
    fingerprint=hashlib.sha256(rawkey).hexdigest()
    with kb.connect() as db:
        db.execute('CREATE TABLE IF NOT EXISTS signed_peers (fingerprint TEXT PRIMARY KEY, sender TEXT, created REAL, body TEXT)')
        db.execute('BEGIN IMMEDIATE')
        old=db.execute('SELECT created FROM signed_peers WHERE fingerprint=?',(fingerprint,)).fetchone()
        if old and old[0]>=created:raise ValueError('Replay or older packet')
        if not old and db.execute('SELECT count(*) FROM signed_peers').fetchone()[0]>=100:raise ValueError('Peer limit reached')
        db.execute('INSERT OR REPLACE INTO signed_peers VALUES (?,?,?,?)',(fingerprint,sender,created,json.dumps(clean,ensure_ascii=False,allow_nan=False)))
        objective_tables(db)
        if objectives is None:db.execute('DELETE FROM peer_objectives WHERE fingerprint=?',(fingerprint,))
        else:db.execute('INSERT OR REPLACE INTO peer_objectives VALUES (?,?,?)',(fingerprint,created,json.dumps(objectives,ensure_ascii=False,allow_nan=False)))
    return f'Received signed crew board from {sender} (key {fingerprint[:16]}). Pinned key authenticated; declared name and game state are not verified.'


def objective_overlaps(local,remote):
    """Compare exact normalized titles, never sender-local numeric IDs."""
    from collections import defaultdict
    grouped=defaultdict(list)
    for source,rows in [('Local',local)]+remote:
        for ident,title,role,state,_ in rows:
            grouped[title.strip().casefold()].append((source,ident,title,role,state))
    findings=[]
    for key,entries in sorted(grouped.items()):
        if len({e[0] for e in entries})<2:continue
        roles={e[3].strip().casefold() for e in entries}
        states={e[4] for e in entries}
        reasons=[]
        if len(roles)>1:reasons.append('role disagreement')
        if len(states)>1:reasons.append('state disagreement')
        findings.append((entries,reasons))
    return findings


def overlap_report(local,remote):
    findings=objective_overlaps(local,remote)
    if not findings:return []
    lines=['Potential shared objective overlaps (exact title match across sources; identity not established):']
    for entries,reasons in sorted(findings,key=lambda f:(not bool(f[1]),f[0][0][2].casefold()))[:20]:
        lines.append(f"  {entries[0][2]}: "+(', '.join(reasons) or 'matching role/state declarations')+f'; {len(entries)} open declarations.')
        lines.extend(f'    {source} #{ident}: {role} | {state}' for source,ident,_,role,state in entries[:8])
        if len(entries)>8:lines.append(f'    {len(entries)-8} additional declarations omitted.')
    if len(findings)>20:lines.append(f'{len(findings)-20} additional title groups omitted.')
    lines.append('Review with crew; equal titles can refer to different tasks. No merging, completion inference or assignment changes.')
    return lines


def boards(kb):
    with kb.connect() as db:
        db.execute('CREATE TABLE IF NOT EXISTS signed_peers (fingerprint TEXT PRIMARY KEY, sender TEXT, created REAL, body TEXT)')
        from .crew_objectives import tables as objective_tables
        objective_tables(db)
        rows=db.execute('SELECT s.fingerprint,s.sender,s.created,s.body,o.body FROM signed_peers s LEFT JOIN peer_objectives o ON o.fingerprint=s.fingerprint AND o.created=s.created ORDER BY s.sender,s.fingerprint LIMIT 100').fetchall()
        local=db.execute("SELECT id,title,role,state,updated FROM crew_objectives WHERE state IN ('planned','active') ORDER BY id LIMIT 50").fetchall()
    now=time.time();remote=[]
    lines=['Signed peer boards (separate from local assignments):']
    for fp,sender,created,body,objectives in rows:
        lines.append(f'{sender} [{fp[:16]}]')
        if now-created>TTL:lines.append('Expired; readiness unknown');continue
        if created>now:lines.append('Future timestamp; review clock before trusting board');continue
        # A recently transmitted board does not refresh old readiness observations.
        for role,player,state,observed in json.loads(body):
            fresh = observed is not None and 0 <= now-observed <= TTL
            lines.append(f'{role}: {player} — {state if state and fresh else "unknown (no fresh readiness observation)"}')
        if objectives is not None:
            lines.append('Shared open objectives (peer declarations only):')
            items=json.loads(objectives)
            lines.extend(f'#{ident} {title} | {role} | {state}' for ident,title,role,state,_ in items)
            remote.append((f'{sender} [{fp}]', [r for r in items if r[4]<=now]))
    lines.extend(overlap_report(local,remote))
    return '\n'.join(lines if rows else lines+['No peer boards.'])

def purge_expired(kb):
    """Remove expired received board contents, not local crew or active replay state."""
    cutoff=time.time()-TTL
    with kb.connect() as db:
        db.execute('PRAGMA secure_delete=ON')
        db.execute('BEGIN IMMEDIATE')
        existing={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        signed=group=objectives=0
        if 'peer_objectives' in existing:
            objectives=db.execute('DELETE FROM peer_objectives WHERE created<?',(cutoff,)).rowcount
        if 'signed_peers' in existing:
            signed=db.execute('DELETE FROM signed_peers WHERE created<?',(cutoff,)).rowcount
        if 'remote_crew' in existing:
            group=db.execute('DELETE FROM remote_crew WHERE created<?',(cutoff,)).rowcount
    return f'Expired received records removed: {signed} signed boards, {group} group-key boards, {objectives} objective snapshots. Active boards and local crew retained. Existing backups unaffected.'


def address(host):
    ip=ipaddress.IPv4Address(host)
    if not (ip.is_loopback or any(ip in ipaddress.IPv4Network(n) for n in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16'))):raise ValueError('Use a specific private IPv4 or loopback address')
    if ip.is_unspecified or ip==ipaddress.IPv4Address('255.255.255.255'):raise ValueError('Use a specific host address')
    return str(ip)

def validate_port(port):
    if type(port) is not int or not 1<=port<=65535:raise ValueError('Port must be 1–65535.')
    return port

def read_exact(sock,n,deadline):
    out=bytearray()
    while len(out)<n:
        remaining=deadline-time.monotonic()
        if remaining<=0:raise TimeoutError('Receive deadline exceeded')
        sock.settimeout(remaining);chunk=sock.recv(n-len(out))
        if not chunk:raise ValueError('Truncated packet')
        out.extend(chunk)
    return bytes(out)

ACK_DOMAIN=b'SC-COPILOT-CREW-RECEIPT-V1\x00'


def receipt(token,private):
    return Ed25519PrivateKey.from_private_bytes(dec(private)).sign(ACK_DOMAIN+hashlib.sha256(token).digest())


def verify_receipt(token,signature,public):
    try:Ed25519PublicKey.from_public_bytes(dec(public)).verify(signature,ACK_DOMAIN+hashlib.sha256(token).digest())
    except InvalidSignature as exc:raise ValueError('Receiver receipt signature invalid; acceptance unconfirmed.') from exc


def send(host,token,port=PORT,*,receiver_public=None):
    if not isinstance(token,bytes) or not 0<len(token)<=MAX_PACKET:raise ValueError('Invalid packet size')
    validate_port(port)
    if receiver_public is not None:dec(receiver_public)
    with socket.create_connection((address(host),port),timeout=10) as s:
        s.sendall(struct.pack('!I',len(token))+token)
        if receiver_public is not None:
            try:verify_receipt(token,read_exact(s,64,time.monotonic()+10),receiver_public)
            except (OSError,ValueError) as exc:return 'Packet sent; signed acceptance unconfirmed: '+str(exc)
            return 'Signed receipt verified for this exact packet from pinned receiver key. Remote board acceptance reported, not game state.'
    return 'Encrypted packet transmitted; receiver acceptance is not confirmed.'

def receive(kb,host,group,public,port=PORT,timeout=20,*,receiver_private=None):
    # Validate key inputs before opening the listener.
    cipher(group);dec(public);validate_port(port)
    if type(timeout) not in (int,float) or not 0<timeout<=600:raise ValueError('Listener timeout must be within 600 seconds.')
    if receiver_private is not None:dec(receiver_private)
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as listener:
        listener.settimeout(timeout);listener.bind((address(host),port));listener.listen(1)
        conn,_=listener.accept()
        with conn:
            deadline=time.monotonic()+10
            n=struct.unpack('!I',read_exact(conn,4,deadline))[0]
            if not 0<n<=MAX_PACKET:raise ValueError('Invalid packet size')
            token=read_exact(conn,n,deadline)
            result=accept(kb,token,group,public)
            if receiver_private is not None:
                try:conn.sendall(receipt(token,receiver_private))
                except OSError:return result+' Receipt delivery failed.'
                return result+' Signed receipt transmitted.'
            return result
