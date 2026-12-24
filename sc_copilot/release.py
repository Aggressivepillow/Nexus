"""Release metadata, verified snapshots and privacy-minimal diagnostics. Updates of Nexus itself are in self_update.py."""
import hashlib
import importlib.util
import json
import platform
import re
import sqlite3
import tempfile
from pathlib import Path

VERSION = '0.9.45'
RELEASE_URL = 'https://api.github.com/repos/Aggressivepillow/Nexus/releases/latest'
RELEASE_PAGE = 'https://github.com/Aggressivepillow/Nexus/releases'


def version_tuple(value):
    match = re.fullmatch(r'v?(\d{1,6})\.(\d{1,6})\.(\d{1,6})', value or '')
    if not match:
        raise ValueError('Expected a stable numeric version tag.')
    return tuple(map(int, match.groups()))


def sha256_file(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):
            h.update(chunk)
    return h.hexdigest()


def verify_snapshot(path, expected):
    if not re.fullmatch(r'[0-9a-fA-F]{64}', expected or ''):
        raise ValueError('Enter the trusted snapshot SHA-256 (64 hex characters).')
    if sha256_file(path)!=expected.lower():
        raise ValueError('Snapshot SHA-256 mismatch; import cancelled.')


def import_verified_snapshot(kb, path, expected):
    # Import exactly the bytes verified, not a second read of the source file.
    path=Path(path)
    if not re.fullmatch(r'[0-9a-fA-F]{64}', expected or ''):
        raise ValueError('Enter the trusted snapshot SHA-256 (64 hex characters).')
    limit=512*1024*1024
    with tempfile.TemporaryDirectory() as temp:
        copy=Path(temp)/('snapshot.zip' if path.suffix.lower()=='.zip' else 'snapshot.json')
        total=0; digest=hashlib.sha256()
        with path.open('rb') as source, copy.open('wb') as target:
            for chunk in iter(lambda:source.read(1024*1024),b''):
                total+=len(chunk)
                if total>limit:raise ValueError('Snapshot exceeds 512 MiB.')
                digest.update(chunk); target.write(chunk)
        if digest.hexdigest()!=expected.lower():
            raise ValueError('Snapshot SHA-256 mismatch; import cancelled.')
        return kb.ingest(copy)


def diagnostic_report(kb):
    with kb.connect() as db:
        count=db.execute('SELECT count(*) FROM records').fetchone()[0]
        health=db.execute('PRAGMA quick_check').fetchone()[0]=='ok'
        # Count retired stores without reading any names, keys or board contents.
        retired={}
        for table in ('signed_peers','remote_crew','peer_objectives'):
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone():
                retired[table]=db.execute('SELECT count(*) FROM '+table).fetchone()[0]
    return {'app_version':VERSION,'platform':platform.system(),'architecture':platform.machine(),
            'python':platform.python_version(),'sqlite':sqlite3.sqlite_version,'records':count,
            'database_ok':health,'app_database_encrypted':False,
            'app_database_note':'Expected: Nexus does not encrypt its records itself. Your Windows account protects them; turn on BitLocker or device encryption to protect them if the PC is stolen. The telemetry passphrase is stored encrypted.','retired_peer_record_counts':retired,'optional_dependencies':{name:importlib.util.find_spec(name) is not None for name in ('sounddevice','faster_whisper','PySide6')}}


def export_diagnostics(kb,path):
    """Exclusive atomic export: never overwrite existing files or disclose raw records."""
    import os
    path=Path(path).resolve()
    if path==kb.path.resolve():raise ValueError('Diagnostic output cannot replace database.')
    fd,temp=tempfile.mkstemp(prefix='.diagnostic-',dir=path.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as stream:
            json.dump(diagnostic_report(kb),stream,indent=2)
        os.link(temp,path)
    finally:Path(temp).unlink(missing_ok=True)
    return 'Diagnostic report saved. No chat, logs, paths, or credentials included.'
