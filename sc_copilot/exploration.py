"""Snapshot exploration and player-declared survey progress; never live navigation."""
import json
import re
import time

STATES=('planned','visited','reviewed','abandoned')
TRANSITIONS={'planned':('visited','abandoned'),'visited':('reviewed','abandoned'),
             'reviewed':(),'abandoned':()}


def label(value,limit=120):
    if not isinstance(value,str) or not value.strip() or len(value)>limit or any(ord(c)<32 for c in value):
        raise ValueError('Invalid text or length.')
    return value.strip()


def patch(value):
    value=label(value)
    if value.casefold()=='unknown':raise ValueError('Exact recorded snapshot version required.')
    return value


def tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS survey_register (
        id INTEGER PRIMARY KEY, version TEXT NOT NULL, location TEXT NOT NULL,
        state TEXT NOT NULL CHECK(state IN ('planned','visited','reviewed','abandoned')),
        objective TEXT NOT NULL, note TEXT NOT NULL, updated REAL NOT NULL)""")


def location(db,version,name):
    rows=db.execute("SELECT name,body,source FROM records WHERE category='locations' AND version=? AND lower(name)=lower(?) ORDER BY rowid LIMIT 2",(version,name)).fetchall()
    if len(rows)!=1:raise ValueError('Location is absent or ambiguous in this exact snapshot; no fallback.')
    return rows[0]


def leads(kb,version,parent):
    version=patch(version);parent=label(parent)
    with kb.connect() as db:
        canonical,_,_=location(db,version,parent)
        rows=db.execute("""SELECT name,body,source FROM records
          WHERE category='locations' AND version=?
          AND lower(json_extract(body,'$.parent.name'))=lower(?)
          ORDER BY name,rowid LIMIT 51""",(version,canonical)).fetchall()
    lines=[f'Exploration leads directly under {canonical} [{version}]. Snapshot relationships only; not navigation or access confirmation.']
    for name,body,source in rows[:50]:
        obj=json.loads(body)
        resources=obj.get('has_resources')
        field='yes' if resources is True else 'no' if resources is False else 'unknown'
        lines.append(f'{name} | resources flag: {field} | source: {source[:180]}')
    if not rows:lines.append('No recorded direct children in this version. This does not establish that none exist.')
    if len(rows)>50:lines.append('Only the first 50 rows shown.')
    return '\n'.join(lines)


def survey_add(kb,version,name,objective):
    version=patch(version);name=label(name);objective=label(objective,400)
    with kb.connect() as db:
        db.execute('BEGIN IMMEDIATE');tables(db)
        canonical,_,_=location(db,version,name)
        if db.execute("SELECT 1 FROM survey_register WHERE version=? AND location=? AND state IN ('planned','visited') AND objective=?",(version,canonical,objective)).fetchone():
            raise ValueError('An identical open survey already exists.')
        cursor=db.execute("INSERT INTO survey_register(version,location,state,objective,note,updated) VALUES (?,?,'planned',?,'',?)",(version,canonical,objective,time.time()))
        return f'Survey #{cursor.lastrowid} planned for {canonical} [{version}]. Verify access and route in game.'


def survey_state(kb,identifier,state,note):
    if not re.fullmatch(r'[1-9][0-9]{0,17}',identifier):raise ValueError('Positive survey ID required.')
    state=label(state);note=label(note,800)
    if state not in STATES:raise ValueError('Unsupported survey state.')
    with kb.connect() as db:
        db.execute('BEGIN IMMEDIATE');tables(db)
        row=db.execute('SELECT state FROM survey_register WHERE id=?',(int(identifier),)).fetchone()
        if not row or state not in TRANSITIONS[row[0]]:raise ValueError('Survey not found or invalid state transition.')
        db.execute('UPDATE survey_register SET state=?,note=?,updated=? WHERE id=?',(state,note,time.time(),int(identifier)))
    return f'Survey #{identifier} marked {state} by player declaration. Not a verified game event.'


def survey_board(kb):
    with kb.connect() as db:
        tables(db)
        rows=db.execute('SELECT id,version,location,state,objective,note FROM survey_register ORDER BY id DESC LIMIT 100').fetchall()
    lines=['Local survey register (latest 100; player declarations, not live discoveries).']
    for ident,version,name,state,objective,note in rows:
        lines.append(f'#{ident} | {name} [{version}] | {state} | {objective}'+(f' | note: {note}' if note else ''))
    if not rows:lines.append('No surveys recorded.')
    return '\n'.join(lines)


def survey_notices(kb,profile):
    """Optional reminder candidates, keyed by survey state and update."""
    words=set(re.findall(r'[a-z]+',profile.get('goal','').casefold()))
    if not words & {'exploration','explore','survey','scouting'}:return {}
    with kb.connect() as db:
        tables(db)
        rows=db.execute("""SELECT id,version,location,state,updated FROM survey_register
          WHERE state='visited' OR (state='planned' AND lower(location)=lower(?))
          ORDER BY CASE state WHEN 'visited' THEN 0 ELSE 1 END,id LIMIT 3""",
          (profile.get('location',''),)).fetchall()
    return {f'survey:{ident}:{state}:{updated}':
            f'Manual survey #{ident}: {name} [{version}] is {state}. '+
            ('Review and record your findings.' if state=='visited' else 'Review objective and verify location in game before proceeding.')
            for ident,version,name,state,updated in rows}


def next_steps(kb):
    from .intelligence import preferences
    from .briefing import goal_guidance
    from .completion import local_notices,mission_tables
    p=preferences(kb)
    lines=['Prioritized next steps — declared context only; verify all conditions in game.']
    notices=local_notices(kb)
    if notices:
        lines.append('1. Review manual reminders before committing to an activity.')
        lines.extend(list(notices.values())[:3])
    else:lines.append('1. Check actual fuel, equipment, ship condition and destination access; no live status is inferred.')
    with kb.connect() as db:
        mission_tables(db);tables(db)
        mission=db.execute("SELECT name FROM mission_board WHERE state='active' ORDER BY changed DESC LIMIT 1").fetchone()
        surveys=db.execute("SELECT id,location,version,state,objective FROM survey_register WHERE state IN ('planned','visited') ORDER BY CASE state WHEN 'visited' THEN 0 ELSE 1 END,id LIMIT 3").fetchall()
    if mission:lines.append('2. Review active manual mission: '+mission[0]+'. Verify contract status and deadlines.')
    else:lines.append('2. No active mission recorded locally; choose an activity before departure.')
    words=set(re.findall(r'[a-z]+',p.get('goal','').casefold()))
    if words & {'exploration','explore','survey','scouting'}:
        if surveys:
            ident,name,version,state,objective=surveys[0]
            lines.append(f'3. Review survey #{ident}: {name} [{version}] ({state}) — {objective}. Confirm snapshot relevance before travel.')
        else:lines.append('3. Use /survey-add with an exact patch and location to plan your next survey.')
    else:
        lines.append('3. Review your declared objective: '+(p.get('goal') or 'not set')+'.')
    lines.extend(goal_guidance(p.get('goal','')))
    if not p.get('ship') or not p.get('location'):lines.append('Declare ship and location for more relevant advice; neither is automatically detected.')
    return '\n'.join(lines)


def command(kb,verb,args):
    if verb=='/exploration-leads':
        if len(args)!=2:raise ValueError('Use /exploration-leads exact version | parent location')
        return leads(kb,*args)
    if verb=='/survey-add':
        if len(args)!=3:raise ValueError('Use /survey-add exact version | location | objective')
        return survey_add(kb,*args)
    if verb=='/survey-state':
        if len(args)!=3:raise ValueError('Use /survey-state ID | visited/reviewed/abandoned | note')
        return survey_state(kb,*args)
    if verb=='/survey-board':
        if args:raise ValueError('Use /survey-board without arguments')
        return survey_board(kb)
    if verb=='/next-steps':
        if args:raise ValueError('Use /next-steps without arguments')
        return next_steps(kb)
    return None
