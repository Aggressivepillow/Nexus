"""One stop list for every hauling contract, in a sensible order (2026-12-24).

The game log prints an objective for each leg: "New Objective: Deliver 0/48 SCU of Argon to <place>:" and "New
Objective: Pick up ... from <place>:", with the contract's and the objective's ids. The wording is the one other tools
read (covalex-relay and starglance, both MIT); it has not been seen in this player's own log. Only contracts logged
while Nexus runs are known, and the log never reports part deliveries.

The order is a rough guess from which planet or moon each place belongs to, never distances or a route. Kept on this PC
in DATA/hauling.json: places, goods and amounts only.
"""
import json
import re
import time
from pathlib import Path

from .safe_store import read,write

FORMAT='nexus-hauling-v1'
MAX=60
LIMIT=64*1024
OLD=48*3600           # a stop nobody finished or ended is dropped after this
LEG=re.compile(r'(Deliver|Pick ?up) (\d{1,6})/(\d{1,6}) SCU (?:of )?(.{1,60}) (to|from) (.{2,100}?)\s*:?',re.I)
ENDS=frozenset(('contract-complete','contract-failed','contract-withdrawn','mission-ended'))
KINDS=ENDS|{'objective-new','objective-complete','objective-failed','objective-withdrawn'}


def path(data=None):
    if data is None:from .core import DATA as data
    return Path(data)/'hauling.json'


def leg(text):
    """{'action','scu','cargo','place'} from an objective's words, or None when it is not a cargo leg. Pure."""
    m=LEG.fullmatch(' '.join(str(text).split()))
    if m is None:return None
    pick=m[1].casefold()!='deliver'
    if pick!=(m[5].casefold()=='from') or int(m[3])<=0:return None
    return {'action':'pick' if pick else 'drop','scu':int(m[3]),'cargo':m[4].strip(),'place':m[6].strip(' :')}


def same(stop,mission,objective,found):
    if mission and objective and stop['mission'] and stop['objective']:return (stop['mission'],stop['objective'])==(mission,objective)
    return found is not None and all(stop[k]==found[k] for k in ('action','scu','cargo','place'))


def apply(stops,event,now):
    """The stop list after one log event (game_log.Event). Pure."""
    if event.kind in ENDS:return [s for s in stops if not event.mission or s['mission']!=event.mission]
    if event.kind not in KINDS:return stops
    found=leg(event.full or event.name)
    kept=[s for s in stops if not same(s,event.mission,event.objective,found)]
    if event.kind=='objective-new' and found:
        kept.append({'mission':event.mission,'objective':event.objective,'at':now,**found})
    elif event.kind=='objective-new':return stops
    return kept[-MAX:]


def load(file=None,*,now=None):
    """The saved stops, oldest first. OSError when the file is held by another program."""
    data=read(file or path(),limit=LIMIT);now=time.time() if now is None else now
    rows=data.get('stops') if data.get('format')==FORMAT else None
    out=[]
    for r in (rows if isinstance(rows,list) else [])[-MAX:]:
        if (isinstance(r,dict) and r.get('action') in ('pick','drop') and type(r.get('scu')) is int
                and all(isinstance(r.get(k),str) for k in ('mission','objective','cargo','place'))
                and type(r.get('at')) in (int,float) and now-r['at']<=OLD):out.append(r)
    return out


def save(stops,file=None):
    write(file or path(),json.dumps({'format':FORMAT,'stops':stops[-MAX:]},indent=1),format=FORMAT,limit=LIMIT)


def follow(events,file=None,*,now=None):
    """Keep the saved list up to date from what the log just said."""
    wanted=[e for e in events if e.kind in KINDS]
    if not wanted:return
    now=time.time() if now is None else now;stops=load(file,now=now);before=list(stops)
    for event in wanted:stops=apply(stops,event,now)
    if stops!=before:save(stops,file)


def locate(place,known):
    """(system, planet or moon, place name) for a place as the log words it; blanks for what the records do not say."""
    low=place.casefold()
    hits=sorted((p for p in known if re.search(r'(?<!\w)'+re.escape(p['name'].casefold())+r'(?!\w)',low)),key=lambda p:low.find(p['name'].casefold()))
    system=next((s for s in ('Stanton','Pyro','Nyx') if re.search(r'\b'+s+r'\b',place,re.I)),'')
    if not hits:return system,'',low
    first=hits[0];body=first['name'] if first['kind'] in ('planet','moon') else first['parent']
    if len(hits)>1 and hits[-1]['kind'] in ('planet','moon'):body=hits[-1]['name']   # "Everus Harbor above Hurston"
    return first['system'] or system,body.casefold(),low


def jumps(a,b):
    if a[2]==b[2]:return 0
    if a[1] and a[1]==b[1]:return 1
    if a[0] and b[0]:return 2 if a[0]==b[0] else 6
    return 2


def waiting(stop,left):
    """A delivery waits for its own contract's pickups of the same goods."""
    return stop['action']=='drop' and any(o['action']=='pick' and o['mission']==stop['mission'] and o['cargo'].casefold()==stop['cargo'].casefold() for o in left)


def order(stops,known=()):
    """[(place, [stops])] visiting each place's due work together, nearest next, pickups before their deliveries. Pure."""
    left=list(stops);at=None;out=[]
    spots={s['place']:locate(s['place'],known) for s in left}
    while left:
        due={}
        for s in left:
            if not waiting(s,left):due.setdefault(s['place'],[]).append(s)
        if not due:due={left[0]['place']:[left[0]]}
        def cost(place):
            start=any(s['action']=='pick' for s in due[place])
            return (jumps(at,spots[place]) if at else 0 if start else 1,-len(due[place]),place)
        place=min(due,key=cost);here=due[place]
        left=[s for s in left if s not in here];at=spots[place]
        more=[s for s in left if s['place']==place and not waiting(s,left)]   # just picked up, delivered at the same place
        left=[s for s in left if s not in more]
        out.append((place,here+more))
    return out


def words(stop):
    return f"{'pick up' if stop['action']=='pick' else 'drop off'} {stop['scu']:,} SCU of {stop['cargo']}"


ASK=re.compile(r"(?:(?:what|where)(?: is|'s| are)? (?:my |the )?(?:next )?(?:hauling|haul|delivery|cargo) (?:stops?|list|run|route)(?: list)?"
               r"|(?:show|list|read)(?: me)? (?:my |the )?(?:hauling|haul|delivery|cargo) (?:stops?|list|route)(?: list)?"
               r"|(?:my |the )?(?:hauling|haul|delivery) (?:stops?|list|route)(?: list)?"
               r"|where (?:do|should) i (?:drop (?:off )?(?:my |the |this )?cargo|deliver(?: next)?|haul(?: to)?(?: next)?)(?: next)?)",re.I)
CLEAR=re.compile(r"(?:clear|reset|forget|delete|empty) (?:my |the )?(?:hauling|haul|delivery) (?:stops?|list|route)(?: list)?",re.I)


def parse(text):
    """'list', 'next', 'clear' or None. Pure."""
    if not isinstance(text,str) or len(text)>120:return None
    t=' '.join(text.replace('\u2019',"'").split()).rstrip(' ?.!')
    t=re.sub(r'^(?:(?:nexus|hey|ok|okay|so)[, ]+)+','',t,flags=re.I)
    if CLEAR.fullmatch(t):return 'clear'
    if ASK.fullmatch(t):return 'next' if re.search(r'\bnext\b',t,re.I) else 'list'
    return None


def reply(text,kb=None,file=None,*,reading=True,now=None):
    ask=parse(text)
    if ask is None:return None
    try:
        if ask=='clear':save([],file);return 'Your hauling list is empty now.'
        stops=load(file,now=now)
    except (OSError,ValueError):return 'I could not open the hauling list just now. Try again in a moment.'
    off='' if reading else ' The game log is not being read right now, so this may be out of date.'
    if not stops:return 'I have no hauling stops. I collect them from the game log when you accept a contract while I am running.'+off
    known=[]
    if kb is not None:
        from .place_ask import places
        import sqlite3
        try:
            with kb.connect() as db:known=places(db)
        except (sqlite3.Error,ValueError):pass
    plan=order(stops,known)
    lines=[f"{i}. {place}: "+'; '.join(words(s) for s in here)+'.' for i,(place,here) in enumerate(plan,1)]
    if ask=='next':return 'Next stop, '+lines[0][3:]+off
    aboard=most=0
    for _,here in plan:
        for s in here:
            aboard=max(0,aboard+(s['scu'] if s['action']=='pick' else -s['scu']));most=max(most,aboard)
    contracts=len({s['mission'] for s in stops if s['mission']})
    head=f"{len(plan)} stop{'s' if len(plan)!=1 else ''}"+(f" for {contracts} contract{'s' if contracts!=1 else ''}" if contracts else '')+', in a suggested order:'
    tail=(f'Most on board at once from these pickups: {most:,} SCU. ' if most else '')+'The order is a rough guess from planets and moons, not distances.'
    return '\n'.join([head,*lines,tail+off])
