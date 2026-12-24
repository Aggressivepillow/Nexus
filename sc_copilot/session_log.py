"""Session log: aUEC earned and spent, contracts finished and time played for each game session.

Fed by LiveState with official telemetry values: `actor_uec_balance` and the tracked `contract_*` fields
(see actor_situation.Contracts). These are observations, not a ledger. The game reports the wallet balance
and the one contract the player tracks, so:
- earned/spent are the sums of balance rises and drops between frames (trades, payouts, purchases, fines);
- a contract counts as finished when all its visible objectives were seen complete, or when tracking it
  stopped and the balance rose within PAYOUT_WINDOW seconds (that rise is recorded as its payout).
  Untracked contracts and contracts that paid nothing on screen are not seen;
- a finished contract also keeps `seconds`, how long it was the tracked contract while frames arrived (from
  MIN_TRACKED up), so work_ask can compare pay per hour. Time spent before tracking it is not in there.
- a balance of 0 is ignored, because it is also what the game sends before the wallet is known.
Saved locally to DATA/session_log.json (bounded, no handle, no location). Nothing is saved in private mode.

Contracts the player says they finished ("I finished the bounty contract for 25k") are kept apart from these
observations as `reported`: the player's word, never added to earned or spent, and labelled as such.

Nights: a night runs from NIGHT_START (06:00) to 06:00 the next day in local time, so play after midnight counts
to the evening it started. night_report/night_spoken combine every saved session of one night with the one in
progress; last_night gives the summary of the most recent finished night once (shown at launch).
"""
import json
import math
import re
import threading
import time
from dataclasses import dataclass,field
from pathlib import Path

GAP=30.0            # Frame gaps longer than this (loading, reconnect) do not count as time played.
LOGOFF_AFTER=120.0  # No frames for this long ends the session: the game closed or the player left.
PAYOUT_WINDOW=60.0  # A balance rise this soon after a tracked contract stops counts as its payout.
MIN_PLAY=60.0       # Shorter sessions with nothing earned, spent or finished are not kept.
MIN_TRACKED=60.0    # Shorter tracked times say nothing about how long a contract takes and are not kept.
MAX_SESSIONS=200
MAX_CONTRACTS=40
MAX_TITLE=80
MAX_FILE=1024*1024
MAX_REPORTED=40
NIGHT_START=6       # Local hour a new night starts.
FORMAT='nexus-session-log-v1'


def money(value):
    return f'{value:,} aUEC'


def duration(seconds,spoken=False):
    minutes=int(max(0,seconds)//60);hours,minutes=divmod(minutes,60)
    if spoken:
        parts=([f'{hours} hour'+('s' if hours!=1 else '')] if hours else [])+([f'{minutes} minute'+('s' if minutes!=1 else '')] if minutes or not hours else [])
        return ' '.join(parts)
    return f'{hours} h {minutes:02d} min' if hours else f'{minutes} min'


@dataclass
class Session:
    started:float                       # Wall clock (seconds since the epoch).
    ended:float=0.0
    played:float=0.0                    # Seconds with telemetry frames arriving.
    start_balance:int|None=None
    end_balance:int|None=None
    earned:int=0
    spent:int=0
    contracts:list=field(default_factory=list)   # [{'title': str, 'payout': int, 'seconds': int (optional)}]
    reported:list=field(default_factory=list)    # Player said they finished: [{'title': str, 'payout': int|None}]

    @property
    def net(self):return self.earned-self.spent

    def worth_keeping(self):
        return self.played>=MIN_PLAY or bool(self.earned or self.spent or self.contracts or self.reported)

    def to_dict(self):
        return {'started':round(self.started,3),'ended':round(self.ended,3),'played':round(self.played,1),
                'start_balance':self.start_balance,'end_balance':self.end_balance,'earned':self.earned,'spent':self.spent,
                'contracts':[{k:c[k] for k in ('title','payout','seconds') if k in c} for c in self.contracts[:MAX_CONTRACTS]],
                'reported':[{'title':c['title'],'payout':c['payout']} for c in self.reported[:MAX_REPORTED]]}

    @classmethod
    def from_dict(cls,raw):
        """A validated Session, or None for anything malformed (the file is untrusted input)."""
        if not isinstance(raw,dict):return None
        def number(key,low=0.0,high=1e11):
            v=raw.get(key)
            return float(v) if type(v) in (int,float) and math.isfinite(v) and low<=v<=high else None
        def amount(key,optional=False):
            v=raw.get(key)
            if v is None and optional:return None
            return v if type(v) is int and 0<=v<2**63 else False
        started,ended,played=number('started'),number('ended'),number('played',0,30*86400)
        earned,spent,first,last=amount('earned'),amount('spent'),amount('start_balance',True),amount('end_balance',True)
        if any(v is None for v in (started,ended,played)) or any(v is False for v in (earned,spent,first,last)):return None
        contracts=raw.get('contracts')
        if not isinstance(contracts,list) or len(contracts)>MAX_CONTRACTS:return None
        clean=[]
        for c in contracts:
            if not isinstance(c,dict) or not isinstance(c.get('title'),str) or type(c.get('payout')) is not int or not 0<=c['payout']<2**63:return None
            entry={'title':title_text(c['title']) or 'Contract','payout':c['payout']}
            took=c.get('seconds')   # Absent in logs saved before tracked times.
            if took is not None:
                if type(took) is not int or not MIN_TRACKED<=took<=30*86400:return None
                entry['seconds']=took
            clean.append(entry)
        reported=raw.get('reported',[])   # Absent in logs saved before player-reported contracts.
        if not isinstance(reported,list) or len(reported)>MAX_REPORTED:return None
        said=[]
        for c in reported:
            pay=c.get('payout') if isinstance(c,dict) else False
            if not isinstance(c,dict) or not isinstance(c.get('title'),str) or not (pay is None or type(pay) is int and 0<pay<2**63):return None
            said.append({'title':title_text(c['title']) or 'Contract','payout':pay})
        return cls(started,ended,played,first,last,earned,spent,clean,said)


def title_text(value):
    if not isinstance(value,str):return ''
    return ' '.join(''.join(ch for ch in value if ch.isprintable()).split())[:MAX_TITLE]


class Tracker:
    """Current session from telemetry frames. Shared by the window across telemetry reconnects; thread-safe."""
    def __init__(self,*,clock=time.time):
        self.lock=threading.Lock();self.clock=clock
        self.session=None;self.last=None;self.balance=None
        self.contract=None   # (key, title, index into session.contracts or None)
        self.pending=None    # (key, title, index or None, stamp): tracking stopped, waiting for a payout
        self.tracked={}      # contract key -> seconds tracked with frames arriving, until it is recorded as finished
        self.finished=[]     # Sessions ended by a long gap inside update(), waiting to be drained.

    def update(self,values,stamp):
        if type(stamp) not in (int,float) or not math.isfinite(stamp) or not isinstance(values,dict):return
        with self.lock:
            if self.last is not None and stamp<=self.last:return
            if self.session is not None and self.last is not None and stamp-self.last>LOGOFF_AFTER:
                ended=self._finish()
                if ended is not None:self.finished.append(ended)
            if self.session is None:self.session=Session(started=self.clock())
            elif self.last is not None and stamp-self.last<=GAP:
                self.session.played+=stamp-self.last
                if self.contract is not None and self.contract[2] is None:   # not after its objectives were done
                    self.tracked[self.contract[0]]=self.tracked.get(self.contract[0],0.0)+stamp-self.last
            self.last=stamp
            self._contract(values,stamp)
            self._balance(values.get('actor_uec_balance'),stamp)

    def report(self,title,payout=None):
        """Record a contract the player says they finished (their word). Starts a session when none is running, so
        it is saved even without telemetry. Returns False when the session already holds MAX_REPORTED."""
        title=title_text(title) or 'Contract'
        payout=payout if type(payout) is int and 0<payout<2**63 else None
        with self.lock:
            if self.session is None:self.session=Session(started=self.clock())
            if len(self.session.reported)>=MAX_REPORTED:return False
            self.session.reported.append({'title':title,'payout':payout});return True

    def _balance(self,value,stamp):
        if type(value) is not int or not 0<value<2**63:return
        s=self.session
        if s.start_balance is None:s.start_balance=value
        elif self.balance is not None and value!=self.balance:
            delta=value-self.balance
            if delta<0:s.spent-=delta
            else:
                s.earned+=delta
                if self.pending is not None and stamp-self.pending[3]<=PAYOUT_WINDOW:
                    key,title,index,_=self.pending;self.pending=None
                    if index is None and len(s.contracts)<MAX_CONTRACTS:s.contracts.append(self._entry(key,title,delta))
                    elif index is not None:s.contracts[index]['payout']+=delta
        self.balance=value;s.end_balance=value

    def _contract(self,values,stamp):
        if self.pending is not None and stamp-self.pending[3]>PAYOUT_WINDOW:self.pending=None
        title=title_text(values.get('contract_title'));key=title_text(values.get('contract_id')) or title
        if not key:
            # Tracking stopped, or a new revision whose details have not arrived yet.
            if self.contract is not None:self.pending=(*self.contract,stamp);self.contract=None
            return
        if self.contract is not None and self.contract[0]!=key:self.pending=(*self.contract,stamp);self.contract=None
        if self.contract is None:
            if self.pending is not None and self.pending[0]==key:
                self.contract=self.pending[:3];self.pending=None   # Same contract back after a revision change.
            else:self.contract=(key,title or 'Contract',None)
        done,total=values.get('contract_done'),values.get('contract_total')
        if type(done) is not int or type(total) is not int or total<=0:return
        key,name,index=self.contract
        if done>=total and index is None and len(self.session.contracts)<MAX_CONTRACTS:
            self.session.contracts.append(self._entry(key,name,0));self.contract=(key,name,len(self.session.contracts)-1)
        elif done<total and index is not None and self.session.contracts[index]['payout']==0:
            self.tracked[key]=float(self.session.contracts.pop(index).get('seconds',0));self.contract=(key,name,None)   # Objectives reopened before any payout.

    def _entry(self,key,title,payout):
        took=int(self.tracked.pop(key,0))
        return {'title':title,'payout':payout,**({'seconds':took} if took>=MIN_TRACKED else {})}

    def _finish(self):
        s=self.session
        if s is not None:s.ended=self.clock()
        self.session=None;self.last=None;self.balance=None;self.contract=None;self.pending=None;self.tracked={}
        return s if s is not None and s.worth_keeping() else None

    def end(self):
        """End the current session now (monitoring stopped). Returns ended sessions worth keeping, oldest first."""
        with self.lock:
            ended=self.finished;self.finished=[]
            last=self._finish()
            return ended+([last] if last is not None else [])

    def check(self,now=None):
        """End the session after LOGOFF_AFTER seconds without frames. Returns ended sessions, oldest first."""
        now=time.monotonic() if now is None else now
        with self.lock:
            ended=self.finished;self.finished=[]
            if self.session is not None and self.last is not None and now-self.last>LOGOFF_AFTER:
                last=self._finish()
                if last is not None:ended.append(last)
            return ended

    def current(self,now=None):
        """A copy of the session in progress, or None."""
        with self.lock:
            s=self.session
            if s is None:return None
            return Session(s.started,0.0,s.played,s.start_balance,s.end_balance,s.earned,s.spent,[dict(c) for c in s.contracts],
                           [dict(c) for c in s.reported])


def report(s,in_progress=False):
    """Typed multi-line summary of one session."""
    when=time.strftime('%Y-%m-%d %H:%M',time.localtime(s.started))
    lines=[('Session in progress since ' if in_progress else 'Session ')+when+': '+duration(s.played)+' played.']
    if s.start_balance is None:lines.append('Wallet: balance not reported by the game yet.')
    else:
        sign='+' if s.net>=0 else '-'
        lines.append(f'Earned {money(s.earned)}, spent {money(s.spent)}, net {sign}{money(abs(s.net))}'
                     +(f' (balance {money(s.start_balance)} -> {money(s.end_balance)}).' if s.end_balance is not None else '.'))
    if s.contracts:
        paid=sum(c['payout'] for c in s.contracts)
        lines.append(f'Contracts finished: {len(s.contracts)}'+(f', {money(paid)} paid on screen' if paid else '')+'.')
        lines+=['  - '+c['title']+(f' ({money(c["payout"])})' if c['payout'] else '') for c in s.contracts]
    else:lines.append('Contracts finished: none seen (only the tracked contract is reported).')
    lines+=reported_lines(s.reported)
    if s.played and s.net>0 and s.played>=600:lines.append(f'Rate: about {money(int(s.net/(s.played/3600)))} per hour.')
    return '\n'.join(lines)


def spoken(s):
    """One or two short sentences for the voice recap at log-off."""
    text='Session recap. You played '+duration(s.played,True)
    if s.start_balance is None:text+='. Your balance was not reported.'
    else:
        text+=f', earned {s.earned:,} and spent {s.spent:,} aUEC, '+(f'net plus {s.net:,}.' if s.net>=0 else f'net minus {-s.net:,}.')
    n=len(s.contracts)
    if n:text+=f' {n} contract'+('s' if n!=1 else '')+' finished.'
    if s.reported:text+=f' You told me you finished {len(s.reported)}'+(' more.' if n else ' contract'+('s.' if len(s.reported)!=1 else '.'))
    return text


def reported_lines(reported):
    if not reported:return []
    said=[c['payout'] for c in reported if c['payout']]
    lines=[f'You said you finished: {len(reported)}'+(f', {money(sum(said))} by your count' if said else '')+' (your word, not in the wallet totals above).']
    return lines+['  - '+c['title']+(f' ({money(c["payout"])} said)' if c['payout'] else '') for c in reported]


# Nights ----------------------------------------------------------------------------------------------------------
def night_of(stamp):
    """'YYYY-MM-DD' of the night a wall-clock time belongs to (before NIGHT_START counts to the day before)."""
    return time.strftime('%Y-%m-%d',time.localtime(stamp-NIGHT_START*3600))


def of_night(sessions,key,current=None):
    """Sessions of one night, oldest first, with the session in progress when it started that night."""
    found=[s for s in sessions if night_of(s.started)==key]
    if current is not None and night_of(current.started)==key:found.append(current)
    return found


def totals(sessions):
    played=sum(s.played for s in sessions);known=[s for s in sessions if s.start_balance is not None]
    return {'played':played,'known':bool(known),'earned':sum(s.earned for s in known),'spent':sum(s.spent for s in known),
            'net':sum(s.net for s in known),'contracts':[c for s in sessions for c in s.contracts],
            'reported':[c for s in sessions for c in s.reported]}


def night_report(sessions,key,in_progress=False):
    """Typed summary of one night."""
    if not sessions:return f'Night of {key}: nothing logged yet. Sessions are recorded while game telemetry is connected.'
    t=totals(sessions)
    lines=[f'Night of {key}'+(' (so far)' if in_progress else '')+f': {len(sessions)} session'+('s' if len(sessions)!=1 else '')
           +f', {duration(t["played"])} played.']
    if t['known']:
        lines.append(f'Earned {money(t["earned"])}, spent {money(t["spent"])}, net {"+" if t["net"]>=0 else "-"}{money(abs(t["net"]))}.')
        if t['played']>=600 and t['net']>0:lines.append(f'Rate: about {money(int(t["net"]/(t["played"]/3600)))} per hour.')
    else:lines.append('Wallet: balance not reported by the game.')
    if t['contracts']:
        paid=sum(c['payout'] for c in t['contracts'])
        lines.append(f'Contracts finished: {len(t["contracts"])}'+(f', {money(paid)} paid on screen' if paid else '')+'.')
        lines+=['  - '+c['title']+(f' ({money(c["payout"])})' if c['payout'] else '') for c in t['contracts']]
        best=max(t['contracts'],key=lambda c:c['payout'])
        if best['payout'] and len(t['contracts'])>1:lines.append(f'Best payout: {best["title"]} ({money(best["payout"])}).')
    else:lines.append('Contracts finished: none seen (only the tracked contract is reported).')
    lines+=reported_lines(t['reported'])
    return '\n'.join(lines)


def night_spoken(sessions,tonight=True):
    """Short spoken summary of a night ('' when nothing was logged)."""
    if not sessions:return ''
    t=totals(sessions);when='Tonight' if tonight else 'Last night'
    text=f'{when} you played '+duration(t['played'],True)
    if t['known']:text+=f', earned {t["earned"]:,} and spent {t["spent"]:,} aUEC, '+(f'net plus {t["net"]:,}.' if t['net']>=0 else f'net minus {-t["net"]:,}.')
    else:text+='. Your balance was not reported.'
    n=len(t['contracts'])+len(t['reported'])
    if n:text+=f' {n} contract'+('s' if n!=1 else '')+' finished'+(', counting the ones you told me about.' if t['reported'] else '.')
    return text


def answer(kind,sessions):
    """Spoken answer about tonight: kind 'night', 'earned', 'played' or 'contracts'."""
    if not sessions:return 'Nothing logged tonight yet. I count time and earnings while game telemetry is connected.'
    t=totals(sessions)
    if kind=='played':return 'You\'ve played '+duration(t['played'],True)+' tonight'+(f', over {len(sessions)} sessions.' if len(sessions)>1 else '.')
    if kind=='earned':
        if not t['known']:return 'The game hasn\'t reported your balance tonight, so I can\'t say what you made.'
        return f'Tonight you\'ve earned {t["earned"]:,} and spent {t["spent"]:,} aUEC, '+(f'net plus {t["net"]:,}.' if t['net']>=0 else f'net minus {-t["net"]:,}.')
    if kind=='contracts':
        seen=[c['title'] for c in t['contracts']];said=[c['title'] for c in t['reported']]
        if not seen and not said:return 'No finished contracts seen tonight. I only see the contract you track.'
        parts=[]
        if seen:parts.append(f'{len(seen)} seen finished: '+', '.join(seen[:5])+(' and more' if len(seen)>5 else ''))
        if said:parts.append(f'{len(said)} you told me about: '+', '.join(said[:5])+(' and more' if len(said)>5 else ''))
        return 'Tonight, '+'; '.join(parts)+'.'
    return night_spoken(sessions)


def last_night(sessions,now=None,shown=''):
    """(key, typed summary) of the most recent finished night that has not been shown yet, or None."""
    tonight=night_of(time.time() if now is None else now)
    keys=sorted({night_of(s.started) for s in sessions if night_of(s.started)<tonight})
    if not keys or keys[-1]==shown or (shown and keys[-1]<shown):return None
    return keys[-1],night_report(of_night(sessions,keys[-1]),keys[-1])


def week(sessions,current=None,now=None,nights=7):
    """One line for each of the last nights that has a session, newest first, plus totals."""
    now=time.time() if now is None else now
    keys=[night_of(now-day*86400) for day in range(nights)]
    lines=[]
    for key in keys:
        found=of_night(sessions,key,current)
        if not found:continue
        t=totals(found)
        net='balance not reported' if not t['known'] else ('net +' if t['net']>=0 else 'net -')+money(abs(t['net']))
        n=len(t['contracts'])+len(t['reported'])
        lines.append(f'  {key}  {duration(t["played"]):>12}  {net}  ·  {n} contract'+('s' if n!=1 else ''))
    if not lines:return f'No sessions logged in the last {nights} nights.'
    every=[s for key in keys for s in of_night(sessions,key,current)];t=totals(every)
    lines.insert(0,f'Last {nights} nights (newest first):')
    lines.append(f'Total: {duration(t["played"])} played'+(f', net {"+" if t["net"]>=0 else "-"}{money(abs(t["net"]))}' if t['known'] else '')
                 +f', {len(t["contracts"])+len(t["reported"])} contracts finished.')
    return '\n'.join(lines)


def log_path():
    from .core import DATA
    return Path(DATA)/'session_log.json'


def read(path=None,*,strict=False):
    """The validated log file as a dict, or None when missing, oversized or malformed (untrusted input).
    strict: raise OSError when the file exists but can't be read, so a save never replaces the saved sessions."""
    path=Path(path or log_path())
    try:
        with path.open('rb') as stream:raw=stream.read(MAX_FILE+1)
    except FileNotFoundError:return None
    except OSError:
        if strict:raise
        return None
    if len(raw)>MAX_FILE:return None
    try:
        from .core import strict_small_json
        data=strict_small_json(raw.decode('utf-8'))
    except (ValueError,UnicodeDecodeError):return None
    if not isinstance(data,dict) or data.get('format')!=FORMAT or not isinstance(data.get('sessions'),list):return None
    return data


def load(path=None,*,strict=False):
    """Saved sessions, oldest first. A missing, oversized or malformed file gives an empty list (strict: see read)."""
    data=read(path,strict=strict)
    if data is None:return []
    return [s for s in (Session.from_dict(r) for r in data['sessions'][-MAX_SESSIONS:]) if s is not None]


NIGHT_KEY=re.compile(r'\d{4}-\d{2}-\d{2}')


def shown(path=None,*,strict=False):
    """The last night whose summary was shown ('' when none)."""
    data=read(path,strict=strict);value=data.get('shown') if data else None
    return value if isinstance(value,str) and NIGHT_KEY.fullmatch(value) else ''


def save(sessions,path=None,night=None):
    """Write the log. night: the last night summarised; None keeps the one already saved."""
    from .safe_store import write
    path=Path(path or log_path())
    night=shown(path,strict=True) if night is None else night
    rows=[s.to_dict() for s in sessions[-MAX_SESSIONS:]]
    while True:
        text=json.dumps({'format':FORMAT,'shown':night,'sessions':rows},indent=1)
        if len(text.encode('utf-8'))<=MAX_FILE or not rows:break
        del rows[:max(1,len(rows)//10)]      # a larger file would be read as empty: the oldest sessions go instead
    write(path,text,format=FORMAT,limit=MAX_FILE)


def mark_shown(key,*,private=False,path=None):
    """Remember that a night's summary was shown, so launch does not show it again. Not saved in private mode."""
    if private or not NIGHT_KEY.fullmatch(key or ''):return
    try:save(load(path,strict=True),path,key)
    except OSError:pass


def record(ended,*,private=False,path=None):
    """Append ended sessions to the log. Returns a short status note."""
    if not ended:return ''
    if private:return 'Session not saved (private mode).'
    try:save(load(path,strict=True)+list(ended),path)
    except OSError as exc:return 'Could not save the session log ('+type(exc).__name__+').'
    return 'Session saved to the session log.'


def history(sessions,count=10):
    """Recent sessions, newest first, plus totals."""
    if not sessions:return 'Session log is empty. Sessions are recorded while game telemetry is connected.'
    recent=sessions[-count:][::-1]
    lines=[f'Last {len(recent)} of {len(sessions)} saved sessions (newest first):']
    for s in recent:
        when=time.strftime('%Y-%m-%d %H:%M',time.localtime(s.started))
        net='balance not reported' if s.start_balance is None else ('net +' if s.net>=0 else 'net -')+money(abs(s.net))
        lines.append(f'  {when}  {duration(s.played):>12}  {net}  ·  {len(s.contracts)} contract'+('s' if len(s.contracts)!=1 else ''))
    played=sum(s.played for s in sessions);net=sum(s.net for s in sessions if s.start_balance is not None)
    lines.append(f'All saved: {duration(played)} played, net {"+" if net>=0 else "-"}{money(abs(net))}, '
                 f'{sum(len(s.contracts) for s in sessions)} contracts finished.')
    return '\n'.join(lines)


COMMANDS=('/session','/session-log','/session-end','/session-log-clear','/session-night','/session-week')
HELP=('Use /session (this session), /session-night (tonight), /session-week (last 7 nights), /session-log (saved sessions), '
      '/session-end (end and save now) or /session-log-clear.')


def command(text,tracker,*,private=False,path=None):
    """(typed reply, spoken recap or '') for a session command, or None when text is not one."""
    verb=text.strip().lower()
    if verb not in COMMANDS:
        return (HELP,'') if verb.startswith('/session') and verb.split()[0] in COMMANDS else None
    if verb=='/session':
        s=tracker.current()
        return (report(s,True) if s is not None else 'No session in progress. Connect game telemetry to start one.'),''
    if verb=='/session-log':
        return history(load(path)),''
    if verb=='/session-night':
        key=night_of(time.time());found=of_night(load(path),key,tracker.current())
        return night_report(found,key,True),night_spoken(found)
    if verb=='/session-week':
        return week(load(path),tracker.current()),''
    if verb=='/session-log-clear':
        if private:return 'Session log unchanged (private mode).',''
        try:save([],path)
        except OSError as exc:return 'Could not clear the session log ('+type(exc).__name__+').',''
        return 'Session log cleared. The session in progress, if any, continues.',''
    ended=tracker.end()
    if not ended:return 'No session to end (nothing earned, finished or played for a minute yet).',''
    note=record(ended,private=private,path=path)
    return '\n\n'.join(report(s) for s in ended)+'\n'+note,spoken(ended[-1])
