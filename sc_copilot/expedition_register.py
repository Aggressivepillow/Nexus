"""Immutable local expedition plan and manually confirmed progress. No live tracking."""
import json,time
from .condition_planner import name
from .engineering import decode
from .expedition import plan

def tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS expedition_register (
        name TEXT PRIMARY KEY COLLATE NOCASE, body TEXT NOT NULL,
        state TEXT NOT NULL, completed INTEGER NOT NULL, updated REAL NOT NULL)""")

def save(kb,title,destination,obj):
    title=name(title);destination=name(destination)
    result=plan(obj)
    route=next((r for r in result['destinations'] if r['destination']==destination and r['feasible']),None)
    if route is None:raise ValueError('Choose a feasible exact destination from the reviewed scenario.')
    if not route['steps'] or len(route['steps'])>500:raise ValueError('Save a route with 1–500 steps.')
    body=json.dumps({'scenario':obj,'route':route},ensure_ascii=False,allow_nan=False)
    if len(body.encode('utf-8'))>512*1024:raise ValueError('Saved expedition exceeds size limit.')
    with kb.connect() as db:
        db.execute('BEGIN IMMEDIATE');tables(db)
        if db.execute('SELECT count(*) FROM expedition_register').fetchone()[0]>=100:raise ValueError('Expedition register limit reached.')
        if db.execute('SELECT 1 FROM expedition_register WHERE name=?',(title,)).fetchone():raise ValueError('Name already exists; use a new name for a revised plan.')
        db.execute("INSERT INTO expedition_register VALUES (?,?,'planned',0,?)",(title,body,time.time()))
    return f'Saved reviewed expedition {title} to {destination}; {len(route["steps"])} planned steps. Start manually.'

def get(db,title):
    row=db.execute('SELECT name,body,state,completed FROM expedition_register WHERE name=?',(name(title),)).fetchone()
    if row is None:raise ValueError('Expedition not found.')
    n,body,state,completed=row
    return n,json.loads(body),state,completed

def show(kb,title):
    with kb.connect() as db:
        tables(db);n,body,state,completed=get(db,title)
    route=body['route'];steps=route['steps']
    lines=[f'{n}: {state} | {completed}/{len(steps)} manually confirmed steps | destination {route["destination"]}.',
           f'Original plan estimate: {route["minutes"]} min; arrival fuel {route["fuel"]} ticks; net {route["net"]:,} aUEC. Not remaining time or actual earnings.']
    for i,s in enumerate(steps,1):
        lines.append(f'{i}. '+('confirmed' if i<=completed else 'pending')+f' | {s["action"]} | planned elapsed {s["elapsed"]} min | planned fuel {s["fuel"]} ticks')
    lines.append('Progress is player-declared; verify current position, fuel, deadlines and availability. No live game state or automatic replanning.')
    return '\n'.join(lines)

def board(kb):
    with kb.connect() as db:
        tables(db)
        rows=db.execute('SELECT name,body,state,completed FROM expedition_register ORDER BY updated DESC,name LIMIT 100').fetchall()
    return '\n'.join(['Saved local expeditions (manual progress):']+[f'{n} | {state} | {completed}/{len(json.loads(body)["route"]["steps"])} steps' for n,body,state,completed in rows]) if rows else 'No saved expeditions.'

def advance(kb,title,action,expected=None):
    with kb.connect() as db:
        db.execute('BEGIN IMMEDIATE');tables(db)
        n,body,state,completed=get(db,title);total=len(body['route']['steps'])
        if action=='start' and state=='planned':state='active'
        elif action=='abandon' and state in ('planned','active'):state='abandoned'
        elif action=='confirm' and state=='active' and expected==completed+1 and completed<total:
            completed+=1
            if completed==total:state='completed'
        else:raise ValueError('Invalid state or stale step; review the saved expedition first.')
        db.execute('UPDATE expedition_register SET state=?,completed=?,updated=? WHERE name=?',(state,completed,time.time(),n))
    return f'{n}: {state}, {completed}/{total} manually confirmed steps.'

def command(kb,verb,args):
    if verb not in ('/expedition-save','/expedition-list','/expedition-show','/expedition-state','/expedition-confirm','/expedition-remove'):return None
    if verb=='/expedition-save' and len(args)==3:return save(kb,args[0],args[1],decode(args[2]))
    if verb=='/expedition-list' and not args:return board(kb)
    if verb=='/expedition-show' and len(args)==1:return show(kb,args[0])
    if verb=='/expedition-state' and len(args)==2:return advance(kb,args[0],args[1])
    if verb=='/expedition-confirm' and len(args)==2:
        if not args[1].isascii() or not args[1].isdigit() or len(args[1])>3:raise ValueError('Enter expected next step number.')
        return advance(kb,args[0],'confirm',int(args[1]))
    if verb=='/expedition-remove' and len(args)==1:
        with kb.connect() as db:
            db.execute('BEGIN IMMEDIATE');tables(db)
            n,_,state,_=get(db,args[0])
            if state=='active':raise ValueError('Abandon an active expedition before removing it.')
            db.execute('DELETE FROM expedition_register WHERE name=?',(n,))
        return 'Local expedition removed.'
    raise ValueError('Use /expedition-save name | destination | JSON; /expedition-list; /expedition-show name; /expedition-state name | start/abandon; /expedition-confirm name | expected next step; /expedition-remove name.')


def notices(kb):
    """At most three active manual plans; dedup by name and next step."""
    with kb.connect() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='expedition_register'").fetchone():return {}
        rows=db.execute("SELECT name,completed,updated FROM expedition_register WHERE state='active' ORDER BY updated DESC,name LIMIT 3").fetchall()
    return {f'expedition:{n}:{completed}:{updated}':f'Manual expedition {n}: review pending step {completed+1} and verify your current position, fuel and conditions before confirming.' for n,completed,updated in rows}
