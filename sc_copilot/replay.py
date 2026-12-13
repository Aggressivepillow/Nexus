"""Bounded offline replay of recognized historical markers; no live-state changes."""
from pathlib import Path
from .awareness import parse_line

DEMO='<2026-01-01T00:00:00Z> [CIG] build_version[12345678]\n<2026-01-01T00:01:00Z> [CIG-net] account_login Success\n<2026-01-01T00:02:00Z> <Remote Disconnect> cause=30000\n'

def summarize(lines,source):
    events=[]; count=0
    for line in lines:
        if len(line)>8192:continue
        event=parse_line(line.rstrip('\r\n'))
        if event:
            count+=1
            if len(events)<100:events.append(event)
    return '\n'.join([f'REPLAY ONLY — {source}; {count} recognized markers, first 100 shown. No live session changes or alerts.']+[f'{e.timestamp}: {e.kind} {e.value}' for e in events])

def replay_file(path):
    path=Path(path)
    with path.open('rb') as f:raw=f.read(8*1024*1024+1)
    if len(raw)>8*1024*1024:raise ValueError('Replay limit 8 MiB; select a smaller log excerpt.')
    return summarize(raw.decode('utf-8',errors='replace').splitlines(),'selected historical log')

def demo():return summarize(DEMO.splitlines(),'synthetic demo')
