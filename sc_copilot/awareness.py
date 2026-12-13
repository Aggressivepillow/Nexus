"""Read-only incremental Game.log monitor. Recognizes only explicit log markers."""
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
    roots={Path(os.environ.get('ProgramFiles',r'C:\Program Files'))}
    if os.name=='nt':
        mask=ctypes.windll.kernel32.GetLogicalDrives()
        for i in range(26):
            if mask & (1<<i):
                root=Path(chr(65+i)+':\\')
                if ctypes.windll.kernel32.GetDriveTypeW(str(root))==3:
                    roots.update((root,root/'Program Files'))
    out=[]
    for root in roots:
        for base in (root/'Roberts Space Industries'/'StarCitizen',root/'StarCitizen',root/'RSI'/'StarCitizen'):
            for channel in CHANNELS:
                p=base/channel/'Game.log'
                if p.is_file() and p not in out: out.append(p)
    return sorted(out,key=str)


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
    def __init__(self,path,max_read=256*1024):
        self.path=Path(path); self.offset=0; self.identity=None; self.partial=b''; self.anchor=b''
        self.events=deque(maxlen=30); self.build=None; self.version=None; self.last_change=None; self.max_read=max_read
        self.status='not read'; self.generation=0; self.session=None; self.discard_line=False
    def poll(self):
        fresh=[]
        previous_build=self.build
        try:
            with self.path.open('rb') as f:
                st=os.fstat(f.fileno()); identity=(st.st_dev,st.st_ino)
                f.seek(max(0,self.offset-len(self.anchor)))
                changed=self.anchor and f.read(len(self.anchor))!=self.anchor
                reset=self.identity!=identity or st.st_size<self.offset or changed
                if reset:
                    self.identity=identity; self.offset=0; self.partial=b''; self.anchor=b''; self.events.clear(); self.build=None; self.version=None; self.last_change=None; self.session=None; self.discard_line=False; self.generation+=1
                    # For a large preexisting file read only the last bounded window; do not claim complete history.
                    if st.st_size>self.max_read:
                        f.seek(st.st_size-self.max_read); skipped=f.readline(self.max_read); self.offset=f.tell()
                        self.discard_line=bool(skipped and not skipped.endswith(b'\n'))
                f.seek(self.offset); data=f.read(self.max_read); self.offset=f.tell()
                f.seek(max(0,self.offset-64)); self.anchor=f.read(min(64,self.offset))
            self.status='readable'
            if data: self.last_change=time.monotonic()
            # Never reinterpret the tail of an oversized line as a complete marker.
            if self.discard_line:
                end=data.find(b'\n')
                if end<0:return fresh
                data=data[end+1:]; self.discard_line=False
            lines=(self.partial+data).split(b'\n'); self.partial=lines.pop()
            if len(self.partial)>MAX_LINE_BYTES:
                self.partial=b''; self.discard_line=True
            for line in lines:
                if len(line)>MAX_LINE_BYTES:continue
                event=parse_line(line.decode('utf-8',errors='replace').rstrip('\r'))
                if not event: continue
                self.events.append(event)
                if event.kind=='build': self.build=event.value
                elif event.kind=='version_identifier': self.version=event.value
                elif event.kind in ('login','disconnect'): self.session=event
                if not reset: fresh.append(event)
            if reset and previous_build and self.build and previous_build!=self.build:
                fresh.extend([e for e in self.events if e.kind=='build' and e.value==self.build][-1:])
        except OSError:
            self.status='unavailable'; self.identity=None; self.build=None; self.version=None; self.events.clear(); self.last_change=None; self.session=None
        return fresh
    def summary(self):
        age='unknown' if self.last_change is None else f'{int(time.monotonic()-self.last_change)}s since observed file read activity'
        recent='; '.join(f'{e.kind}: {e.value} @ {e.timestamp}' for e in list(self.events)[-6:])
        session = f'{self.session.kind} marker at {self.session.timestamp}' if self.session else 'unknown'
        return f'Log: {self.status}; last session marker: {session}; build ID: {self.build or "unknown"}; version identifier: {self.version or "unknown"}; {age}. Recent recognized markers (not confirmed live state): {recent or "none"}. Ship, location, shields, fuel, game running status and semantic patch: unknown from these markers.'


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
