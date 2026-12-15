"""Explicit local preview and recoverable full snapshot replacement."""
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
import hashlib
import re
import tempfile
import time
from .import_boundary import MAX_BYTES,read_snapshot,record_fields

@contextmanager
def staged(path,expected):
    path=Path(path)
    if path.suffix.lower() not in ('.zip','.json'):raise ValueError('Choose a JSON or ZIP snapshot.')
    if not isinstance(expected,str) or not re.fullmatch(r'[a-fA-F0-9]{64}',expected):raise ValueError('Enter the independently trusted SHA-256 (64 hexadecimal characters).')
    with tempfile.TemporaryDirectory() as folder:
        copy=Path(folder)/('snapshot'+path.suffix.lower())
        total=0;digest=hashlib.sha256()
        with path.open('rb') as source,copy.open('wb') as target:
            for chunk in iter(lambda:source.read(1024*1024),b''):
                total+=len(chunk)
                if total>MAX_BYTES:raise ValueError('Snapshot exceeds 512 MiB.')
                digest.update(chunk);target.write(chunk)
        if digest.hexdigest()!=expected.lower():raise ValueError('Snapshot SHA-256 mismatch; no live changes.')
        yield copy

def summarize(data):
    versions=Counter();categories={}
    for category,records in data.items():
        categories[category]=len(records)
        for row in records:
            _,_,_,version=record_fields(row)
            versions[version]+=1
            if len(versions)>4096:raise ValueError('Snapshot has too many distinct version labels for review.')
    return categories,versions

def preview(kb,path,expected):
    with staged(path,expected) as copy:
        categories,versions=summarize(read_snapshot(copy))
    with kb.connect() as db:
        existing=db.execute('SELECT count(*) FROM records').fetchone()[0]
    lines=[f'Verified snapshot preview: {sum(categories.values()):,} incoming records in {len(categories)} categories; {existing:,} currently installed.',
           'Full replacement removes current knowledge and category rollback history. Player records and conversations are retained by import itself.',
           'Incoming version labels (declared, not independently verified):']
    lines.extend(f'  {k}: {v:,}' for k,v in versions.most_common(20))
    if len(versions)>20:lines.append(f'  {len(versions)-20} additional version labels omitted.')
    lines.append('Largest incoming categories:')
    lines.extend(f'  {k}: {v:,}' for k,v in sorted(categories.items(),key=lambda r:(-r[1],r[0]))[:20])
    lines.append('No live changes. Independently trusted checksum verifies bytes, not source identity or completeness. Re-select the reviewed file and hash to import.')
    return '\n'.join(lines)

def replace(kb,path,expected):
    with staged(path,expected) as copy:
        return replace_staged(kb,copy)

def replace_staged(kb,copy):
    """Caller owns a private staged copy with any required checksum already verified."""
    from .desktop_tools import backup
    summarize(read_snapshot(copy))
    recovery=kb.path.with_name('pre-import-'+str(time.time_ns())+'.sqlite')
    report=backup(kb,recovery)
    try:
        count=kb.ingest(copy)
    except Exception as exc:
        return f'Import failed ({type(exc).__name__}); recovery copy retained as {recovery.name}. {report}'
    return f'Verified snapshot imported: {count:,} records. Previous database saved as {recovery.name}. {report} Full restore also restores player data to backup time; prefer category delta for routine updates.'
