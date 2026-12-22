"""Release metadata, explicit update checks and privacy-minimal diagnostics."""
import hashlib
import importlib.util
import json
import platform
import re
import sqlite3
import tempfile
import urllib.request
import urllib.error
from pathlib import Path

VERSION = '0.9.19'
RELEASE_URL = 'https://api.github.com/repos/Aggressivepillow/Nexus/releases/latest'
RELEASE_PAGE = 'https://github.com/Aggressivepillow/Nexus/releases'


def version_tuple(value):
    match = re.fullmatch(r'v?(\d{1,6})\.(\d{1,6})\.(\d{1,6})', value or '')
    if not match:
        raise ValueError('Expected a stable numeric version tag.')
    return tuple(map(int, match.groups()))


def release_status(payload):
    if not isinstance(payload, dict) or payload.get('draft') or payload.get('prerelease'):
        raise ValueError('No stable release metadata.')
    tag = payload.get('tag_name')
    if not isinstance(tag, str):
        raise ValueError('Missing release tag.')
    if version_tuple(tag) > version_tuple(VERSION):
        return f'Stable release {tag} is newer than {VERSION}. Review and download manually at {RELEASE_PAGE}. No automatic install.'
    return f'No newer stable release reported (installed {VERSION}, published {tag}).'


UPDATE_INTERVAL=86400
UPDATE_RETRY=21600

def newer_release_tag(report):
    """Only accept the application's own bounded, validated release message."""
    if not isinstance(report,str) or len(report)>500:return None
    match=re.fullmatch(r'Stable release (v?\d{1,6}\.\d{1,6}\.\d{1,6}) is newer than '+re.escape(VERSION)+r'\. Review and download manually at '+re.escape(RELEASE_PAGE)+r'\. No automatic install\.',report)
    if match and version_tuple(match[1])>version_tuple(VERSION):return match[1]
    return None

def release_check_delay(report):
    if newer_release_tag(report) or report.startswith('No newer stable release reported'):return UPDATE_INTERVAL
    return UPDATE_RETRY

def check_release():
    req = urllib.request.Request(RELEASE_URL, headers={'Accept':'application/vnd.github+json','User-Agent':'SC-CoPilot/'+VERSION})
    try:
        from .core import NoRedirect,strict_small_json
        with urllib.request.build_opener(NoRedirect(),urllib.request.ProxyHandler({})).open(req, timeout=10) as response:
            data = response.read(1024*1024+1)
        if len(data)>1024*1024:
            raise ValueError('Oversized release response.')
        return release_status(strict_small_json(data.decode('utf-8')))
    except urllib.error.HTTPError as exc:
        if exc.code==404:
            return 'No published stable release found (or repository is unavailable).'
        return f'Release check unavailable (HTTP {exc.code}).'
    except (OSError, ValueError, TypeError):
        return 'Release check unavailable; no update status inferred.'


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
