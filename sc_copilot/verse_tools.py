"""Executive hangar and keycard timers, RSI's server status and which server shard the player is on.

The hangar's light cycle runs on a server clock the game does not tell. Nexus takes its start from the MIT-licensed
community tracker ArkanisCorporation/Exec-Hangar (notice in third_party/licences; one fixed public file) or from what
the player saw ("the executive hangar just opened"). Status comes from RSI's own status feed. Both are fetched only
when asked, never in private mode. The shard comes from the Game.log join line; the server's address is never read.
"""
import json
import math
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

from .timed_reminders import describe

HANGAR_URL='https://raw.githubusercontent.com/ArkanisCorporation/Exec-Hangar/main/config.json'
STATUS_URL='https://status.robertsspaceindustries.com/index.xml'
HANGAR_MAX=32*1024
STATUS_MAX=2*1024*1024
OPEN_S,CLOSED_S=3900.0,7200.0     # 65 minutes open, 120 closed (the tracker's figures for 5.0)
REFRESH=6*3600                    # a saved start is asked for again after this
OLD=14*86400                      # a shared start this old may be out
TAIL=64*1024*1024                 # furthest back in Game.log a join line is looked for
TIMERS={'blue':(15,'Blue keycard terminal should be ready again'),'comp':(30,'Compboard should be ready again'),
        'red':(30,'Red keycard should be ready again')}

_HANGAR=r'(?:(?:pyam )?(?:exec|executive) hangars?|pyam hangars?)'
PHRASES=tuple((kind,re.compile(pattern)) for kind,pattern in (
    ('saw-open',rf'(?:the )?{_HANGAR} (?:has )?just (?:opened|went green|gone green|turned green)'),
    ('saw-closed',rf'(?:the )?{_HANGAR} (?:has )?just (?:closed|shut|went dark|gone dark)'),
    ('hangar',rf'(?:is|are) (?:the )?{_HANGAR} (?:open|closed|online|offline)(?: (?:right )?now)?'),
    ('hangar',rf'when (?:does|will|do) (?:the )?{_HANGAR} (?:next )?(?:open|close)s?(?: again| next)?'),
    ('hangar',rf'when (?:is|are) (?:the )?(?:next )?{_HANGAR}(?: next)?(?: (?:open|opening|closing))?'),
    ('hangar',rf'how long (?:until|till|before|is) (?:the )?{_HANGAR}(?: (?:opens|closes|is open|is closed|open for|stays open))?'),
    ('hangar',rf'(?:(?:what\'s|what is|check|show me) (?:the )?)?{_HANGAR} (?:timer|status|lights|schedule)'),
    ('blue',r'(?:start|set) (?:a |the |my )?(?:blue )?key ?card (?:terminal )?timer'),
    ('comp',r'(?:start|set) (?:a |the |my )?comp ?-?board timer'),
    ('red',r'(?:start|set) (?:a |the |my )?red key ?card timer'),
    ('status',r'(?:is|are) (?:the )?(?:star citizen |rsi )?(?:servers?|persistent universe|p ?u) (?:up|down|ok|okay|online|offline|having (?:problems|issues|trouble))(?: (?:right )?now)?'),
    ('status',r'(?:(?:what\'s|what is|check) (?:the )?)?(?:rsi )?server status'),
    ('shard',r'(?:what|which) (?:server|shard)(?: region)? (?:am i|are we) (?:on|in)'),
    ('shard',r'(?:what\'s|what is) (?:my|our) (?:server|shard)(?: region| number| id)?'),
))
LEAD=re.compile(r'^(?:(?:hey |ok |okay )?nexus[, ]+)?(?:(?:please|can you|could you|tell me) )*')
SAVES={'saw-open','saw-closed','blue','comp','red'}


def parse(text):
    """The kind when the whole sentence is one of these, else None."""
    if not isinstance(text,str) or len(text)>120 or text.lstrip().startswith('/'):return None
    phrase=LEAD.sub('',' '.join(text.casefold().replace('\u2019',"'").strip().rstrip('?.! ').split()),count=1)
    phrase=re.sub(r'[, ]+please$','',phrase)
    return next((kind for kind,pattern in PHRASES if pattern.fullmatch(phrase)),None)


# ---- fetching --------------------------------------------------------------------------------------------------

def fetch(url,limit,opener=None):
    """One of the two fixed addresses above. No redirects, no proxy, size capped."""
    from .core import NoRedirect
    from .release import VERSION
    if url not in (HANGAR_URL,STATUS_URL):raise ValueError('Unknown address.')
    opener=opener or urllib.request.build_opener(NoRedirect(),urllib.request.ProxyHandler({}))
    with opener.open(urllib.request.Request(url,headers={'User-Agent':'Nexus/'+VERSION}),timeout=8) as response:
        raw=response.read(limit+1)
    if len(raw)>limit:raise ValueError('Reply is too large.')
    return raw


# ---- executive hangar ------------------------------------------------------------------------------------------

def _number(value,low,high):
    return float(value) if type(value) in (int,float) and math.isfinite(value) and low<=value<=high else None


def shared_cycle(raw,now):
    """{'start','open','closed','at'} from the tracker's config.json; ValueError when it is not usable."""
    data=json.loads(raw.decode('utf-8'))
    times=data.get('serverStartTimes') if isinstance(data,dict) else None
    if not isinstance(times,dict):raise ValueError('No hangar times.')
    stamp=times.get('initialOpenTime')
    if not isinstance(stamp,str) or len(stamp)>40:raise ValueError('No start time.')
    start=datetime.fromisoformat(stamp.replace('Z','+00:00'))
    if start.tzinfo is None:raise ValueError('Start time has no time zone.')
    opened=_number(times.get('openDurationMs'),60000,86400000);closed=_number(times.get('closeDurationMs'),60000,86400000)
    start=_number(start.timestamp(),now-400*86400,now+2*86400)
    if opened is None or closed is None or start is None:raise ValueError('Hangar times are out of range.')
    return {'start':start,'open':opened/1000,'closed':closed/1000,'at':now}


def load(path,now):
    """Saved {'shared': cycle, 'mine': cycle}; anything unusable is left out."""
    try:
        with Path(path).open('rb') as stream:data=json.loads(stream.read(HANGAR_MAX).decode('utf-8'))
    except (OSError,ValueError,RecursionError):return {}
    out={}
    for key in ('shared','mine'):
        row=data.get(key) if isinstance(data,dict) else None
        if not isinstance(row,dict):continue
        start=_number(row.get('start'),0,now+2*86400);opened=_number(row.get('open'),60,86400)
        closed=_number(row.get('closed'),60,86400);at=_number(row.get('at'),0,now+86400)
        if None not in (start,opened,closed,at):out[key]={'start':start,'open':opened,'closed':closed,'at':at}
    return out


def save(path,data):
    from .safe_store import locked,write
    if locked(path):raise OSError('The hangar timer file is in use.')
    write(path,json.dumps(data),limit=HANGAR_MAX)


def current(data):
    """(cycle, 'you'|'shared') : the newer of what the player saw and the tracker's start."""
    mine,shared=data.get('mine'),data.get('shared')
    if mine and (not shared or mine['at']>=shared['start']):
        return ({**mine,'open':shared['open'],'closed':shared['closed']} if shared else mine),'you'
    return (shared,'shared') if shared else (None,'')


def phase(cycle,now):
    """(open?, seconds until it changes, green lights 0-5)."""
    opened,closed=cycle['open'],cycle['closed']
    into=(now-cycle['start'])%(opened+closed)
    if into<opened:     # the lights go out one by one; the last few minutes are dark
        step=opened*12/65
        return True,opened-into,max(0,5-int(into//step))
    into-=opened
    return False,closed-into,min(4,int(into//(closed/5)))


def hangar_line(data,now,failed=False):
    cycle,source=current(data)
    if cycle is None:
        return ('I could not get the executive hangar timer. ' if failed else 'I do not have the executive hangar timer. ')+\
               'When you see it change, tell me "the executive hangar just opened" and I will count from there.'
    opened,left,lights=phase(cycle,now);span=describe(max(60,math.ceil(left/60)*60))
    text=(f'The executive hangar is open for about another {span}.' if opened else f'The executive hangar is closed. It opens in about {span}.')
    text+=f' {lights} of 5 lights should be green.'
    if source=='you':return text+' That is counted from when you saw it change.'
    text+=' That is from the community tracker.'
    if now-cycle['start']>OLD:text+=' Its start time is over two weeks old, so it may be out.'
    elif failed:text+=' I could not refresh it just now.'
    return text


def hangar(path,now,*,private=False,get=None):
    """Answer "is the executive hangar open?", refreshing the tracker's start when it is old."""
    data=load(path,now);shared=data.get('shared');failed=False;get=get or fetch
    if not private and (not shared or now-shared['at']>REFRESH):
        try:
            data['shared']=shared_cycle(get(HANGAR_URL,HANGAR_MAX),now)
            try:save(path,data)
            except OSError:pass
        except (OSError,ValueError,TypeError,RecursionError):failed=True
    return hangar_line(data,now,failed)


def saw(path,kind,now):
    """The player watched it change: count from this moment."""
    data=load(path,now);cycle,_=current(data)
    opened,closed=(cycle['open'],cycle['closed']) if cycle else (OPEN_S,CLOSED_S)
    data['mine']={'start':now if kind=='saw-open' else now-opened,'open':opened,'closed':closed,'at':now}
    save(path,data)
    return ('Noted: open now. It should stay open about ' if kind=='saw-open' else 'Noted: closed now. It should open again in about ')+\
           describe(opened if kind=='saw-open' else closed)+'.'


# ---- server status ---------------------------------------------------------------------------------------------

def status_line(raw):
    """From RSI's status feed, where a finished notice's title starts with "[Resolved]"."""
    head=raw[:4000].upper()
    if b'<!DOCTYPE' in head or b'<!ENTITY' in raw.upper():raise ValueError('Unexpected feed.')
    root=ET.fromstring(raw)
    items=root.findall('./channel/item')[:50]
    if not items:raise ValueError('Empty feed.')
    titles=[' '.join((i.findtext('title') or '').split())[:140] for i in items]
    live=[t for t in titles if t and not t.casefold().startswith('[resolved]')]
    if live:return 'RSI has an open notice: '+'; '.join(t.rstrip('.') for t in live[:3])+'.'
    return 'RSI lists no open incident or maintenance.'


def status(*,private=False,get=None):
    if private:return 'Private mode is on, so I did not go online to check the server status.'
    try:return status_line((get or fetch)(STATUS_URL,STATUS_MAX))
    except (OSError,ValueError,ET.ParseError):return "I could not read RSI's status page just now."


# ---- shard -----------------------------------------------------------------------------------------------------

JOIN=re.compile(rb'<Join PU> address\[[^\]\r\n]{0,64}\] port\[\d{0,6}\] shard\[([A-Za-z0-9_-]{1,64})\]')
REGIONS=(('use','a US East'),('usw','a US West'),('us','a US'),('eu','a European'),('apse','an Australian'),('ap','an Asia Pacific'))


def last_shard(path,block=1024*1024,limit=TAIL):
    """The shard name of the newest join line in Game.log, or ''."""
    with Path(path).open('rb') as stream:
        end=stream.seek(0,2);low=max(0,end-limit);after=b''
        while end>low:
            start=max(low,end-block);stream.seek(start);chunk=stream.read(end-start)+after
            found=JOIN.findall(chunk)
            if found:return found[-1].decode('ascii')
            after=chunk[:300];end=start
    return ''


def shard_line(shard):
    if not shard:return 'I have not seen you join a server in the current log.'
    parts=shard.lower().split('_')
    region=next((name for part in parts for key,name in REGIONS if part.startswith(key)),'')
    number=parts[-1] if len(parts)>2 and parts[-1].isdigit() else ''
    text=f'The last server you joined is {region or "a"} shard' if region else 'The last shard you joined is'
    return text+(f' number {number.lstrip("0") or "0"}' if number else '')+f' ({shard}).'
