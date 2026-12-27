"""Org nights on this PC: plan an operation, roles and sign-ups, who came, and the payout split (owner request 2026-12-21).

Star Citizen has no in-game org tools to read yet, and Nexus shares nothing between players, so the organizer keeps the
plan here and pastes the sheet into Discord. Everything is typed by the player. Start times are this PC's local time. A
spoken reminder is set half an hour before an operation that is less than a day away.
"""
import math
import re
import time
from datetime import datetime

from . import eastern
from .player_market import DAILY,SAFE_TRANSFER,typed_amount
from .player_tools import label

HELP=('/op-add title | 2026-12-27 8:00 PM | pilot 2, gunner 3, medic 1; /ops; /op number; /op-join number | player | role; /op-leave number | player; '
      '/op-came number | player, player; /op-share number | player | shares; /op-split number | income | costs; /op-remove number')
MAX_OPS=200;MAX_PLAYERS=100;MAX_ROLES=12;LEAD=1800;NEAR=86400
NEXT=re.compile(r"\b(?:when(?:'s| is)?|what(?:'s| is)?)\b.{0,15}\b(?:our |my |the )?next (?:org(?:ani[sz]ation)? )?(?:op|ops|operation|org (?:night|event|meet(?:ing|up)?))\b|\bnext org (?:op|operation|night|event)\b",re.I)
WHO=re.compile(r"\bwho(?:'s| is| has| have)?\b.{0,25}\b(?:coming|signed up|going|joining|in)\b.{0,25}\b(?:op|operation|org (?:night|event))\b|\b(?:what|which) roles?\b.{0,30}\b(?:open|missing|needed|left|need)\b.{0,25}\b(?:op|operation|org (?:night|event))\b",re.I)


def parse(text):
    """'next' or 'who' for a question about the next operation, else None. Pure."""
    if not isinstance(text,str) or not 3<=len(text.strip())<=160 or text.strip().startswith('/'):return None
    t=text.replace('\u2019',"'")
    return 'who' if WHO.search(t) else 'next' if NEXT.search(t) else None


def tables(db):
    db.execute('CREATE TABLE IF NOT EXISTS org_ops (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, at REAL NOT NULL, roles TEXT NOT NULL, reminder INTEGER NOT NULL DEFAULT 0)')
    db.execute('CREATE TABLE IF NOT EXISTS org_op_players (op INTEGER NOT NULL, player TEXT NOT NULL COLLATE NOCASE, role TEXT NOT NULL, came INTEGER NOT NULL DEFAULT 0, shares REAL NOT NULL DEFAULT 1, PRIMARY KEY(op,player))')


def start(text):
    text=' '.join(str(text).split())
    for form in ('%Y-%m-%d %H:%M','%Y-%m-%d %I:%M %p','%Y-%m-%d %I%p','%Y-%m-%d %I %p'):
        try:value=datetime.strptime(text,form)
        except ValueError:continue
        if 2020<=value.year<=2100:return eastern.epoch(value)
    raise ValueError('Write the start as date and time, for example 2026-12-27 8:00 PM.')


def roles(text):
    """'pilot 2, gunner x3, medic' -> [('pilot',2),('gunner',3),('medic',1)]"""
    out=[]
    for part in str(text).split(','):
        if not part.strip():continue
        match=re.fullmatch(r'\s*(.*?)(?:\s*[x×:]?\s*(\d{1,3}))?\s*',part);name=label(match[1]);count=int(match[2] or 1)
        if not 1<=count<=MAX_PLAYERS or any(name.casefold()==n.casefold() for n,_ in out):raise ValueError('List each role once with a count, for example pilot 2, gunner 3.')
        out.append((name,count))
    if not 1<=len(out)<=MAX_ROLES:raise ValueError(f'List 1 to {MAX_ROLES} roles, for example pilot 2, gunner 3.')
    return out


def number(text):
    text=str(text).strip().lstrip('#')
    if not text.isdecimal() or len(text)>9:raise ValueError('Give the operation number shown by /ops.')
    return int(text)


def get(db,ident):
    row=db.execute('SELECT id,title,at,roles,reminder FROM org_ops WHERE id=?',(ident,)).fetchone()
    if row is None:raise ValueError('No operation with that number. See /ops.')
    return row


def players(db,ident):return db.execute('SELECT player,role,came,shares FROM org_op_players WHERE op=? ORDER BY role COLLATE NOCASE,player LIMIT ?',(ident,MAX_PLAYERS)).fetchall()


def when(at):
    moment=eastern.wall(at);return f'{moment:%A}, {moment:%B} {moment.day}, {moment:%Y} at {eastern.clock(moment)}'


def open_roles(wanted,signed):
    counts={}
    for _,role,_,_ in signed:counts[role.casefold()]=counts.get(role.casefold(),0)+1
    return [(n,c-counts.get(n.casefold(),0)) for n,c in wanted if c>counts.get(n.casefold(),0)]


def sheet(db,ident):
    ident,title,at,wanted,_=get(db,ident);wanted=roles(wanted);signed=players(db,ident)
    lines=[f'{title} (operation {ident})',when(at)+" (organizer's local time)"]
    for name,count in wanted:
        here=[p+(' (came)' if came else '') for p,r,came,_ in signed if r.casefold()==name.casefold()]
        lines.append(f'  {name} {len(here)}/{count}: '+(', '.join(here) or 'open'))
    free=open_roles(wanted,signed)
    return '\n'.join(lines+['Still needed: '+(', '.join(f'{c} {n}' for n,c in free) if free else 'nobody, every role is filled')+'.'])


def coming(db,now):return db.execute('SELECT id FROM org_ops WHERE at>=? ORDER BY at,id LIMIT 1',(now-3600,)).fetchone()


def listing(db,now):
    rows=db.execute('SELECT id,title,at,roles FROM org_ops ORDER BY at DESC,id DESC LIMIT ?',(MAX_OPS,)).fetchall()
    if not rows:return 'No operations yet. Add one: /op-add title | 2026-12-27 8:00 PM | pilot 2, gunner 3, medic 1'
    def line(i,title,at,wanted):
        signed=players(db,i);return f"  {i}. {title}, {when(at)}, {len(signed)} of {sum(c for _,c in roles(wanted))} signed up"
    ahead=[line(*r) for r in reversed(rows) if r[2]>=now-3600];past=[line(*r) for r in rows if r[2]<now-3600][:10]
    return '\n'.join((['Coming up:']+ahead if ahead else ['Nothing coming up.'])+(['Past:']+past if past else []))


def split(db,ident,income,costs):
    """Income less costs, shared by who came (or everyone signed up when attendance is not recorded). Whole aUEC."""
    ident,title,*_=get(db,ident);signed=players(db,ident);came=[p for p in signed if p[2]] or signed
    if not came:raise ValueError('Nobody is signed up for that operation yet.')
    net=income-costs
    if net<=0:return f'{title}: income {income:,} less costs {costs:,} leaves nothing to share ({net:,} aUEC).'
    weight=sum(p[3] for p in came);paid=[(p[0],math.floor(net*p[3]/weight),p[3]) for p in came];left=net-sum(v for _,v,_ in paid)
    lines=[f"{title}: {income:,} income less {costs:,} costs leaves {net:,} aUEC for {len(came)} player{'s' if len(came)!=1 else ''}"+('' if any(p[2] for p in signed) else ' (nobody is marked as came, so everyone signed up is counted)')+'.']
    lines.extend(f'  {n}: {v:,} aUEC'+(f' ({s:g} shares)' if s!=1 else '')+(f', in {math.ceil(v/SAFE_TRANSFER)} transfers' if v>SAFE_TRANSFER else '') for n,v,s in paid)
    if left:lines.append(f'  Left over from rounding: {left} aUEC.')
    if net>DAILY:lines.append(f'Players report a sending limit of about {DAILY:,} aUEC a day, so this takes more than one day.')
    return '\n'.join(lines)


def remind(kb,book,now=None):
    """Set the spoken reminder for operations that start within a day and have none yet. Returns how many were set."""
    from .timed_reminders import MIN_SECONDS
    now=time.time() if now is None else now;done=0
    with kb.connect() as db:
        tables(db)
        for ident,title,at in db.execute('SELECT id,title,at FROM org_ops WHERE reminder=0 AND at>? AND at<=? ORDER BY at LIMIT 10',(now,now+NEAR)).fetchall():
            seconds=at-LEAD-now
            if seconds<MIN_SECONDS:continue
            try:made=book.add(seconds,f'{title[:80]} starts in 30 minutes',now=now)
            except ValueError:break   # the reminder list is full; the next launch tries again
            db.execute('UPDATE org_ops SET reminder=? WHERE id=?',(made.id,ident));done+=1
    return done


def notice(kb,now=None):
    """One launch line for an operation in the next 24 hours, or ''."""
    now=time.time() if now is None else now
    with kb.connect() as db:
        tables(db);row=db.execute('SELECT id,title,at,roles FROM org_ops WHERE at>? AND at<=? ORDER BY at LIMIT 1',(now,now+NEAR)).fetchone()
        if row is None:return ''
        free=open_roles(roles(row[3]),players(db,row[0]))
    return f'Org operation {row[0]}: {row[1]}, {when(row[2])}.'+(' Still needed: '+', '.join(f'{c} {n}' for n,c in free)+'.' if free else ' Every role is filled.')


def reply(kb,ask,values=None,*,spoken=False,now=None):
    now=time.time() if now is None else now
    with kb.connect() as db:
        tables(db);found=coming(db,now)
        if found is None:return 'You have no org operation planned.'+('' if spoken else ' Add one: /op-add title | 2026-12-27 8:00 PM | pilot 2, gunner 3, medic 1')
        if not spoken:return sheet(db,found[0])
        ident,title,at,wanted,_=get(db,found[0]);signed=players(db,ident);free=open_roles(roles(wanted),signed)
        need=' Still needed: '+', '.join(f'{c} {n}' for n,c in free)+'.' if free else ' Every role is filled.'
        if ask=='next':return f'{title} is on {when(at)}.'+need
        return f"{len(signed)} signed up for {title}"+(': '+', '.join(p for p,*_ in signed[:8]) if signed else '')+'.'+need


def reminders():
    from .timed_reminders import shared
    return shared()


def command(kb,verb,args,now=None):
    if verb not in ('/op-add','/ops','/op','/op-join','/op-leave','/op-came','/op-share','/op-split','/op-remove'):return None
    args=[] if args==[''] else args;now=time.time() if now is None else now
    need={'/op-add':3,'/ops':0,'/op':1,'/op-join':3,'/op-leave':2,'/op-came':2,'/op-share':3,'/op-remove':1}
    if verb=='/op-split' and len(args) not in (2,3) or verb in need and len(args)!=need[verb]:raise ValueError('Use '+next(p for p in HELP.split('; ') if p.split()[0]==verb)+'.')
    if verb=='/op-add':
        title,at,wanted=label(args[0]),start(args[1]),roles(args[2])
        if at<=now:raise ValueError('That start time has passed.')
        with kb.connect() as db:
            tables(db)
            if db.execute('SELECT count(*) FROM org_ops').fetchone()[0]>=MAX_OPS:raise ValueError(f'{MAX_OPS} operations is the limit. Remove old ones first.')
            ident=db.execute('INSERT INTO org_ops(title,at,roles) VALUES (?,?,?)',(title,at,', '.join(f'{n} {c}' for n,c in wanted))).lastrowid;text=sheet(db,ident)
        return text+('\nA spoken reminder is set for 30 minutes before.' if remind(kb,reminders(),now) else '')
    with kb.connect() as db:
        tables(db)
        if verb=='/ops':return listing(db,now)
        ident=number(args[0]);row=get(db,ident)
        if verb=='/op':return sheet(db,ident)
        if verb=='/op-join':
            player=label(args[1]);wanted=roles(row[3]);role=next((n for n,_ in wanted if n.casefold()==args[2].strip().casefold()),None)
            if role is None:raise ValueError('Choose one of its roles: '+', '.join(n for n,_ in wanted)+'.')
            others=[p for p in players(db,ident) if p[0].casefold()!=player.casefold()]
            if not any(n==role for n,_ in open_roles(wanted,others)):raise ValueError(f'Every {role} place is taken. See /op {ident}.')
            db.execute('INSERT INTO org_op_players(op,player,role) VALUES (?,?,?) ON CONFLICT(op,player) DO UPDATE SET role=excluded.role',(ident,player,role));return sheet(db,ident)
        if verb=='/op-came':
            names=[label(n) for n in args[1].split(',') if n.strip()];signed={p[0].casefold() for p in players(db,ident)};missing=[n for n in names if n.casefold() not in signed]
            if not names or missing:raise ValueError('Not signed up: '+', '.join(missing)+'. Add them with /op-join first.' if missing else 'Name who came, separated by commas.')
            db.execute('UPDATE org_op_players SET came=0 WHERE op=?',(ident,));db.executemany('UPDATE org_op_players SET came=1 WHERE op=? AND player=?',[(ident,n) for n in names]);return sheet(db,ident)
        if verb=='/op-split':return split(db,ident,typed_amount(args[1]),0 if len(args)<3 or args[2].strip() in ('','0') else typed_amount(args[2]))
        if verb in ('/op-leave','/op-share'):
            player=label(args[1])
            if verb=='/op-leave':changed=db.execute('DELETE FROM org_op_players WHERE op=? AND player=?',(ident,player)).rowcount
            else:
                try:shares=float(args[2])
                except ValueError as exc:raise ValueError('Shares must be a number, for example 2 or 0.5.') from exc
                if not 0<shares<=100:raise ValueError('Shares must be above 0 and at most 100.')
                changed=db.execute('UPDATE org_op_players SET shares=? WHERE op=? AND player=?',(shares,ident,player)).rowcount
            if not changed:raise ValueError('That player is not signed up.')
            return sheet(db,ident)
        db.execute('DELETE FROM org_op_players WHERE op=?',(ident,));db.execute('DELETE FROM org_ops WHERE id=?',(ident,))
    if row[4]:reminders().cancel(row[4],due=row[2]-LEAD)
    return f'Removed {row[1]}.'
