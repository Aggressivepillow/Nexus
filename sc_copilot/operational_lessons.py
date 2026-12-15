"""User-authored local lessons; not verified mechanics or executable instructions."""
import re
import time

LIMIT=500
TOPICS=('combat','engineering','mining','salvage','trading','medical','exploration','navigation','crew','general')
STOP={'the','and','for','with','what','how','can','should','this','that','from','about','your','have','lesson','lessons'}

def exists(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='operational_lessons'").fetchone() is not None

def clean(value,limit):
    if not isinstance(value,str) or not value.strip() or len(value)>limit or any(ord(c)<32 for c in value):
        raise ValueError('Invalid lesson text.')
    return value.strip()

def words(s):
    return set(re.findall(r'[^\W_]+',s.casefold()))-STOP

def relevant(kb,question,profile):
    if profile.get('memory')!='on' or profile.get('private')=='on':
        return []
    tokens={w for w in words(question+' '+profile.get('goal','')) if len(w)>=3}
    if not tokens:return []
    from .memory_state import private
    with kb.connect() as db:
        db.execute('BEGIN')
        if private(db) or not exists(db):return []
        rows=db.execute('SELECT id,topic,note FROM operational_lessons ORDER BY id DESC LIMIT ?', (LIMIT,)).fetchall()
    ranked=[]
    for ident,topic,note in rows:
        score=len(tokens & words(note))+2*(topic in tokens)
        if score:ranked.append((score,ident,topic,note))
    ranked.sort(reverse=True)
    return [{'topic':topic,'note':note[:300]} for _,_,topic,note in ranked[:3]]

def clear(kb):
    with kb.connect() as db:
        db.execute('PRAGMA secure_delete=ON')
        if not exists(db):return 0
        return db.execute('DELETE FROM operational_lessons').rowcount

def command(kb,verb,args):
    if verb not in ('/lesson-add','/lesson-edit','/lessons','/lesson-delete','/lessons-clear'):return None
    if verb=='/lessons-clear' and args==['confirm']:
        return f'Cleared {clear(kb)} operational lessons. Prior chat replies and backups are unchanged.'
    if verb=='/lessons' and len(args)<=1:
        topic=args[0] if args else None
        if topic is not None and topic not in TOPICS:raise ValueError('Choose a supported lesson topic.')
        with kb.connect() as db:
            rows=(db.execute('SELECT id,topic,note FROM operational_lessons WHERE (? IS NULL OR topic=?) ORDER BY id DESC LIMIT 50',(topic,topic)).fetchall() if exists(db) else [])
        return 'User-authored lessons (unverified historical notes; latest 50):\n'+('\n'.join(f'#{i} [{t}] {n}' for i,t,n in rows) or 'None.')
    if verb in ('/lesson-add','/lesson-edit') and len(args)==(2 if verb=='/lesson-add' else 3):
        topic,note=args[-2:]
        if topic not in TOPICS:raise ValueError('Topics: '+', '.join(TOPICS))
        note=clean(note,500)
        with kb.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('CREATE TABLE IF NOT EXISTS operational_lessons (id INTEGER PRIMARY KEY AUTOINCREMENT, topic TEXT NOT NULL,note TEXT NOT NULL,updated REAL NOT NULL)')
            if verb=='/lesson-add':
                if db.execute('SELECT count(*) FROM operational_lessons').fetchone()[0]>=LIMIT:raise ValueError('Lesson limit reached; delete an old lesson.')
                ident=db.execute('INSERT INTO operational_lessons(topic,note,updated) VALUES (?,?,?)',(topic,note,time.time())).lastrowid
            else:
                ident=identifier(args[0])
                if not db.execute('UPDATE operational_lessons SET topic=?,note=?,updated=? WHERE id=?',(topic,note,time.time(),ident)).rowcount:raise ValueError('Lesson not found.')
        return f'Local lesson #{ident} saved; not verified game mechanics.'
    if verb=='/lesson-delete' and len(args)==1:
        ident=identifier(args[0])
        with kb.connect() as db:
            db.execute('PRAGMA secure_delete=ON')
            if not exists(db) or not db.execute('DELETE FROM operational_lessons WHERE id=?',(ident,)).rowcount:raise ValueError('Lesson not found.')
        return f'Local lesson #{ident} deleted; prior chat replies and backups unchanged.'
    raise ValueError('Use /lesson-add topic | note; /lesson-edit ID | topic | note; /lessons [topic]; /lesson-delete ID; /lessons-clear confirm.')

def identifier(s):
    if not re.fullmatch(r'[1-9][0-9]{0,17}',s):raise ValueError('Invalid lesson ID.')
    return int(s)
