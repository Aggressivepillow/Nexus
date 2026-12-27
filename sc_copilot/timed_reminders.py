"""Player-requested timed reminders ("remind me in 20 minutes to check my refinery").

Plain logic only: parsing, a bounded reminder book and an optional JSON file. The Qt window owns the
1-second timer and speech. Reminders never touch the game: they only show text and speak when due.
Other features (refinery timers) can add entries with their own ``kind``.
"""
import json
import re
import threading
import time
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
from pathlib import Path
from . import eastern

MIN_SECONDS=10
MAX_SECONDS=24*3600
MAX_ACTIVE=20
MAX_TEXT=160
MAX_FILE_BYTES=64*1024
MISSED_KEEP_SECONDS=12*3600  # overdue entries found at start-up older than this are dropped silently
KINDS=('reminder','refinery','timer')

_UNITS={'s':1,'sec':1,'secs':1,'second':1,'seconds':1,'m':60,'min':60,'mins':60,'minute':60,'minutes':60,
        'h':3600,'hr':3600,'hrs':3600,'hour':3600,'hours':3600}
_ONES=dict(zip('zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split(),range(20)))
_TENS={'twenty':20,'thirty':30,'forty':40,'fifty':50,'sixty':60,'seventy':70,'eighty':80,'ninety':90}
_WORDS='|'.join(sorted(list(_ONES)+list(_TENS)+['a','an','half','couple','few'],key=len,reverse=True))
_NUM=rf'(?:\d+(?:\.\d+)?|(?:{_WORDS})(?:[\s-](?:{"|".join(_ONES)}))?)'
_UNIT='|'.join(sorted(_UNITS,key=len,reverse=True))
_PART=rf'{_NUM}\s*(?:{_UNIT})(?![a-z])'
# "in 1 hour and 30 minutes", "in 1h30m", "in half an hour", "in an hour and a half", "in 90 min"
_DURATION=rf'(?:half\s+an?\s+hour|{_PART}(?:\s*(?:,|and)?\s*{_PART})*(?:\s+and\s+a\s+half)?)'
_CLOCK=r'(?P<hh>\d{1,2})(?::(?P<mm>\d{2}))?\s*(?P<ap>a\.?m\.?|p\.?m\.?)?'
_CONTROL=re.compile(r'[\x00-\x1f\x7f]')


@dataclass
class Reminder:
    id:int
    due:float  # epoch seconds, so reminders survive a restart
    text:str
    kind:str='reminder'
    created:float=0.0


def _number(token):
    token=token.lower().replace('-',' ').strip()
    try:return float(token)
    except ValueError:pass
    if token in ('a','an'):return 1.0
    if token=='half':return 0.5
    if token=='couple':return 2.0
    if token=='few':return 3.0
    parts=token.split()
    if len(parts)==2 and parts[0] in _TENS and parts[1] in _ONES:return float(_TENS[parts[0]]+_ONES[parts[1]])
    if len(parts)==1:return float(_TENS.get(token,_ONES.get(token,-1)))
    return -1.0


def duration_seconds(text):
    """Seconds for a spoken or typed duration such as '20 minutes', '1h30m', 'half an hour'. None if invalid."""
    t=' '.join(text.lower().split())
    if re.fullmatch(r'half\s+an?\s+hour',t):return 1800
    total=0.0;found=False
    for m in re.finditer(rf'({_NUM})\s*({_UNIT})(?![a-z])',t):
        n=_number(m.group(1))
        if n<0:return None
        total+=n*_UNITS[m.group(2)];found=True
    if not found:return None
    if re.search(r'and\s+a\s+half\s*$',t):
        last=list(re.finditer(rf'({_UNIT})(?![a-z])',t))[-1].group(1)
        total+=_UNITS[last]/2
    return int(round(total))


def clock_seconds(hh,mm,ap,now):
    """Seconds until the next time the Eastern clock shows this; None if invalid."""
    h=int(hh);m=int(mm or 0)
    if ap:
        ap=ap.replace('.','')
        if not 1<=h<=12:return None
        h=h%12+(12 if ap.startswith('p') else 0)
    if not (0<=h<=23 and 0<=m<=59):return None
    base=eastern.wall(now)
    target=base.replace(hour=h,minute=m,second=0,microsecond=0)
    for instant in eastern.instants(target):
        if instant>now:return max(1,int(instant-now))
    if target>base:return None  # skipped spring hour
    tomorrow=eastern.instants(target+timedelta(days=1))
    return int(tomorrow[0]-now) if tomorrow else None


def clean_text(text):
    text=_CONTROL.sub(' ',text or '')
    text=' '.join(text.split()).strip(' .,!?;:')
    text=re.sub(r'^(?:to|that|about)\s+','',text,flags=re.I)
    return text[:MAX_TEXT]


def spoken(text):
    """Turn the player's words around: 'check my refinery' -> 'check your refinery'."""
    swap={'my':'your','me':'you','mine':'yours','i':'you','myself':'yourself',"i'm":"you're"}
    return re.sub(r"\b(i'm|myself|mine|my|me|i)\b",lambda m:swap[m.group(1).lower()],text,flags=re.I)


def parse(text,now=None):
    """Recognise a reminder request.

    Returns one of ('add', seconds, text) | ('list',) | ('cancel', id) | ('clear',) | ('error', message) | None.
    None means the text is not about reminders, so other handlers can try it.
    """
    if not isinstance(text,str) or len(text)>600:return None
    now=time.time() if now is None else now
    raw=' '.join(text.split());t=raw.lower().rstrip(' .!?')
    t=re.sub(r'^(?:hey\s+)?(?:nexus|co-?pilot)[,\s]+','',t);t=re.sub(r'^(?:please|can you|could you)\s+','',t)
    if t in ('/reminders','reminders','list reminders','list my reminders','show reminders','show my reminders') or \
       re.fullmatch(r'(?:what|which) reminders (?:do i have|are (?:set|active|pending))',t):return ('list',)
    if t in ('/remind-clear','clear reminders','clear all reminders','cancel all reminders','delete all reminders'):return ('clear',)
    m=re.fullmatch(r'(?:/remind-cancel\s+|(?:cancel|delete|remove)\s+reminder\s+(?:number\s+)?)(\d{1,4})',t)
    if m:return ('cancel',int(m.group(1)))
    if t.startswith('/remind-cancel'):return ('error','Usage: /remind-cancel <number>. See /reminders for numbers.')
    if t.startswith('/remind '):
        body=raw.split(None,1)[1]
        m=re.match(rf'\s*(?:in\s+)?({_DURATION})\s*(.*)$',body,re.I)
        if m and duration_seconds(m.group(1)) is not None:return _checked(duration_seconds(m.group(1)),m.group(2))
        m=re.match(rf'\s*at\s+{_CLOCK}\b\s*(.*)$',body,re.I)
        if m:return _checked(clock_seconds(m.group('hh'),m.group('mm'),m.group('ap'),now),m.group(m.lastindex))
        return ('error','Usage: /remind 20m check refinery, /remind 1h30m ..., or /remind at 9:30 pm ...')
    if t in ('/remind','/remind '):return ('error','Usage: /remind 20m check refinery')
    m=re.fullmatch(rf'(?:set|start) (?:a |an )?({_DURATION}) timer',t.replace('-',' '))          # "set a 3 minute timer"
    if m and duration_seconds(m.group(1)) is not None:return _checked(duration_seconds(m.group(1)),'')
    if not re.match(r'(?:remind me|set (?:a|an) (?:reminder|timer)|reminder)\b',t):return None
    body=re.sub(r'^(?:remind me|set (?:a|an) (?:reminder|timer)|reminder)\s*','',raw[len(raw)-len(raw.lstrip()):],flags=re.I)
    body=re.sub(r'^(?:hey\s+)?(?:nexus|co-?pilot)[,\s]+','',body,flags=re.I);body=re.sub(r'^(?:please|can you|could you)\s+','',body,flags=re.I)
    body=re.sub(r'^(?:remind me|set (?:a|an) (?:reminder|timer)|reminder)\s*','',body,flags=re.I)
    body=re.sub(r'^for\s+','',body,flags=re.I)
    # duration first: "in 20 minutes to check my refinery" / "for 20 minutes"
    m=re.match(rf'(?:in\s+)?({_DURATION})\b[\s,]*(.*)$',body,re.I)
    if m and duration_seconds(m.group(1)) is not None:return _checked(duration_seconds(m.group(1)),m.group(2))
    m=re.match(rf'at\s+{_CLOCK}\b[\s,]*(.*)$',body,re.I)
    if m and (m.group('mm') or m.group('ap')):return _checked(clock_seconds(m.group('hh'),m.group('mm'),m.group('ap'),now),m.group(m.lastindex))
    # duration last: "to check my refinery in 20 minutes"
    m=re.match(rf'(.*?)[\s,]+in\s+({_DURATION})$',body.rstrip(' .!?'),re.I)
    if m and duration_seconds(m.group(2)) is not None:return _checked(duration_seconds(m.group(2)),m.group(1))
    m=re.match(rf'(.*?)[\s,]+at\s+{_CLOCK}$',body.rstrip(' .!?'),re.I)
    if m and (m.group('mm') or m.group('ap')):return _checked(clock_seconds(m.group('hh'),m.group('mm'),m.group('ap'),now),m.group(1))
    return ('error','Say when, for example "remind me in 20 minutes to check my refinery" or "remind me at 9:30 pm to log off".')


def _checked(seconds,text):
    if seconds is None:return ('error','That time is not valid. Choose another time, outside any skipped Eastern hour.')
    if not MIN_SECONDS<=seconds<=MAX_SECONDS:return ('error',f'Reminders can be set from {MIN_SECONDS} seconds to 24 hours ahead.')
    return ('add',seconds,clean_text(text) or 'Reminder')


def describe(seconds):
    seconds=max(0,int(round(seconds)));h,rest=divmod(seconds,3600);m,s=divmod(rest,60)
    parts=[f'{h} hour'+('s' if h!=1 else '')] if h else []
    if m:parts.append(f'{m} minute'+('s' if m!=1 else ''))
    if s and not h:parts.append(f'{s} second'+('s' if s!=1 else ''))
    return ' and '.join(parts) or 'now'


class ReminderBook:
    """Bounded set of active reminders. ``path=None`` keeps them in memory only (private mode, tests)."""
    def __init__(self,path=None):
        self.path=Path(path) if path else None;self.items=[];self.next_id=1;self.missed=[];self.unsaved=False;self.unread=False;self.lock=threading.RLock()

    def load(self,now=None):
        """Read saved reminders. Overdue ones (closed app) are returned once via ``missed`` if recent."""
        with self.lock:return self._load(now)

    def _load(self,now):
        now=time.time() if now is None else now
        if self.path is None:return self
        self.unread=False
        try:
            with self.path.open('rb') as f:raw=f.read(MAX_FILE_BYTES+1)
            if len(raw)>MAX_FILE_BYTES:return self
            data=json.loads(raw.decode('utf-8'))
        except FileNotFoundError:return self
        except OSError:self.unread=True;return self
        except (ValueError,RecursionError):return self
        rows=data.get('reminders') if isinstance(data,dict) else None
        for row in rows if isinstance(rows,list) else []:
            if not isinstance(row,dict):continue
            try:r=Reminder(int(row['id']),float(row['due']),clean_text(str(row['text'])) or 'Reminder',str(row.get('kind','reminder')),float(row.get('created',0)))
            except (KeyError,TypeError,ValueError):continue
            if r.kind not in KINDS or not (r.due==r.due) or r.due>now+MAX_SECONDS+60 or r.id<1:continue
            if r.due<=now:
                if now-r.due<=MISSED_KEEP_SECONDS:self.missed.append(r)
                continue
            if len(self.items)<MAX_ACTIVE and all(x.id!=r.id for x in self.items):self.items.append(r)
        self.items.sort(key=lambda r:r.due)
        self.next_id=max([r.id for r in self.items+self.missed]+[0])+1
        if self.missed:self.save()
        return self

    def _merge(self):
        """The file was locked when it was read: read it now and add what was set since. False while it is still locked."""
        new=self.items;self.items=[];self.next_id=1;self._load(None)
        if self.unread:
            self.items=new;self.next_id=max([r.id for r in new]+[0])+1;return False
        taken={r.id for r in new}
        for old in self.items:      # ids already told to the player stay; a saved one with the same id gets another
            if old.id in taken:old.id=max(taken|{r.id for r in self.items})+1
            taken.add(old.id)
        self.items=sorted(self.items+new,key=lambda r:r.due)[:MAX_ACTIVE]
        self.next_id=max([r.id for r in self.items+self.missed]+[0])+1
        return True

    def save(self):
        if self.path is None:return
        if self.unread and not self._merge():self.unsaved=True;return
        from .safe_store import write
        # A failed save must not lose the reminder: it stays in memory and is still announced; only a restart forgets it.
        try:write(self.path,json.dumps({'reminders':[asdict(r) for r in self.items]}),limit=MAX_FILE_BYTES);self.unsaved=False
        except OSError:self.unsaved=True

    def add(self,seconds,text,kind='reminder',now=None):
        with self.lock:return self._add(seconds,text,kind,now)

    def _add(self,seconds,text,kind,now):
        now=time.time() if now is None else now
        if kind not in KINDS:raise ValueError('Unknown reminder kind.')
        if not MIN_SECONDS<=seconds<=MAX_SECONDS:raise ValueError(f'Reminders can be set from {MIN_SECONDS} seconds to 24 hours ahead.')
        if len(self.items)>=MAX_ACTIVE:raise ValueError(f'You already have {MAX_ACTIVE} reminders. Cancel one first (/reminders).')
        r=Reminder(self.next_id,now+seconds,clean_text(text) or 'Reminder',kind,now);self.next_id+=1
        self.items.append(r);self.items.sort(key=lambda x:x.due);self.save();return r

    def due(self,now=None):
        """Remove and return reminders that are due."""
        now=time.time() if now is None else now
        with self.lock:
            ready=[r for r in self.items if r.due<=now]
            if ready:self.items=[r for r in self.items if r.due>now];self.save()
            return ready

    def cancel(self,ident,due=None):
        """Remove a reminder. Numbers start again after a restart, so records that kept one also pass when it was due:
        a reminder due more than a minute away from that is somebody else's and stays."""
        with self.lock:
            before=len(self.items);self.items=[r for r in self.items if r.id!=ident or due is not None and abs(r.due-due)>60]
            if len(self.items)!=before:self.save();return True
            return False

    def clear(self):
        with self.lock:
            n=len(self.items);self.items=[]
            if n:self.save()
            return n

    def next_due(self):
        return self.items[0].due if self.items else None

    def listing(self,now=None):
        now=time.time() if now is None else now
        items=list(self.items)
        if not items:return 'No reminders set. Try "remind me in 20 minutes to check my refinery".'
        lines=[f'{len(items)} reminder'+('s' if len(items)!=1 else '')+':']
        for r in items:
            at=eastern.clock(r.due)
            lines.append(f'  {r.id}. {r.text} (in {describe(r.due-now)}, at {at})'+(f' [{r.kind}]' if r.kind!='reminder' else ''))
        lines.append('Cancel with /remind-cancel <number> or say "cancel reminder <number>".')
        return '\n'.join(lines)


_SHARED={}
_SHARED_LOCK=threading.Lock()
_DEFAULT=[]


def shared(path=None,*,default=False):
    """One book per file for the whole process, so the window timer and slash commands (refinery jobs,
    /remind from any worker thread) see the same reminders. With no path: the book the window registered
    with ``default=True``, else DATA/reminders.json."""
    with _SHARED_LOCK:
        if path is None and _DEFAULT:return _DEFAULT[0]
        if path is None:
            from .core import DATA
            path=DATA/'reminders.json'
        key=str(Path(path))
        if key not in _SHARED:_SHARED[key]=ReminderBook(path).load()
        if default:_DEFAULT[:]=[_SHARED[key]]
        return _SHARED[key]


def handle(book,text,now=None):
    """Apply a parsed request to ``book``. Returns the reply text, or None if not a reminder request."""
    now=time.time() if now is None else now
    req=parse(text,now)
    if req is None:return None
    kind=req[0]
    if kind=='error':return req[1]
    if kind=='list':return book.listing(now)
    if kind=='clear':
        n=book.clear();return f'Cleared {n} reminder'+('s.' if n!=1 else '.') if n else 'No reminders to clear.'
    if kind=='cancel':return f'Reminder {req[1]} cancelled.' if book.cancel(req[1]) else f'No reminder number {req[1]}. See /reminders.'
    try:r=book.add(req[1],req[2],now=now)
    except ValueError as exc:return str(exc)
    at=eastern.clock(r.due)
    return f'Reminder {r.id} set for {describe(req[1])} from now ({at}): {spoken(r.text)}.'+(' I could not save it to disk, so it is lost if Nexus closes.' if book.unsaved else '')


def announcement(reminder,late=False):
    """Text shown and spoken when a reminder is due."""
    label={'refinery':'Refinery','timer':'Timer'}.get(reminder.kind,'Reminder')
    return f'{label}: {spoken(reminder.text)}.'+(' This was due while Nexus was closed.' if late else '')
