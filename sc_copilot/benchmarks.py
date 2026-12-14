"""Offline performance measurements; synthetic stress never opens the live database."""
import json
import math
import platform
import sqlite3
import statistics
import tempfile
import time
from pathlib import Path
from .core import Knowledge
from .desktop_tools import process_memory_bytes


def summarize(samples):
    if not samples or any(not math.isfinite(v) or v<0 for v in samples):
        raise ValueError('Invalid timing samples.')
    ordered=sorted(samples)
    return {'samples':len(ordered),'median_ms':round(statistics.median(ordered),3),
            'p95_ms':round(ordered[math.ceil(.95*len(ordered))-1],3),
            'max_ms':round(ordered[-1],3)}


def measure(operation,repeats):
    samples=[]
    for _ in range(repeats):
        start=time.perf_counter()
        operation()
        samples.append((time.perf_counter()-start)*1000)
    return summarize(samples)


def validate_repeats(repeats):
    if type(repeats) is not int or not 1<=repeats<=100:
        raise ValueError('Use 1–100 repetitions.')


def retrieval(kb,repeats=12):
    """Fixed queries only; report no names, paths, snippets or conversation contents."""
    validate_repeats(repeats)
    with kb.connect() as db:
        count=db.execute('SELECT count(*) FROM records').fetchone()[0]
        versions=db.execute("SELECT version FROM records WHERE category='ships' AND version IS NOT NULL AND version<>'' AND lower(version)<>'unknown' GROUP BY version ORDER BY count(*) DESC,version LIMIT 1").fetchone()
    if count>100000:raise ValueError('Benchmark supports at most 100,000 local records.')
    rss_before=process_memory_bytes()
    cpu=time.process_time();wall=time.perf_counter()
    queries=('shield regeneration','quantum drive','cargo capacity','Gladius')
    index=0
    def mixed():
        nonlocal index
        kb.search(queries[index%len(queries)])
        index+=1
    report={'records':count,'unfiltered':measure(mixed,repeats)}
    if versions:
        report['exact_patch_ship']=measure(lambda:kb.search('shield',category='ships',version=versions[0]),repeats)
    else:report['exact_patch_ship']=None
    report.update(cpu_seconds=round(time.process_time()-cpu,4),
                  wall_seconds=round(time.perf_counter()-wall,4),
                  rss_before_bytes=rss_before,rss_after_bytes=process_memory_bytes())
    return report


def soak(kb,cycles):
    """Bounded repeated read workload; not a timed multi-hour runtime acceptance."""
    if type(cycles) is not int or not 1<=cycles<=1000:raise ValueError('Use 1–1000 soak cycles.')
    queries=('shield regeneration','quantum drive','cargo capacity','Fixture 00001')
    samples=[];rss=[]
    start=time.perf_counter()
    for i in range(cycles):
        tick=time.perf_counter()
        for q in queries:kb.search(q)
        samples.append((time.perf_counter()-tick)*1000)
        if i%10==0 or i==cycles-1:
            value=process_memory_bytes()
            if value is not None:rss.append(value)
    with kb.connect() as db:
        if db.execute('PRAGMA quick_check').fetchall()!=[('ok',)]:raise ValueError('Post-soak database integrity failed.')
    window=max(1,min(10,cycles))
    return {'cycles':cycles,'queries':cycles*len(queries),'cycle_latency':summarize(samples),
            'first_window':summarize(samples[:window]),'last_window':summarize(samples[-window:]),
            'first_rss_bytes':rss[0] if rss else None,'last_rss_bytes':rss[-1] if rss else None,
            'max_rss_bytes':max(rss,default=None),'elapsed_seconds':round(time.perf_counter()-start,3),
            'integrity_ok':True,'scope':'Repeated SQLite workload, not GUI/AI/game soak or leak proof.'}


def synthetic(rows=20000,repeats=20,*,soak_cycles=0):
    validate_repeats(repeats)
    if type(soak_cycles) is not int or not 0<=soak_cycles<=1000:raise ValueError('Use 0–1000 soak cycles.')
    if type(rows) is not int or not 100<=rows<=50000:
        raise ValueError('Use 100–50,000 synthetic records.')
    with tempfile.TemporaryDirectory(prefix='sc-copilot-benchmark-') as temp:
        path=Path(temp)/'synthetic.sqlite'
        start=time.perf_counter();kb=Knowledge(path)
        create_ms=round((time.perf_counter()-start)*1000,3)
        start=time.perf_counter()
        with kb.connect() as db:
            def records():
                for i in range(rows):
                    name=f'Fixture {i:05d}'
                    category=('ships','locations','items_Shield')[i%3]
                    version=('fixture.10001','fixture.10002')[i%2]
                    body=json.dumps({'name':name,'uuid':str(i),'version':version,
                                     'description':'shield regeneration quantum drive cargo capacity synthetic fixture'})
                    yield category,name,body,'Synthetic fixture',version
            db.executemany('INSERT INTO records VALUES (?,?,?,?,?)',records())
        ingest_ms=round((time.perf_counter()-start)*1000,3)
        # Reopen uses a new connection and existing schema; not a cold OS or GUI startup.
        reopen=measure(lambda:Knowledge(path),min(5,repeats))
        result=retrieval(kb,repeats)
        if soak_cycles:result['soak']=soak(kb,soak_cycles)
        with kb.connect() as db:
            if db.execute('PRAGMA quick_check').fetchall()!=[('ok',)]:
                raise ValueError('Synthetic database integrity check failed.')
        result.update(format='sc-copilot-benchmark-v1',synthetic=True,create_ms=create_ms,
                      insert_ms=ingest_ms,reopen=reopen,db_bytes=path.stat().st_size,
                      platform=platform.system(),python=platform.python_version(),
                      sqlite=sqlite3.sqlite_version,integrity_ok=True)
        return result


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rows',type=int,default=20000)
    parser.add_argument('--repeats',type=int,default=20)
    parser.add_argument('--soak-cycles',type=int,default=0)
    parser.add_argument('--output',required=True)
    args=parser.parse_args()
    path=Path(args.output)
    if path.exists():raise SystemExit('Choose a new output file.')
    report=synthetic(args.rows,args.repeats,soak_cycles=args.soak_cycles)
    with path.open('x',encoding='utf-8') as out:json.dump(report,out,indent=2)
    print(json.dumps(report,indent=2))
