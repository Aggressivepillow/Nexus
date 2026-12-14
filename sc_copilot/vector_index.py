"""Explicit local embedding index. Derived data, never a source of game facts."""
import argparse
import heapq
import math
import re
import sqlite3
import struct
import urllib.request

MODEL='nomic-embed-text'
MAX_ROWS=50000
MAX_DIM=1024
# The same bounded representation is used for acquisition and freshness checks.
DOC="substr(coalesce(r.category,''),1,100)||': '||substr(coalesce(r.name,''),1,200)||' | '||substr(coalesce(r.body,''),1,1500)"
TABLE='local_vectors'


def model_digest():
    from .core import NoRedirect,strict_small_json
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    with opener.open('http://127.0.0.1:11434/api/tags',timeout=5) as response:
        raw=response.read(2*1024*1024+1)
    if len(raw)>2*1024*1024:raise ValueError('Model inventory too large')
    payload=strict_small_json(raw.decode('utf-8'))
    if not isinstance(payload,dict) or not isinstance(payload.get('models'),list):
        raise ValueError('Invalid model inventory')
    matches={item.get('digest') for item in payload['models'] if isinstance(item,dict)
             and item.get('name') in (MODEL,MODEL+':latest') and isinstance(item.get('digest'),str)}
    if len(matches)!=1:raise ValueError('Install the local embedding model first')
    digest=matches.pop()
    if not re.fullmatch(r'(?:sha256:)?[0-9a-fA-F]{64}',digest):raise ValueError('Invalid model digest')
    return digest.lower().removeprefix('sha256:')


def create_table(db):
    db.execute('CREATE TABLE IF NOT EXISTS local_vectors (record_id INTEGER PRIMARY KEY, document TEXT NOT NULL, digest TEXT NOT NULL, vector BLOB NOT NULL)')


def exists(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (TABLE,)).fetchone() is not None


def normalized(vector):
    if not isinstance(vector,list) or not 1<=len(vector)<=MAX_DIM:
        raise ValueError('Invalid vector size')
    if any(type(v) not in (int,float) or not math.isfinite(v) for v in vector):
        raise ValueError('Invalid vector value')
    scale=max(abs(v) for v in vector)
    if not scale:raise ValueError('Zero vector')
    scaled=[v/scale for v in vector]
    norm=math.sqrt(sum(v*v for v in scaled))
    return [v/norm for v in scaled]


def encode(vector):
    v=normalized(vector)
    return struct.pack('<'+'f'*len(v),*v)


def decode(blob,dimension):
    if not isinstance(blob,bytes) or len(blob)!=dimension*4:raise ValueError('Invalid stored vector')
    v=struct.unpack('<'+'f'*dimension,blob)
    if any(not math.isfinite(x) for x in v) or not .99<=sum(x*x for x in v)<=1.01:
        raise ValueError('Corrupt stored vector')
    return v


def status(kb):
    with kb.connect() as db:
        count=db.execute('SELECT count(*) FROM records').fetchone()[0]
        if not exists(db):return f'Vector index: 0 / {count} records. Not built.'
        total,groups=db.execute(f'SELECT count(*),count(DISTINCT v.digest) FROM local_vectors v JOIN records r ON r.rowid=v.record_id WHERE v.document=({DOC})').fetchone()
        return f'Vector index: {total} / {count} current record representations. Model groups: {groups}. Installed model identity not checked; refresh to reconcile. Only exact matching model and document rows are searchable.'


def build(kb,limit=120,*,embed=None,digest_reader=None):
    """Commit each completed 12-record batch; resume safely after interruption."""
    from .core import local_embeddings
    if type(limit) is not int or not 1<=limit<=MAX_ROWS:raise ValueError('Invalid record limit')
    embed=embed or (lambda texts:local_embeddings(texts,keep_alive='1m'))
    digest_reader=digest_reader or model_digest
    digest=digest_reader()
    done=0
    with kb.connect() as db:
        if db.execute('SELECT count(*) FROM records').fetchone()[0]>MAX_ROWS:
            raise ValueError('Knowledge corpus exceeds vector index limit')
        create_table(db)
        db.execute('DELETE FROM local_vectors WHERE NOT EXISTS (SELECT 1 FROM records r WHERE r.rowid=local_vectors.record_id)')
    while done<limit:
        if digest_reader()!=digest:raise ValueError('Embedding model changed; retry to reconcile')
        with kb.connect() as db:
            rows=db.execute(f'SELECT r.rowid,({DOC}) FROM records r LEFT JOIN local_vectors v ON v.record_id=r.rowid WHERE v.record_id IS NULL OR v.digest<>? OR v.document<>({DOC}) ORDER BY r.rowid LIMIT ?', (digest,min(12,limit-done))).fetchall()
        if not rows:break
        vectors=embed(['search_document: '+text for _,text in rows])
        if not isinstance(vectors,list) or len(vectors)!=len(rows):raise ValueError('Invalid embedding count')
        blobs=[encode(v) for v in vectors]
        if len({len(v) for v in blobs})!=1:raise ValueError('Inconsistent embedding dimensions')
        if digest_reader()!=digest:raise ValueError('Embedding model changed during batch')
        with kb.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            existing=db.execute('SELECT length(vector) FROM local_vectors WHERE digest=? LIMIT 1',(digest,)).fetchone()
            if existing and existing[0]!=len(blobs[0]):raise ValueError('Stored model dimension differs; clear index before retry')
            for (rid,doc),blob in zip(rows,blobs):
                current=db.execute(f'SELECT ({DOC}) FROM records r WHERE r.rowid=?',(rid,)).fetchone()
                if current!=(doc,):raise ValueError('Knowledge changed during build; retry to reconcile')
                db.execute('INSERT OR REPLACE INTO local_vectors VALUES (?,?,?,?)',(rid,doc,digest,blob))
        done+=len(rows)
    return f'Indexed or refreshed {done} record(s). '+status(kb)


def clear(kb):
    with kb.connect() as db:
        if exists(db):db.execute('DELETE FROM local_vectors')
    return 'Derived vector index cleared. Knowledge and player records are unchanged.'


def search(kb,question,version=None,*,embed=None,digest_reader=None,limit=4):
    """Exact cosine scan of current indexed representations, optional and bounded."""
    from .core import local_embeddings
    if not isinstance(question,str) or not 0<len(question)<=1986:return []
    if type(limit) is not int or not 1<=limit<=12:raise ValueError('Invalid vector result limit')
    embed=embed or local_embeddings
    digest_reader=digest_reader or model_digest
    try:
        with kb.connect() as db:
            if not exists(db) or db.execute('SELECT count(*) FROM local_vectors').fetchone()[0]>MAX_ROWS:return []
            if not db.execute('SELECT 1 FROM local_vectors LIMIT 1').fetchone():return []
        digest=digest_reader()
        vectors=embed(['search_query: '+question])
        if not isinstance(vectors,list) or len(vectors)!=1:raise ValueError('Invalid query embedding')
        q=normalized(vectors[0])
        if digest_reader()!=digest:raise ValueError('Embedding model changed')
        with kb.connect() as db:
            sql=f'SELECT r.rowid,r.category,r.name,substr(r.body,1,900),r.source,r.version,v.vector FROM local_vectors v JOIN records r ON r.rowid=v.record_id WHERE v.digest=? AND v.document=({DOC})'
            params=[digest]
            if version is not None:sql+=' AND r.version=?';params.append(version)
            # Keep only a fixed number of top results; do not load the corpus into Python memory.
            best=[]
            for rid,category,name,body,source,record_version,blob in db.execute(sql,params):
                vector=decode(blob,len(q))
                score=sum(a*b for a,b in zip(q,vector))
                entry=(score,-rid,(category,name,body,source,record_version))
                if len(best)<limit:heapq.heappush(best,entry)
                elif entry>best[0]:heapq.heapreplace(best,entry)
            return [row for _,_,row in sorted(best,reverse=True)]
    except (OSError,ValueError,TypeError,OverflowError,RecursionError,sqlite3.Error):
        return []


def merge(lexical,semantic,limit=4):
    """Interleave rankings, retain first lexical candidate, suppress matching record labels."""
    result=[];seen=set()
    for i in range(max(len(lexical),len(semantic))):
        for group in (lexical,semantic):
            if i<len(group):
                row=group[i]
                key=(row[0],row[1],row[3],row[4])
                if key not in seen:result.append(row);seen.add(key)
            if len(result)>=limit:return result
    return result


def main():
    from .core import Knowledge,DATA
    parser=argparse.ArgumentParser(description='Explicit local vector index maintenance')
    parser.add_argument('operation',choices=('status','build','clear'))
    parser.add_argument('--records',type=int,default=120)
    args=parser.parse_args()
    kb=Knowledge(DATA/'knowledge.sqlite')
    if args.operation=='build':print(build(kb,args.records))
    elif args.operation=='clear':print(clear(kb))
    else:print(status(kb))


if __name__=='__main__':main()
