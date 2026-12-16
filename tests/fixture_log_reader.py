"""Test-only reader for synthetic temporary files."""
import os,time
from pathlib import Path
from collections import deque
from sc_copilot.awareness import parse_line, MAX_LINE_BYTES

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


