"""Local dashboards and explicit, verified SQLite backup/restore."""
import os
import sqlite3
import tempfile
import time
from pathlib import Path
from contextlib import closing
from .completion import mission_tables
from .fleet_tools import tables
from .release import sha256_file

LIMIT=2*1024**3


def dashboard_matches(row,query):
    """Case-insensitive AND search across displayed cells; no SQL or remote request."""
    terms=query.casefold().split()
    text=' '.join(str(value).casefold() for value in row)
    return all(term in text for term in terms)


def dashboard(kb, section):
    with kb.connect() as db:
        if section in ('Knowledge freshness','Market freshness'):
            from .freshness import knowledge,market
            db.execute('BEGIN')
            return knowledge(db) if section=='Knowledge freshness' else market(db)
        if section in ('Crew readiness','Crew objectives'):
            from .crew_objectives import objective_readiness,readiness_label
            db.execute('BEGIN')
            now=time.time()
            readiness=objective_readiness(db,now)
            if section=='Crew readiness':
                headers=('Local role','Declared readiness','Review')
                if readiness is None:return headers,[('Roster limit exceeded','Unknown','Review full crew board')]
                return headers,[(role,state,readiness_label(role,readiness)) for role,state in sorted(readiness.items())]
            headers=('ID','Objective','Role','State','Readiness review')
            if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='crew_objectives'").fetchone():return headers,[]
            rows=db.execute("SELECT id,title,role,state FROM crew_objectives ORDER BY CASE state WHEN 'active' THEN 0 WHEN 'planned' THEN 1 ELSE 2 END,id DESC LIMIT 1000").fetchall()
            return headers,[(ident,title,role,state,readiness_label(role,readiness) if state in ('active','planned') else 'Closed objective') for ident,title,role,state in rows]
        if section=='Missions':
            mission_tables(db)
            return ('ID','Mission','Faction','State','Reward','Minutes'),db.execute('SELECT id,name,faction,state,reward,minutes FROM mission_board ORDER BY changed DESC LIMIT 1000').fetchall()
        if section=='Engineering':
            tables(db)
            return ('Ship','Component','Condition %','Threshold %','Reminder'),db.execute("SELECT ship,component,percent,threshold,CASE WHEN percent<=threshold THEN 'Review' ELSE 'None' END FROM conditions ORDER BY ship,component LIMIT 1000").fetchall()
        if section=='Pledges':
            tables(db)
            return ('Pledge','Currency','Paid','Status'),db.execute('SELECT name,currency,paid,status FROM pledges ORDER BY name LIMIT 1000').fetchall()
        if section=='Fleet':
            db.execute('CREATE TABLE IF NOT EXISTS hangar (id INTEGER PRIMARY KEY, name TEXT NOT NULL, location TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS inventory (name TEXT PRIMARY KEY COLLATE NOCASE, quantity INTEGER NOT NULL CHECK(quantity>0))')
            from .location_inventory import rows
            fleet = db.execute("SELECT 'Ship',name,location FROM hangar ORDER BY name LIMIT 1000").fetchall()
            fleet.extend(('Inventory',item,f'{place} · {qty}') for place,item,qty,_ in rows(db))
            return ('Kind','Name','Location / quantity'),fleet[:1000]
        if section=='Loadout comparisons':
            import json
            from .joint_loadout import tables as joint_tables
            joint_tables(db); rows=[]
            for name,body in db.execute('SELECT name,body FROM joint_plans ORDER BY name LIMIT 100'):
                r=json.loads(body);a,b=r['stock'],r['candidate']
                for metric,stock,candidate in [('Power generation',a[0],b[0]),('Power demand',a[1],b[1]),('Power margin',a[0]-a[1],b[0]-b[1]),('Coolant generation',a[2],b[2]),('Coolant demand',a[3],b[3]),('Coolant margin',a[2]-a[3],b[2]-b[3]),('Eligible shield regeneration',r['eligible_stock_shield'][0],r['eligible_stock_shield'][0]+r['delta'][6]),('Eligible shield capacity',r['eligible_stock_shield'][1],r['eligible_stock_shield'][1]+r['delta'][7])]:
                    rows.append((name,r['ship'],r['version'],metric,round(stock,6),round(candidate,6),round(candidate-stock,6)))
                for port in r['ports']:
                    rows.append((name,r['ship'],r['version'],port['port'],port['stock'],port['item'],'Change' if port['changed'] else 'Stock'))
                if r['excluded']:rows.append((name,r['ship'],r['version'],'Excluded ports',', '.join(r['excluded']),'Held unchanged','Unknown'))
            return ('Saved plan','Ship','Historical snapshot','Metric / port','Stock','Candidate','Delta'),rows[:1000]
        if section=='Custom configurations':
            from .configurations import tables as config_tables
            config_tables(db)
            return ('Configuration','Ship','Saved snapshot','Validation fingerprint'),db.execute('SELECT name,ship,version,fingerprint FROM recursive_configurations ORDER BY name LIMIT 100').fetchall()
        if section=='Knowledge':
            return ('Category','Version','Rows'),db.execute('SELECT category,version,count(*) FROM records GROUP BY category,version ORDER BY category,version LIMIT 1000').fetchall()
        raise ValueError('Unknown dashboard')


def validate_db(db):
    """Validate supported core schema and optional privacy tables on a staged copy."""
    import re
    db.execute('PRAGMA trusted_schema=OFF')
    # SQLite itself identifies virtual tables; textual CREATE-prefix checks can
    # miss valid alternate formatting such as embedded SQL comments.
    types={name:kind for schema,name,kind,*_ in db.execute('PRAGMA table_list') if schema=='main'}
    if types.get('records')!='virtual' or types.get('history')!='table':
        raise ValueError('Not a recognized Nexus database')
    if any(kind=='virtual' and name!='records' for name,kind in types.items()) or db.execute("SELECT 1 FROM sqlite_master WHERE type IN ('trigger','view') LIMIT 1").fetchone():
        raise ValueError('Unexpected executable database schema (trigger, view or virtual table)')
    schema=dict(db.execute("SELECT name,sql FROM sqlite_master WHERE name IN ('records','history')"))
    canonical=re.sub(r'\s+','',(schema.get('records') or '').lower()).rstrip(';')
    if canonical!='createvirtualtablerecordsusingfts5(category,name,body,sourceunindexed,versionunindexed)':
        raise ValueError('Unexpected knowledge index schema')
    if [r[1] for r in db.execute('PRAGMA table_info(records)')]!=['category','name','body','source','version']:
        raise ValueError('Unexpected knowledge columns')
    # Old backups may omit these optional tables, but present tables must match
    # the privacy/session contract, including no hidden/generated columns.
    for table,expected in [('history',['id','question','answer']),('preferences',['key','value']),('conversation_scope',['id','floor']),('memory_generation',['id','token'])]:
        if table not in types and table!='history':continue
        columns=db.execute('PRAGMA table_xinfo('+table+')').fetchall()
        if types.get(table)!='table' or [r[1] for r in columns]!=expected or any(r[6]!=0 for r in columns) or columns[0][5]!=1:
            raise ValueError('Unexpected database schema: '+table)
    if 'preferences' in types:
        if db.execute("SELECT 1 FROM preferences WHERE key='private' AND (value IS NULL OR value NOT IN ('on','off')) LIMIT 1").fetchone():
            raise ValueError('Invalid restored privacy preference')
    if 'conversation_scope' in types:
        if db.execute("SELECT 1 FROM conversation_scope WHERE id IS NULL OR id<>1 OR typeof(floor)<>'integer' OR floor<0 LIMIT 1").fetchone():
            raise ValueError('Invalid restored conversation scope')
    if 'memory_generation' in types:
        for ident,token in db.execute('SELECT id,token FROM memory_generation'):
            if ident!=1 or not isinstance(token,str) or not re.fullmatch(r'[0-9a-f]{32}',token):
                raise ValueError('Invalid restored memory generation')
    if db.execute('PRAGMA quick_check').fetchall()!=[('ok',)]:raise ValueError('SQLite integrity check failed')


def backup(kb,path):
    path=Path(path).resolve()
    if path.exists() or path==kb.path.resolve():raise ValueError('Choose a new backup filename')
    fd,tmp=tempfile.mkstemp(prefix='.copilot-backup-',dir=path.parent);os.close(fd)
    try:
        with kb.connect() as source, closing(sqlite3.connect(tmp)) as dest:
            if source.execute('PRAGMA page_count').fetchone()[0]*source.execute('PRAGMA page_size').fetchone()[0]>LIMIT:raise ValueError('Database exceeds backup limit')
            source.backup(dest);validate_db(dest)
        digest=sha256_file(tmp)
        # Exclusive creation prevents overwriting an existing backup even in a race.
        os.link(tmp,path)
        return f'Complete local database backup saved. SHA-256: {digest}. Contains private player records and conversations; keep it protected.'
    finally:Path(tmp).unlink(missing_ok=True)


def stage_verified_backup(path,expected,destination):
    import hashlib,re
    path=Path(path);destination=Path(destination)
    if path.stat().st_size>LIMIT or not re.fullmatch(r'[a-fA-F0-9]{64}',expected or ''):
        raise ValueError('Trusted SHA-256 and backup within size limit required')
    h=hashlib.sha256();total=0
    with path.open('rb') as s,destination.open('xb') as d:
        for chunk in iter(lambda:s.read(1024**2),b''):
            total+=len(chunk)
            if total>LIMIT:raise ValueError('Backup exceeds limit')
            h.update(chunk);d.write(chunk)
    if h.hexdigest()!=expected.lower():raise ValueError('Backup checksum mismatch')


def inspect_backup(kb,path,expected):
    """Verify a staged copy without replacing live data or revealing record contents."""
    path=Path(path).resolve()
    if path==kb.path.resolve():raise ValueError('Select a separate backup')
    with tempfile.TemporaryDirectory(dir=kb.path.parent) as temp:
        copy=Path(temp)/'verified.sqlite'
        stage_verified_backup(path,expected,copy)
        with closing(sqlite3.connect(copy)) as db:
            validate_db(db)
            db.execute('BEGIN IMMEDIATE')
            try:
                db.execute("INSERT INTO records(records) VALUES('integrity-check')")
                knowledge=db.execute('SELECT count(*) FROM records').fetchone()[0]
                history=db.execute('SELECT count(*) FROM history').fetchone()[0]
            finally:db.rollback()
    return f'Backup checksum, schema, quick_check and FTS5 integrity-check passed. {knowledge} knowledge records; {history} conversation exchanges. No live data changed. Hash is not publisher authentication.'


def recovery_copy(kb,path,expected,destination):
    """Export a separately verified recovery DB; never open or overwrite the live DB."""
    path=Path(path).resolve();destination=Path(destination).resolve()
    if destination in (path,kb.path.resolve()) or destination.exists():
        raise ValueError('Choose a new recovery filename outside the live database.')
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        copy=Path(temp)/'verified.sqlite'
        stage_verified_backup(path,expected,copy)
        with closing(sqlite3.connect(copy)) as db:
            validate_db(db)
            db.execute('BEGIN IMMEDIATE')
            try:db.execute("INSERT INTO records(records) VALUES('integrity-check')")
            finally:db.rollback()
        digest=sha256_file(copy)
        os.link(copy,destination)
    return f'Separate verified recovery copy created. SHA-256: {digest}. Live database unchanged. Contains private data; protect this file.'


def restore(kb,path,expected):
    path=Path(path).resolve()
    if path==kb.path.resolve():raise ValueError('Invalid backup source')
    with tempfile.TemporaryDirectory(dir=kb.path.parent) as temp:
        copy=Path(temp)/'verified.sqlite'
        stage_verified_backup(path,expected,copy)
        with closing(sqlite3.connect(copy)) as source:
            validate_db(source)
            source.execute('BEGIN IMMEDIATE')
            try:source.execute("INSERT INTO records(records) VALUES('integrity-check')")
            finally:source.rollback()
            # A restored backup must never revive an old in-flight answer token.
            from .memory_state import advance
            with source:
                source.execute('BEGIN IMMEDIATE')
                advance(source)
            # Preserve a recoverable copy before replacing current state.
            recovery=kb.path.with_name('pre-restore-'+str(time.time_ns())+'.sqlite')
            report=backup(kb,recovery)
            with kb.connect() as dest:source.backup(dest)
            from .superseded import ensure
            with kb.connect() as db:ensure(db)
        return f'Database restored from verified backup. Previous database saved as {recovery.name}. {report} Restart application to reload preferences.'


def process_memory_bytes():
    """Current app resident/working-set bytes when the OS exposes them, else None."""
    import sys
    try:
        if sys.platform=='win32':
            import ctypes
            from ctypes import wintypes
            class Counters(ctypes.Structure):
                _fields_=[('cb',wintypes.DWORD),('PageFaultCount',wintypes.DWORD)]+[(name,ctypes.c_size_t) for name in ('PeakWorkingSetSize','WorkingSetSize','QuotaPeakPagedPoolUsage','QuotaPagedPoolUsage','QuotaPeakNonPagedPoolUsage','QuotaNonPagedPoolUsage','PagefileUsage','PeakPagefileUsage')]
            handle=ctypes.windll.kernel32.GetCurrentProcess;handle.restype=wintypes.HANDLE
            query=ctypes.windll.psapi.GetProcessMemoryInfo;query.argtypes=[wintypes.HANDLE,ctypes.POINTER(Counters),wintypes.DWORD];query.restype=wintypes.BOOL
            counters=Counters();counters.cb=ctypes.sizeof(counters)
            return int(counters.WorkingSetSize) if query(handle(),ctypes.byref(counters),counters.cb) else None
        if sys.platform.startswith('linux'):
            with open('/proc/self/status',encoding='ascii') as f:
                for line in f:
                    if line.startswith('VmRSS:'):return int(line.split()[1])*1024
    except (OSError,AttributeError,ValueError):pass
    return None


def performance_report():
    import shutil,sys
    from .resources import system_cpu,nvidia_gpus
    from .core import DATA,available_memory_bytes
    available=available_memory_bytes()
    system_memory=f'{available/1024**3:.2f} GiB' if available is not None else 'unknown'
    total_cpu=system_cpu()
    system_cpu_text=f'{total_cpu:.1f}%' if total_cpu is not None else 'unknown'
    gpus=nvidia_gpus()
    gpu_text='; '.join(f'GPU {i}: {util:.1f}% utilization, {used:.0f}/{total:.0f} MiB VRAM' for i,util,used,total in gpus) or 'unavailable (supported NVIDIA utility not found or query failed)'
    free=shutil.disk_usage(DATA).free
    rss=process_memory_bytes();memory=f'{rss/1024**2:.2f} MiB' if rss is not None else 'unknown'
    start=time.monotonic();cpu=time.process_time();time.sleep(.25)
    elapsed=time.monotonic()-start;used=max(0,time.process_time()-cpu)
    return (f'Nexus process CPU time: {time.process_time():.2f}s; sampled CPU: {used/elapsed*100:.2f}% of one logical core over {elapsed:.2f}s; current process resident memory: {memory}; logical CPUs: {os.cpu_count()}; data drive free: {free/1024**3:.2f} GiB. Platform: {sys.platform}. System-wide available physical RAM: {system_memory}. System CPU: {system_cpu_text}. NVIDIA GPU: {gpu_text}. App CPU/RSS sample covers only this process; device metrics are not attributed to Ollama or the game. Optional resource guard may downgrade the selected AI mode per request.')
