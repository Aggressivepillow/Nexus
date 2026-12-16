"""Offline log-marker parsing and optional OS process presence checks; no live log reader."""
import os
import re
import time
from pathlib import Path
from collections import deque
from dataclasses import dataclass
import ctypes

CHANNELS=('LIVE','PTU','EPTU','TECH-PREVIEW')
MAX_LINE_BYTES=8192


def discover_logs():
    raise PermissionError('Game log discovery is not authorized in this build.')


@dataclass(frozen=True)
class Event:
    kind: str
    value: str
    timestamp: str


def parse_line(line):
    # Require a conventional timestamp prefix and a known marker, then retain only typed fields.
    m=re.match(r'^<(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z)>\s+(.*)$',line)
    if not m: return None
    stamp,body=m.groups()
    b=re.match(r'\[CIG\] build_version\[(\d{4,12})\]',body)
    if b: return Event('build',b[1],stamp)
    b=re.match(r'(?:\[\w+\]\s+)?<Game Version> Game Version Identifier: ([a-fA-F0-9-]{8,64})\b',body)
    if b: return Event('version_identifier',b[1],stamp)
    if re.search(r'\[CIG-net\]\s+account_login\s+Success\b',body): return Event('login','success marker',stamp)
    if re.search(r'<Remote Disconnect>|\bRemote Disconnect\b',body,re.I):
        code=re.search(r'\b(?:code|cause)\s*[=:]\s*(\d{4,6})\b',body,re.I)
        return Event('disconnect',code[1] if code else 'code unknown',stamp)
    return None


class LogMonitor:
    def __init__(self,*args,**kwargs):
        raise PermissionError('Live game log monitoring is not authorized in this build.')


def notification(event):
    if event.kind=='disconnect': return f'Log reports disconnect ({event.value}). Check the in-game connection status; do not assume a current outage.'
    if event.kind=='build': return f'Observed game build {event.value}. Check that your knowledge snapshot matches the game patch; build ID is not a semantic version.'
    return None


class NoticeGate:
    """Bounded, session-local throttle; disconnect markers before build notices."""
    PRIORITY={'disconnect':0,'build':1}
    def __init__(self):self.last={}
    def select(self,events,now):
        latest={}
        for event in events:
            if event.kind in self.PRIORITY:latest[event.kind]=event
        out=[]
        for kind in sorted(latest,key=self.PRIORITY.get):
            if now-self.last.get(kind,-1e9)<30:continue
            self.last[kind]=now
            out.append(notification(latest[kind]))
        return out


def process_status():
    """Windows process presence only, not authentication or in-game status."""
    if os.name!='nt': return 'unknown (Windows-only detection)'
    import csv
    import subprocess
    try:
        tool=Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32'/'tasklist.exe'
        result=subprocess.run([str(tool),'/FI','IMAGENAME eq StarCitizen.exe','/FO','CSV','/NH'],capture_output=True,text=True,errors='replace',timeout=5,creationflags=subprocess.CREATE_NO_WINDOW,check=True)
        rows=list(csv.reader(result.stdout.splitlines()))
        if any(r and r[0].casefold()=='starcitizen.exe' for r in rows): return 'StarCitizen.exe observed'
        if any(r and r[0].startswith('INFO:') for r in rows): return 'not observed'
    except (OSError,subprocess.SubprocessError): pass
    return 'unknown'


def snapshot_match(kb, context):
    match=re.search(r'build ID: (\d{4,12})\b',context)
    if not match: return 'Knowledge build comparison unavailable.'
    build=match[1]
    with kb.connect() as db:
        versions=[v for (v,) in db.execute('SELECT DISTINCT version FROM records WHERE records MATCH ? AND category=?', ('category : "ships"','ships'))]
    known=[v for v in versions if re.search(r'\.\d{4,12}$',v)]
    if not known: return 'Knowledge build comparison unavailable: no build-tagged ship versions.'
    same=[v for v in known if v.rsplit('.',1)[-1]==build]
    if same and len(same)==len(versions): return 'Observed build matches ship snapshot tag(s): '+', '.join(same[:5])+'. Other data may differ.'
    if same: return 'Mixed ship snapshot versions; only some match observed build.'
    return 'Observed build differs from build-tagged ship snapshot. Do not treat snapshot values as current.'
