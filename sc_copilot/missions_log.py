"""The contracts the player has open, followed from the game log by itself (owner request 2026-12-26, as in Wingman AI).

Only contracts accepted while Nexus reads the log are known. One is dropped when the log says it was completed, failed or withdrawn, or
after OLD. Kept on this PC in DATA/missions.json: titles and times only. No model, no network.
"""
import json
import time
from pathlib import Path

from .safe_store import read,write

FORMAT='nexus-missions-v1'
MAX=30
LIMIT=32*1024
OLD=48*3600
ENDS=frozenset(('contract-complete','contract-failed','contract-withdrawn','mission-ended'))
KINDS=ENDS|{'contract-accepted'}


def path(data):return Path(data)/'missions.json'


def load(file,*,now=None):
    now=time.time() if now is None else now;saved=read(file,limit=LIMIT)
    rows=saved.get('contracts') if saved.get('format')==FORMAT else None
    out=[]
    for row in rows if isinstance(rows,list) else []:
        if isinstance(row,dict) and isinstance(row.get('name'),str) and isinstance(row.get('mission'),str) and isinstance(row.get('at'),(int,float)) and now-row['at']<OLD:
            out.append({'name':row['name'][:70],'mission':row['mission'][:64],'at':row['at']})
    return out[-MAX:]


def apply(rows,event,now):
    if event.kind=='contract-accepted':
        rows=[r for r in rows if not (event.mission and r['mission']==event.mission)]
        return (rows+[{'name':event.name,'mission':event.mission,'at':now}])[-MAX:]
    if event.mission:
        left=[r for r in rows if r['mission']!=event.mission]
        if len(left)<len(rows):return left
    for i,r in enumerate(rows):
        if event.name and r['name'].casefold()==event.name.casefold():return rows[:i]+rows[i+1:]
    return rows


def follow(events,file,*,now=None):
    wanted=[e for e in events if e.kind in KINDS]
    if not wanted:return
    now=time.time() if now is None else now;rows=load(file,now=now);before=list(rows)
    for event in wanted:rows=apply(rows,event,now)
    if rows!=before:write(file,json.dumps({'format':FORMAT,'contracts':rows},ensure_ascii=False),format=FORMAT,limit=LIMIT)
