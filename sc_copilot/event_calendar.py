"""Seasonal events: what is on, what comes next, and when an event usually runs (owner request 2026-12-21).

Holidays with a fixed date in the game's lore are exact. Expos, Fleet Week and the other sale-week events move every year,
so their windows come from the real dates of past years, listed in USUAL and checked against starcitizen.tools on
2026-12-21, and every answer calls them "usual". CIG announces the real dates; /event-set saves those and they win over
the usual ones. Local only: nothing is fetched. Contracts for an event come from the saved mission records.
"""
import re
from datetime import date,datetime,timedelta

from .player_tools import label

HELP='/events; /event-set name | first day | last day | note; /event-remove name'
SOON=60;NOTICE=7;MAX_OWN=100;MAX_DAYS=92
# name -> (what players say, first day, last day, exact?, what it is, dates of past years)
USUAL={
    'Red Festival':(r"red festival|lunar new year",(1,20),(2,20),False,'the Lunar New Year celebration, with themed paints',''),
    'Coramor':(r"coramor|valentine'?s?(?: day)?",(2,11),(2,11),True,"the UEE's Valentine's Day",''),
    'Stella Fortuna':(r"stella fortuna|st\.? patrick'?s?(?: day)?",(3,15),(3,15),True,"the UEE's St. Patrick's Day",''),
    'Triggerfish':(r"triggerfish|april fools?'?(?: day)?",(4,1),(4,1),True,"the UEE's April Fools' Day",''),
    'Invictus Launch Week':(r"invictus(?: launch week)?|fleet week|ilw|defense ?con",(5,14),(5,30),False,
        'the Navy show with ship displays, test flights and a free-fly; in 2026 Drake DefenseCon took its place','May 17 to 29, 2024; May 15 to 27, 2025; May 14 to 27, 2026 (DefenseCon)'),
    'First Contact Day':(r"first contact(?: day)?|alien week",(6,12),(6,12),True,'the holiday for first contact with the Banu, usually with alien ship sales',''),
    'Foundation Festival':(r"foundation festival",(7,1),(7,31),False,'the month of helping new players, usually with a free-fly',''),
    'Ship Showdown':(r"ship showdown",(8,20),(9,15),False,'the community vote for the best ship',''),
    'Pirate Week':(r"pirate week|talk like a pirate(?: day)?",(9,15),(9,24),False,'pirate paints and Pirate Swarm in Arena Commander, around September 19',''),
    'Citizen Day':(r"citizen day",(10,10),(10,10),True,'the holiday for UEE Citizens',''),
    'Day of the Vara':(r"(?:day of (?:the )?)?vara|halloween",(10,27),(10,27),True,"the UEE's Halloween",''),
    'Intergalactic Aerospace Expo':(r"iae|intergalactic aerospace expo|aerospace expo|the expo|anniversary sale",(11,13),(12,5),False,
        'the big ship expo with free test flights and a free-fly','November 22 to December 5, 2024; November 20 to December 3, 2025; November 13 to 27, 2026'),
    'Luminalia':(r"luminalia",(12,22),(12,22),True,"the UEE's gift-giving holiday; the game's gift contracts usually run for some weeks around it",''),
}
DYNAMIC=(('XenoThreat',r"xeno ?threat"),('Jumptown',r"jump ?town"),('Nine Tails Lockdown',r"nine ?tails lockdown"),('Siege of Orison',r"siege of orison"))
LIST=re.compile(r"\b(?:what|which|any|are there|is there|when(?:'s| is)?|list|show(?: me)?)\b.{0,30}\b(?:(?:in-?game|seasonal|upcoming|next|current|special) (?:star citizen )?events?|events? (?:are |is )?(?:on|running|coming(?: up)?|happening|live|now|today|this (?:week|month)|next (?:week|month)|calendar)|holidays? (?:coming|now|next)|next holiday)\b|\bevents? calendar\b|\bwhat events are (?:there|on)\b",re.I)
WHEN=re.compile(r"\b(?:when|what(?:'s| is)?|is|are|how long|date|dates|start|starts|begin|end|ends|over|contracts?|missions?|tell me about)\b",re.I)
JOBS=re.compile(r"\b(?:contracts?|missions?|jobs?)\b",re.I)


def parse(text):
    """{'event': name or None, 'jobs': bool} for an event question, else None. Pure."""
    if not isinstance(text,str) or not 3<=len(text.strip())<=160 or text.strip().startswith('/'):return None
    t=text.replace('\u2019',"'")
    if WHEN.search(t):
        for name,row in USUAL.items():
            if re.search(r'\b(?:'+row[0]+r')\b',t,re.I) and (JOBS.search(t) or re.search(r"\bwhen\b|\bhow long\b|\bdates?\b|\bstill (?:on|running)\b|\b(?:start|end|begin)s?\b|\b(?:on|over|running|live)(?: now| yet)?\W*$|\bwhat(?:'s| is)\b|\btell me about\b",t,re.I)):
                return {'event':name,'jobs':bool(JOBS.search(t))}
        for name,words in DYNAMIC:
            if re.search(r'\b(?:'+words+r')\b',t,re.I) and (re.search(r'\b(?:'+words+r') (?:event )?(?:contracts?|missions?|jobs?)\b',t,re.I) or re.search(r"\bwhen\b|\b(?:on|running|live|active)(?: now| right now)?\W*$",t,re.I)):return {'event':name,'jobs':bool(JOBS.search(t))}
    return {'event':None,'jobs':False} if LIST.search(t) else None


def day(text):
    try:value=datetime.strptime(str(text).strip(),'%Y-%m-%d').date()
    except ValueError as exc:raise ValueError('Write dates as year-month-day, for example 2027-05-14.') from exc
    if not 2020<=value.year<=2100:raise ValueError('That year is out of range.')
    return value


def tables(db):
    db.execute('CREATE TABLE IF NOT EXISTS my_events (name TEXT PRIMARY KEY COLLATE NOCASE, first TEXT NOT NULL, last TEXT NOT NULL, note TEXT NOT NULL)')
    db.execute('CREATE TABLE IF NOT EXISTS my_events_told (name TEXT, first TEXT, PRIMARY KEY(name,first))')


def canonical(name):
    """The calendar's own name when the player's words mean one of its events ('IAE'), else the words themselves."""
    name=label(name)
    return next((n for n,row in USUAL.items() if re.fullmatch(row[0],name,re.I)),next((n for n,words in DYNAMIC if re.fullmatch(words,name,re.I)),name))


def own(kb):
    with kb.connect() as db:
        tables(db);out=[]
        for name,first,last,note in db.execute('SELECT name,first,last,note FROM my_events ORDER BY first LIMIT ?',(MAX_OWN,)):
            try:out.append(dict(name=name,first=day(first),last=day(last),note=note,exact=True,own=True))
            except ValueError:continue
    return out


def usual(name,today):
    """The next (or current) usual window of a calendar event."""
    _,first,last,exact,what,_=USUAL[name]
    for year in (today.year,today.year+1):
        end=date(year,*last)
        if end>=today:return dict(name=name,first=date(year,*first),last=end,note=what,exact=exact,own=False)


def upcoming(kb,today,within=SOON):
    """Events running or starting within some days. Dates the player saved replace the usual window near them."""
    mine=own(kb);rows=[e for e in mine if e['last']>=today]
    for name in USUAL:
        event=usual(name,today)
        # A saved date for the same year's event wins, also once that event is over.
        if not any(e['name'].casefold()==name.casefold() and abs((e['first']-event['first']).days)<=MAX_DAYS for e in mine):rows.append(event)
    return sorted((e for e in rows if (e['first']-today).days<=within),key=lambda e:(e['first'],e['name']))


def says(d,today=None):return f"{d:%B} {d.day}"+(f', {d.year}' if today is not None and d.year!=today.year else '')


def when(e,today):
    span=says(e['first'],today) if e['first']==e['last'] else f"{says(e['first'])} to {says(e['last'],today)}"
    if e['first']<=today<=e['last']:
        if e['first']==e['last']:return 'is today' if e['exact'] else 'is usually about now'
        return f"is on until {says(e['last'],today)}" if e['exact'] else f'usually falls within {span}, so it may be on now'
    left=(e['first']-today).days;ahead='tomorrow' if left==1 else f'in {left} days'
    return (f'is {span}, {ahead}' if e['first']==e['last'] else f'runs {span}, starting {ahead}') if e['exact'] else f'usually falls within {span}'


def contracts(kb,name):
    """How many different released contracts in the saved records carry the event's name."""
    word=name.split()[0]
    with kb.connect() as db:
        return [n for n, in db.execute("SELECT DISTINCT name FROM records WHERE category='missions' AND name LIKE ? ORDER BY name LIMIT 50",('%'+word+'%',))]


def jobs_line(found,name,spoken):
    if not found:return f' My mission records have no contracts named after {name}.'
    listed=', '.join(found[:2 if spoken else 6])
    return f" My mission records have {'at least ' if len(found)>=50 else ''}{len(found)} {name} contract{'s' if len(found)!=1 else ''}: {listed}. Some may only show up while the event is on."


def reply(kb,ask,values=None,*,spoken=False,today=None):
    today=today or date.today()
    if ask['event'] is None:
        rows=upcoming(kb,today)
        if not rows:
            following=min((usual(n,today) for n in USUAL),key=lambda e:e['first'])
            return f"Nothing in the next {SOON} days. Next is {following['name']}, which {when(following,today)}."
        if spoken:return ' '.join(f"{e['name']} {when(e,today)}." for e in rows[:2])
        lines=['Events']+[f"  {e['name']} {when(e,today)}."+(f" {e['note'][0].upper()+e['note'][1:]}." if e['note'] else '')+(' (your entry)' if e['own'] else '') for e in rows]
        return '\n'.join(lines+['"Usually" means past years; CIG announces the real dates. Save them with /event-set name | first day | last day.'])
    name=ask['event'];mine=[e for e in own(kb) if e['name'].casefold()==name.casefold() and e['last']>=today]
    if name not in USUAL:
        if mine:return f"{mine[0]['name']} {when(mine[0],today)}."+(jobs_line(contracts(kb,name),name,spoken) if not spoken else '')
        return f"{name} has no fixed season, so I can't tell whether it's on. Check the contract manager or CIG's announcement; /event-set can save its dates."+(jobs_line(contracts(kb,name),name,spoken) if ask['jobs'] else '')
    event=mine[0] if mine else next((e for e in upcoming(kb,today,366) if e['name']==name),None) or usual(name,date(today.year+1,1,1))
    text=f"{name} {when(event,today)}."
    if not spoken:
        _,_,_,_,what,past=USUAL[name];text+=f" It's {what}."
        if past:text+=f' Past dates: {past}.'
        if not event['exact']:text+=" CIG announces the real dates."
    return text+(jobs_line(contracts(kb,name),name,spoken) if ask['jobs'] or not spoken and contracts(kb,name) else '')


def notice(kb,today=None,*,mark=True):
    """One launch line for events that are on or start within a week, once per event and year, or ''."""
    today=today or date.today()
    rows=[e for e in upcoming(kb,today,NOTICE) if e['exact'] or e['first']<=today]
    with kb.connect() as db:
        tables(db);told={(n,f) for n,f in db.execute('SELECT name,first FROM my_events_told')}
        fresh=[e for e in rows if (e['name'],e['first'].isoformat()) not in told]
        if mark and fresh:
            db.executemany('INSERT OR IGNORE INTO my_events_told VALUES (?,?)',[(e['name'],e['first'].isoformat()) for e in fresh])
            db.execute('DELETE FROM my_events_told WHERE first<?',((today-timedelta(days=400)).isoformat(),))
    return 'Event calendar: '+' '.join(f"{e['name']} {when(e,today)}." for e in fresh[:3]) if fresh else ''


def command(kb,verb,args):
    args=[] if args==[''] else args
    if verb=='/events' and not args:return reply(kb,{'event':None,'jobs':False})
    if verb=='/event-set':
        if len(args) not in (3,4):raise ValueError('Use /event-set name | first day | last day | optional note.')
        name=canonical(args[0]);first,last=day(args[1]),day(args[2]);note=label(args[3]) if len(args)==4 and args[3].strip() else ''
        if not 0<=(last-first).days<=MAX_DAYS:raise ValueError(f'The last day must be on or after the first, within {MAX_DAYS} days.')
        with kb.connect() as db:
            tables(db)
            if db.execute('SELECT count(*) FROM my_events WHERE name<>?',(name,)).fetchone()[0]>=MAX_OWN:raise ValueError(f'{MAX_OWN} events is the limit. Remove one first.')
            db.execute('INSERT OR REPLACE INTO my_events VALUES (?,?,?,?)',(name,first.isoformat(),last.isoformat(),note))
        return f'Saved: {name}, {first.isoformat()} to {last.isoformat()}.'
    if verb=='/event-remove':
        if len(args)!=1:raise ValueError('Use /event-remove name.')
        with kb.connect() as db:
            tables(db);gone=db.execute('DELETE FROM my_events WHERE name=?',(canonical(args[0]),)).rowcount
        return 'Removed your dates for that event.' if gone else 'You have no saved dates for that event.'
    return None
