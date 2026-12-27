"""Money log: every wallet change Nexus sees and every trade or reward the player mentions, kept between sessions.

Owner request 2026-12-22 (Wingman AI as the example). What can be known, and what can't:
- official telemetry gives the wallet balance and the one tracked contract. A change of the balance is an entry with its
  exact amount, but nothing says what was bought or sold, where the money went or who paid;
- the live log (game_log.py, when it is on) names a finished contract, the amount of a fine, and what the player asked a shop or commodity
  terminal to buy or sell (owner request 2026-12-26). A request is not a payment: the wallet confirms it where telemetry is connected;
  otherwise it is kept after TRADE_WAIT as `seen: false, likely`, outside the wallet totals;
- so the reason of anything else is the player's word: "I sold 96 SCU of Agricium for 250k", "that was for a P4-AR".
Nothing is guessed as fact. A payment right after the tracked contract disappeared is marked `likely`. What the player says is matched to
a wallet change of about that size in the last RECENT seconds; without one it is kept as `seen: false` and never added to the wallet totals.
Changes while telemetry is off, or over a gap of more than GAP seconds, are not seen.

One bounded JSON file (DATA/money_log.json) through safe_store, on this PC only. When it is full the oldest entries are
folded into `older` totals. Private mode saves and reads nothing. Never sends or starts anything in the game.
"""
from .superseded import CURRENT
import json
import math
import re
import secrets
import sqlite3
import time
from pathlib import Path

from .long_memory import _NAMED,known_item,phrase_of,tidy,words
from .session_log import MAX_FILE,night_of

FORMAT='nexus-money-log-v1'
MAX_ENTRIES=3000
MAX_WHAT=80
MAX_AMOUNT=10**12
RECENT=600       # seconds: what the player says belongs to a wallet change this fresh, or the other way round
NEAR=0.03        # "about 250k" may be this far off the wallet's own figure
SETTLE=3         # seconds a wallet must be still: steps of one payment become one entry
GAP=120          # frames missing longer than this: start again from the new balance (as session_log does)
PAID=60          # a rise this soon after a finished contract is its payment
LATE=10          # the log may name the contract this long after the payment
TRADE_WAIT=30    # seconds a terminal request waits for the wallet before it is written down on the log's word
RETRY=30         # seconds between tries to save a locked file
SMALL=1000       # spoken amounts under this, without a currency, are room talk
KINDS={'sold':'Sold','bought':'Bought','paid':'Paid for','reward':'Earned from','contract':'Contract','fine':'Fine','':'Unexplained'}
OUT=frozenset(('bought','paid','fine'))
HELP='Use /money, or /money with today, yesterday, week, month or all. To change or delete entries: Settings > Memory > Money log.'
UNSAVED=" I couldn't save it yet: the file is in use. I'll keep trying while I'm open."

# What the player says ------------------------------------------------------------------------------------------------
_AMOUNT=r"(?:a total of |about |around |roughly )?(?P<n>\d[\d,]*(?:\.\d+)?)\s*(?P<scale>k|thousand|grand|m|mil|million)?\b(?P<unit>\s*(?:a?uec|credits?))?(?P<each> each| apiece| a piece| per (?:scu|unit))?"
_PLACE=r"(?: (?:at|in|on) (?P<place>[\w][\w .'\-]{1,40}))?"
_I=r"i(?:'ve| have)?(?: just| finally)? "
SAYS=(('sold',re.compile(_I+r"sold (?P<what>.{2,90}?) (?:for|and (?:got|made)) "+_AMOUNT+_PLACE,re.I)),
      ('bought',re.compile(_I+r"(?:bought|purchased|picked up) (?P<what>.{2,90}?) for "+_AMOUNT+_PLACE,re.I)),
      ('paid',re.compile(_I+r"(?:paid|spent) "+_AMOUNT+r" (?:for|on|to) (?P<what>.{2,80})",re.I)),
      ('reward',re.compile(_I+r"(?:got paid|was paid|got|earned|made|received) "+_AMOUNT+r" (?:for|from|on|by|doing|out of) (?P<what>.{2,80})",re.I)),
      ('sold',re.compile(_I+r"sold (?P<what>.{2,90})",re.I)),
      ('bought',re.compile(_I+r"(?:bought|purchased) (?P<what>.{2,90})",re.I)))
LABEL=re.compile(r"(?:that|that money|(?:that|the) last (?:one|payment|payout|change)) was (?:for |from )(?P<what>.{2,80})"
                 r"|(?P<log>log|note|label|mark|put) (?:that|it|the last (?:one|payment|payout|change))(?: down)? (?:as|under) (?P<what2>.{2,80})",re.I)
UNDO=re.compile(r"(?:delete|remove|scratch|undo) (?:the |my )?last (?:money(?: log)?(?: entry)?|transaction|sale|purchase)|take that (?:out of|off) (?:the |my )?money log",re.I)
_QUESTION=re.compile(r"\?|\b(?:what|how|which|why|where|when|who|should i|can i|could you|would you|is it|do i)\b",re.I)
_QUANTITY=re.compile(r"^(?:(?P<count>\d[\d,]{0,8})\s*(?:x |scu\b|units?\b|crates?\b|boxes\b)?\s*(?:of )?)?(?:an? |the |my |some )?",re.I)

# What the player asks ------------------------------------------------------------------------------------------------
PERIODS=(('today',re.compile(r"(?: so far)? (?:today|tonight|this evening)(?: so far)?$")),('yesterday',re.compile(r" (?:yesterday|last night)$")),
         ('week',re.compile(r" (?:this|last|(?:in|over|for)? ?the (?:last|past)) (?:week|7 days|seven days)$")),
         ('month',re.compile(r" (?:this|last|(?:in|over|for)? ?the (?:last|past)) (?:month|30 days|thirty days)$")),
         ('all',re.compile(r" (?:so far|in total|overall|all time|of all time|ever|altogether)$")))
NAMES={'today':'Today','yesterday':'Yesterday','week':'In the last 7 days','month':'In the last 30 days','all':'In the whole log'}
ASKS=(('log',re.compile(r"(?:(?:show|read|open|check|give)(?: me)? |what(?:'s| is) in )?(?:my |the )?money log")),
      ('spent',re.compile(r"what (?:did|have) i (?:spend|spent)(?: (?:my |any |all my )?money)?(?: on)?|where (?:did|has|is) (?:all )?my money (?:go|gone|going)")),
      ('spent',re.compile(r"how much (?:money |auec )?(?:did|have) i (?:spend|spent|pay|paid)(?: (?:on|for) (?P<topic>.{2,60}))?")),
      ('log',re.compile(r"(?:did i (?:make|turn) (?:a |any )?profit|(?:what(?:'s| is| was) )?my (?:net )?(?:profit|earnings and spending)|am i (?:making|up|losing) (?:a )?(?:profit|money|or down)|have i made (?:a )?profit)")),
      ('spent',re.compile(r"how much (?:money |auec )?(?:did|have) i (?:lose|lost)")),
      ('earned',re.compile(r"what (?:did|have) i (?:earn|earned|make|made)")),
      ('earned',re.compile(r"where (?:did|does|has) (?:all )?my money (?:come|came) from")),
      ('earned',re.compile(r"how much (?:money |auec )?(?:did|have) i (?:make|made|earn|earned|get|got)(?: (?:(?:from|for|on|off|with|by|out of)(?: selling| doing)?|selling|doing) (?P<topic>.{2,60}))?")),
      ('sold',re.compile(r"what (?:did|have) i (?:sell|sold)")),('sold',re.compile(r"how much (?:did|have) i (?:sell|sold) (?P<topic>.{2,60}?)(?: for)?")),
      ('bought',re.compile(r"what (?:did|have) i (?:buy|bought)")),
      ('last-in',re.compile(r"what(?:'s| is| was) my last (?:sale|payout|payment in)|what did i (?:last sell|sell last)")),
      ('last-out',re.compile(r"what(?:'s| is| was) my last purchase|what did i buy last|what did i last (?:buy|spend(?: money)?(?: on)?)")),
      ('last',re.compile(r"what(?:'s| is| was) my last (?:transaction|payment|wallet change)")))
WANTED={'log':lambda e:True,'spent':lambda e:e['amount']<0,'earned':lambda e:e['amount']>0,'sold':lambda e:e['kind']=='sold','bought':lambda e:e['kind']=='bought',
        'last':lambda e:True,'last-in':lambda e:e['amount']>0,'last-out':lambda e:e['amount']<0}


def amount_of(match):
    value=float(match['n'].replace(',',''))*{'k':1e3,'t':1e3,'g':1e3,'m':1e6}.get((match['scale'] or '')[:1].casefold(),1)
    return round(value) if math.isfinite(value) and 0<value<=MAX_AMOUNT else None


def plain(what):
    """'96 SCU of Agricium' -> 'Agricium', for looking it up and adding it together."""
    return what[_QUANTITY.match(what).end():].strip() or what


def said(text):
    """What the player states about money, or None. Pure.
    {'kind','what','amount' (None when not given),'place','unit'} | {'kind':'label',...} | {'kind':'undo'}"""
    phrase=phrase_of(text)
    if not phrase or len(phrase)>200 or _QUESTION.search(phrase):return None
    if UNDO.fullmatch(phrase):return {'kind':'undo'}
    if m:=LABEL.fullmatch(phrase):
        what=tidy(m['what'] or m['what2'],MAX_WHAT);kind=''
        for start,found in (('selling ','sold'),('buying ','bought')):
            if what.casefold().startswith(start):what=what[len(start):];kind=found
        return {'kind':'label','as':kind,'what':re.sub(r'^(?:an? |the |my )','',what,flags=re.I),'clear':bool(m['log'])}
    for kind,pattern in SAYS:
        m=pattern.fullmatch(phrase)
        if not m:continue
        found=m.groupdict();value=None
        if found.get('n'):
            value=amount_of(m)
            if value is None:return None
        what=tidy(re.sub(r'^(?:an? |the |my |some )','',m['what'],flags=re.I),MAX_WHAT)
        # "sold 32 SCU of titanium at Area18 for 200k": the place comes before the amount.
        if kind in ('sold','bought') and not found.get('place') and (spot:=re.fullmatch(r"(.{2,}?) at ([\w][\w .'\-]{1,40})",what)):what,found['place']=spot[1],spot[2]
        if found.get('each'):
            count=_QUANTITY.match(what)['count']
            if not count:return None                       # "for 2k each" without how many
            value*=int(count.replace(',',''))
            if not 0<value<=MAX_AMOUNT:return None
        return {'kind':kind,'what':what,'amount':value,'place':tidy(found.get('place') or '',MAX_WHAT),'unit':bool(found.get('unit') or found.get('scale'))}
    return None


def asked(text):
    """(question, period or None, topic) or None. Pure. Tonight's plain earnings stay with session_log, this session's purchases with SessionMemory."""
    if not isinstance(text,str) or len(text)>200:return None
    if (m:=re.fullmatch(r'/money(?: (today|yesterday|week|month|all))?',text.strip().casefold())):return 'log',m[1],''
    if re.match(r'\s*/money\b',text.casefold()):return 'help',None,''
    phrase=phrase_of(text).casefold().rstrip('? ')
    if not phrase:return None
    period=None
    for name,pattern in PERIODS:
        if m:=pattern.search(phrase):period=name;phrase=phrase[:m.start()].rstrip();break
    for kind,pattern in ASKS:
        if not (m:=pattern.fullmatch(phrase)):continue
        topic=(m.groupdict().get('topic') or '').strip()
        if kind=='earned' and not topic and period in (None,'today') and phrase.startswith('how much'):return None
        if kind=='bought' and period in (None,'today'):return None
        return kind,period,topic
    return None


# The file ------------------------------------------------------------------------------------------------------------
def valid(raw):
    """A clean copy of one saved entry, or None (the file is untrusted input)."""
    if not isinstance(raw,dict):return None
    ident,at,amount,kind=raw.get('id'),raw.get('at'),raw.get('amount'),raw.get('kind')
    if not isinstance(ident,str) or not re.fullmatch(r'[0-9a-f]{8}',ident) or type(at) is not int or not 0<at<10**11:return None
    if type(amount) is not int or not 0<abs(amount)<2**63 or not isinstance(kind,str) or kind not in KINDS:return None
    return {'id':ident,'at':at,'amount':amount,'kind':kind,'what':tidy(raw.get('what'),MAX_WHAT),'place':tidy(raw.get('place'),MAX_WHAT),
            'seen':raw.get('seen') is True,'likely':raw.get('likely') is True,'auto':raw.get('auto') is True}


class MoneyLog:
    def __init__(self,path=None,*,clock=time.time):
        self.path=Path(path) if path is not None else None
        self.clock=clock;self.entries=[];self.older={'in':0,'out':0,'count':0};self.on=True;self.private=False
        self.loaded=self.path is None;self.unsaved=False
        self._load()

    def _load(self):
        """Read the file once. False while another program locks it; entries made meanwhile are kept and put after it."""
        if self.loaded:return True
        from .safe_store import read
        try:data=read(self.path,limit=MAX_FILE)
        except OSError:return False
        raw=data.get('entries') if data.get('format')==FORMAT and isinstance(data.get('entries'),list) else []
        found=[];ids=set()
        for entry in map(valid,raw[-MAX_ENTRIES:]):
            if entry is not None and entry['id'] not in ids:ids.add(entry['id']);found.append(entry)
        older=data.get('older')
        if data.get('format')==FORMAT and isinstance(older,dict) and all(type(older.get(k)) is int and 0<=older[k]<2**63 for k in self.older):self.older={k:older[k] for k in self.older}
        if data.get('format')==FORMAT:self.on=data.get('on') is not False
        self.entries=found+self.entries;self.loaded=True
        return True

    def active(self):return self.on and not self.private

    def save(self):
        """True when everything is on disk. Otherwise it stays in memory and `unsaved` asks for another try."""
        self.unsaved=True
        if not self._load():return False
        while len(self.entries)>MAX_ENTRIES:
            old=self.entries.pop(0);self.older['count']+=1
            if old['seen']:self.older['in' if old['amount']>0 else 'out']+=abs(old['amount'])
        if self.path is not None:
            from .safe_store import write
            text=json.dumps({'format':FORMAT,'on':self.on,'older':self.older,'entries':self.entries},ensure_ascii=False,separators=(',',':'))
            try:write(self.path,text,format=FORMAT,limit=MAX_FILE)
            except OSError:return False
        self.unsaved=False
        return True

    def add(self,amount,kind='',what='',*,seen,place='',likely=False,at=None,auto=False):
        entry={'id':secrets.token_hex(4),'at':int(self.clock() if at is None else at),'amount':amount,'kind':kind,'what':tidy(what,MAX_WHAT),'place':tidy(place,MAX_WHAT),'seen':seen,'likely':likely,'auto':auto}
        self.entries.append(entry);self.save()
        return entry

    def edit(self,ident,what):
        entry=next((e for e in self.entries if e['id']==ident),None)
        if entry is None:raise ValueError('That line is no longer in the log.')
        entry['what']=tidy(what,MAX_WHAT);entry['likely']=False
        if not entry['kind'] and entry['what']:entry['kind']='reward' if entry['amount']>0 else 'paid'
        elif not entry['what'] and entry['kind'] in ('reward','paid'):entry['kind']=''
        return self.save()

    def delete(self,idents):
        idents=set(idents);before=len(self.entries);self.entries=[e for e in self.entries if e['id'] not in idents]
        self.save();return before-len(self.entries)

    def clear(self):
        """Delete everything, damaged copies too. Raises OSError when the file can't be deleted. The on/off choice stays."""
        if self.path is not None:
            self.path.unlink(missing_ok=True)
            for extra in self.path.parent.glob(self.path.name+'.damaged-*'):extra.unlink(missing_ok=True)
        self.loaded=True;self.unsaved=False;self.entries=[];self.older=dict.fromkeys(self.older,0)
        if not self.on:self.save()

    def switch(self,on):
        self.on=bool(on);return self.save()

    def recent(self,sign,now=None):
        """Entries of the last RECENT seconds in this direction (0: both), newest first."""
        now=self.clock() if now is None else now
        return [e for e in reversed(self.entries[-60:]) if 0<=now-e['at']<=RECENT and (not sign or e['amount']*sign>0)]


class Keeper:
    """The log plus what feeds it: telemetry frames, live-log events and the player's words. Main thread only."""
    def __init__(self,path=None,*,kb=None,clock=time.time):
        self.kb=kb;self.log=MoneyLog(path,clock=clock);self.fines=[];self.trades=[];self.last=None;self.undoing=None;self.tried=-math.inf
        self.reset()

    def reset(self):
        self.balance=None;self.stamp=None;self.delta=0;self.moved=0.0;self.place='';self.contract=None;self.done=None

    # What Nexus sees -------------------------------------------------------------------------------------------------
    def update(self,values,now):
        """One look at telemetry ({} while there is none). Cheap when nothing changed."""
        if self.delta and now-self.moved>=SETTLE:self.flush(now)
        while self.trades and now-self.trades[0]['since']>=TRADE_WAIT:self._unpaid(self.trades.pop(0))
        if (self.log.unsaved or not self.log.loaded) and now-self.tried>=RETRY:
            self.tried=now
            if self.log.unsaved:self.log.save()
            else:self.log._load()
        if not isinstance(values,dict) or not values:return
        if self.stamp is not None and now-self.stamp>GAP:self.flush(now);self.reset()
        self.stamp=now
        self._contract(values,now)
        balance=values.get('actor_uec_balance')
        if type(balance) is not int or not 0<balance<2**63:return      # 0 is also sent before the wallet is known
        if self.balance is not None and balance!=self.balance:
            change=balance-self.balance
            if self.delta*change<0:self.flush(now)
            names=values.get('location_names');self.place=names[-1] if isinstance(names,tuple) and names and isinstance(names[-1],str) else ''
            self.delta+=change;self.moved=now
        self.balance=balance

    def _contract(self,values,now):
        title=tidy(values.get('contract_title'),MAX_WHAT);done,total=values.get('contract_done'),values.get('contract_total')
        complete=bool(title) and type(done) is int and type(total) is int and 0<total<=done
        if self.contract and title!=self.contract[0]:
            if self.done is None or self.done[0]!=self.contract[0] or now-self.done[1]>PAID:self.done=(self.contract[0],now,self.contract[1])
            else:self.done=(self.done[0],now,self.done[2])
        self.contract=(title,complete) if title else None
        if complete:self.done=(title,now,True)

    def event(self,event,now):
        """A live-log event (game_log.Event)."""
        if event.kind=='trade':self._trade(event,now);return
        if event.kind=='trade-refused':
            if self.trades:self.trades.pop()
            return
        if event.kind=='fined' and event.amount>0:self.fines=(self.fines+[event.amount])[-10:]
        elif event.kind=='contract-complete' and event.name:
            last=self.last
            if last is not None and now-last[1]<=LATE and last[0]['amount']>0 and last[0] in self.log.entries and (not last[0]['kind'] or last[0]['likely']):
                last[0].update(kind='contract',what=tidy(event.name,MAX_WHAT),likely=False);self.done=None;self.log.save()   # the payment came first
            else:self.done=(event.name,now,True)

    def _trade(self,event,now):
        if not self.log.active() or event.extra not in ('bought','sold') or event.amount<=0:return
        sign=-1 if event.extra=='bought' else 1
        amounts={event.amount}
        what=goods_name(self.kb,event.name)
        if UUID.match(event.name):
            if event.extra=='bought' and event.count>=100:what=f'{event.count/100:g} SCU of {what}'
        elif event.count>1:
            what=f'{event.count} x {what}';amounts.add(event.amount*event.count)     # the log's price may be for one or for all
        found={'since':now,'kind':event.extra,'what':what,'place':event.full,'sign':sign,'amounts':amounts}
        for e in self.log.recent(sign,self.log.clock()):                             # the wallet moved before the line was read
            if (not e['kind'] or e['likely']) and e['seen'] and any(near(e['amount'],a) for a in amounts) and self.log.clock()-e['at']<=TRADE_WAIT:
                e.update(kind=found['kind'],what=tidy(what,MAX_WHAT),place=found['place'] or e['place'],likely=False,auto=True);self.log.save();return
        self.trades.append(found);del self.trades[:-20]

    def _paid(self,change):
        """The terminal request this wallet change pays for, taken off the waiting list."""
        for i,t in enumerate(self.trades):
            if t['sign']*change>0 and any(near(change,a) for a in t['amounts']):return self.trades.pop(i)
        return None

    def _unpaid(self,t):
        """No wallet change came (telemetry off, or the request failed quietly): keep it outside the wallet totals."""
        if not self.log.active():return
        amount=t['sign']*min(t['amounts'])
        if any(not e['seen'] and e['kind']==t['kind'] and any(near(e['amount'],a) for a in t['amounts']) for e in self.log.recent(t['sign'])):return   # the player said it
        self.log.add(amount,t['kind'],t['what'],seen=False,place=t['place'],likely=True,auto=True)

    def flush(self,now):
        """The wallet is still again: write the change down."""
        change,self.delta=self.delta,0
        if not change or not self.log.active():return
        told=next((e for e in self.log.recent(change) if not e['seen'] and near(e['amount'],change)),None)
        paid=self._paid(change)
        if told is not None:                                           # the player said it before it showed
            told.update(amount=change,seen=True,place=told['place'] or tidy(self.place,MAX_WHAT));self.log.save();entry=told
            if told['kind']=='contract':self.done=None
        elif paid is not None:
            entry=self.log.add(change,paid['kind'],paid['what'],seen=True,place=paid['place'] or self.place,auto=True)
        elif change>0 and self.done is not None and self.moved-self.done[1]<=PAID:
            title,_,sure=self.done;self.done=None
            entry=self.log.add(change,'contract',title,seen=True,place=self.place,likely=not sure)
        elif change<0 and -change in self.fines:
            self.fines.remove(-change);entry=self.log.add(change,'fine',seen=True,place=self.place)
        else:entry=self.log.add(change,seen=True,place=self.place)
        self.last=(entry,now)

    def close(self):
        """Nexus is closing: write down what has not settled, and try a locked file once more."""
        self.flush(self.moved)
        while self.trades:self._unpaid(self.trades.pop(0))
        if self.log.unsaved:self.log.save()

    # What the player says --------------------------------------------------------------------------------------------
    def matching(self,kind,amount):
        """The unexplained wallet change these words belong to, or None. No side effects."""
        free=[e for e in self.log.recent(-1 if kind in OUT else 1) if e['seen'] and (not e['kind'] or e['likely'] or e['auto'] or kind=='contract' and e['kind']=='contract')]
        return next((e for e in free if amount is None and e['kind']!='contract' or amount is not None and near(e['amount'],amount)),None)

    def _pending(self,kind,amount):
        """True when a change that has not settled yet fits."""
        return bool(self.delta) and (self.delta<0)==(kind in OUT) and (amount is None or near(self.delta,amount))

    def state(self,kind,what,amount,place=''):
        """Write down the player's words. Returns (entry or None, 'matched'|'said'|'again'|'unknown'|'off')."""
        if not self.log.active():return None,'off'
        if self._pending(kind,amount):self.flush(self.moved)
        entry=self.matching(kind,amount)
        if entry is not None:
            self.undoing=(entry,dict(entry))
            entry.update(kind=kind,what=entry['what'] if kind=='contract' and entry['kind']=='contract' and entry['what'] else tidy(what,MAX_WHAT),likely=False,auto=False,place=tidy(place,MAX_WHAT) or entry['place'])
            self.log.save();return entry,'matched'
        if amount is None:return None,'unknown'
        signed=-amount if kind in OUT else amount
        for e in self.log.recent(signed):
            if e['kind']==kind and e['what'].casefold()==tidy(what,MAX_WHAT).casefold() and near(e['amount'],amount) and self.log.clock()-e['at']<=GAP:return e,'again'
        entry=self.log.add(signed,kind,what,seen=False,place=place);self.undoing=(entry,None)
        return entry,'said'

    def undo(self):
        """Take back the player's last words: a wallet change stays, only its explanation goes."""
        if self.undoing is None or self.undoing[0] not in self.log.entries:return 'I have nothing to take back. Settings, Memory, Money log lists everything.'
        entry,before=self.undoing;self.undoing=None;text=line(entry)
        if before is not None:entry.update(before)
        elif entry['seen']:entry.update(kind='',what='')          # said first, then seen in the wallet
        else:self.log.entries.remove(entry)
        return 'Taken out of the money log: '+text+'.'+('' if self.log.save() else UNSAVED)

    def hears(self,text):
        """For the open microphone: 'ask' (reads), 'state' (writes) or None for words that are not for Nexus. No side effects."""
        if asked(text) is not None:return 'ask'
        found=said(text)
        if found is None or not self.log.active():return None
        if found['kind']=='undo':return 'state' if self.undoing is not None else None
        if found['kind']=='label':return 'state' if self._label_target(found) and (found['clear'] or _NAMED.search(tidy(text,600)) or known_item(self.kb,plain(found['what']))) else None
        if self._pending(found['kind'],found['amount']) or self.matching(found['kind'],found['amount']) is not None:return 'state'
        return 'state' if found['amount'] is not None and (found['unit'] or found['amount']>=SMALL) else None

    def _label_target(self,found):
        if self.delta:return True
        sign={'sold':1,'bought':-1}.get(found['as'],0)
        return next((e for e in self.log.recent(sign) if e['seen'] and (not e['kind'] or e['likely'] or e['auto'])),None)

    def command(self,text,*,spoken=False,ask=None):
        """The reply to a money question or statement, or None when it is something else. ask(kind, value) asks a yes or no question.
        Purchases return None: SessionMemory answers them and `bought` adds them here."""
        question=asked(text)
        if question is not None:
            if self.log.private:return 'Private mode is on, so I\'m leaving the money log alone.'
            if self.delta:self.flush(self.moved)
            return answer(self.log,*question,spoken=spoken)
        found=said(text)
        if found is None or found['kind']=='bought':return None
        from .player_market import parse as market
        if (market(text) or ('',))[0]=='deal':return None              # a deal with another player: player_market answers, desktop logs it
        if spoken and self.hears(text) is None:return None
        if self.log.private:return 'Private mode is on, so I won\'t log that.'
        if not self.log.on:return 'The money log is switched off in Settings, Memory, Money log. Nothing logged.' if found['kind']!='label' or found['clear'] else None
        if found['kind']=='undo':return self.undo()
        if found['kind']=='label':
            if self.delta:self.flush(self.moved)
            entry=self._label_target(found)
            if not entry:return 'I see no fresh wallet change to put that on. Say it with the amount, for example: I paid 5k for repairs.' if found['clear'] else None
            self.undoing=(entry,dict(entry))
            entry.update(kind=found['as'] or ('reward' if entry['amount']>0 else 'paid'),what=found['what'],likely=False,auto=False)
            return 'Logged: '+line(entry)+'.'+('' if self.log.save() else UNSAVED)
        value=(found['kind'],found['what'],found['amount'],found['place'])
        sure=not spoken or self._pending(*value[::2]) or self.matching(*value[::2]) is not None or _NAMED.search(tidy(text,600)) or known_item(self.kb,plain(found['what']))
        if not sure:
            if ask is None:return None
            ask('money',value);return f'Should I put this in the money log: {describe(found["kind"],found["what"],found["amount"])}? Say yes or no.'
        return self.reply(*value)

    def reply(self,kind,what,amount,place=''):
        entry,how=self.state(kind,what,amount,place)
        if how=='off':return 'The money log is off, so I didn\'t log that.'
        if how=='unknown':return f'I see no fresh wallet change for that. Tell me the amount too, for example: I sold {what} for 20k.'
        if how=='again':return 'That\'s already in the money log: '+line(entry)+'.'
        return 'Logged'+(', as your wallet shows' if how=='matched' else ' on your word')+': '+line(entry)+'.'+(UNSAVED if self.log.unsaved else '')

    def bought(self,text,*,spoken=False):
        """Log a purchase SessionMemory has just answered. Returns what to add to that answer ('' for nothing)."""
        found=said(text)
        if found is None or found['kind']!='bought' or not self.log.active():return ''
        fits=self._pending('bought',found['amount']) or self.matching('bought',found['amount']) is not None
        if spoken and not fits and not known_item(self.kb,plain(found['what'])):return ''
        entry,how=self.state('bought',found['what'],found['amount'],found['place'])
        if entry is None:return ''
        return (f' Your wallet shows {-entry["amount"]:,}.' if how=='matched' and -entry['amount']!=found['amount'] else '')+(UNSAVED if self.log.unsaved else '')


UUID=re.compile(r'[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$')


def goods_name(kb,ident):
    """The saved record's name for a resource id or an item class; else the class in plain words, or 'cargo'."""
    goods=bool(UUID.match(ident));plain_=ident.replace('_',' ').strip() or 'something'
    key,category=('uuid','commodities%') if goods else ('class_name','items%')
    if kb is not None and re.fullmatch(r'[A-Za-z0-9_-]{3,100}',ident):
        try:
            with kb.connect() as db:
                for (body,) in db.execute('SELECT body FROM records WHERE category LIKE ? AND instr(lower(body),?)>0 AND '+CURRENT+' LIMIT 20',(category,ident.lower())):
                    try:row=json.loads(body)
                    except ValueError:continue
                    if isinstance(row,dict) and str(row.get(key,'')).lower()==ident.lower() and isinstance(row.get('name'),str) and row['name'].strip():return tidy(row['name'],MAX_WHAT-20)
        except sqlite3.Error:pass
    return 'cargo' if goods else plain_


def near(a,b):
    a,b=abs(a),abs(b)
    return abs(a-b)<=max(1,NEAR*max(a,b))


# Reading it back -----------------------------------------------------------------------------------------------------
def describe(kind,what,amount):
    amount=f'{abs(amount):,} aUEC'
    what=what or {'contract':'a contract','fine':'a fine'}.get(kind,'something')
    return {'sold':f'sold {what} for {amount}','bought':f'bought {what} for {amount}','paid':f'paid {amount} for {what}','reward':f'got {amount} for {what}',
            'contract':f'{amount} for {what}','fine':f'{amount} for {what}'}[kind]


def line(entry):
    if not entry['kind']:return f'{abs(entry["amount"]):,} aUEC '+('came in' if entry['amount']>0 else 'went out')
    return ('probably ' if entry['likely'] else '')+describe(entry['kind'],entry['what'],entry['amount'])


def within(entries,period,now):
    if period in (None,'all'):return list(entries)
    if period in ('today','yesterday'):
        key=night_of(now-(86400 if period=='yesterday' else 0));return [e for e in entries if night_of(e['at'])==key]
    first=night_of(now-86400*(6 if period=='week' else 29));return [e for e in entries if night_of(e['at'])>=first]


def grouped(entries):
    """[(name or '' for unexplained, total)] largest first; amounts of the same thing are added together."""
    names={};sums={}
    for e in entries:
        name=(plain(e['what']) if e['kind'] in ('sold','bought') else e['what']) or {'fine':'fines','contract':'contracts','sold':'sales','bought':'purchases'}.get(e['kind'],'')
        key=name.casefold();names.setdefault(key,name);sums[key]=sums.get(key,0)+abs(e['amount'])
    return sorted(((names[k],v) for k,v in sums.items()),key=lambda p:-p[1])


def summary(entries):
    seen=[e['amount'] for e in entries if e['seen']];words_=[e['amount'] for e in entries if not e['seen']]
    income,out=sum(a for a in seen if a>0),-sum(a for a in seen if a<0);net=income-out
    text=f'Wallet: {income:,} aUEC in, {out:,} out, net {"+" if net>=0 else "-"}{abs(net):,}.'
    if words_:text+=f' On your word only: {sum(a for a in words_ if a>0):,} in, {-sum(a for a in words_ if a<0):,} out (not in the wallet figures).'
    return text


def answer(log,kind,period,topic='',*,spoken=False):
    if kind=='help':return HELP
    now=log.clock();wanted=words(topic)
    if topic and not wanted:topic=''
    period=period or ('all' if topic or kind.startswith('last') else 'week')
    entries=[e for e in within(log.entries,period,now) if WANTED[kind](e) and (not topic or wanted<=words(e['what']+' '+KINDS[e['kind']]))]
    when=NAMES[period]
    if not entries:
        why='The money log is switched off.' if not log.on else 'I note wallet changes while telemetry is connected, and what you tell me.'
        return f'{when} I have nothing'+(f' about {topic}' if topic else '')+f' in the money log. {why}'
    if kind.startswith('last'):
        e=max(entries,key=lambda e:e['at']);text='Last one: '+line(e)+(f' at {e["place"]}' if e['place'] else '')
        return text+('' if e['seen'] else ', on your word')+'.'
    if not spoken:
        head=when+(f', {topic}' if topic else '')+{'spent':', money out','earned':', money in','sold':', sales','bought':', purchases'}.get(kind,'')+f': {len(entries)} entr'+('y' if len(entries)==1 else 'ies')+'.'
        lines=[head,summary(entries)]
        groups=[(n,v) for n,v in grouped(entries) if n] if kind!='log' else []
        if len(groups)>1:lines.append('By reason: '+', '.join(f'{n} {v:,}' for n,v in groups[:8])+'.')
        for e in sorted(entries,key=lambda e:-e['at'])[:20]:
            lines.append(f'  {time.strftime("%Y-%m-%d %H:%M",time.localtime(e["at"]))}  {e["amount"]:>+13,}  {row(e)}'+(f'  ({e["place"]})' if e['place'] else ''))
        if len(entries)>20:lines.append(f'  and {len(entries)-20} more, all in Settings > Memory > Money log.')
        if kind=='log' and period=='all' and log.older['count']:lines.append(f'Older entries, totals only: {log.older["count"]:,}, wallet {log.older["in"]:,} in and {log.older["out"]:,} out.')
        return '\n'.join(lines)
    if kind=='log':return f'{when}: {summary(entries)}'
    seen=[e for e in entries if e['seen']];told=[e for e in entries if not e['seen']]
    verb={'spent':'you spent','earned':'you took in','sold':'you sold goods for','bought':'you bought things for'}[kind]
    def part(found):
        groups=grouped(found);named=[(n,v) for n,v in groups if n];rest=sum(v for n,v in groups if not n);total=sum(v for _,v in groups)
        text=f'{total:,} aUEC'+(f' on {topic}' if topic and kind in ('spent','bought') else f' from {topic}' if topic else '')
        if topic:return text
        bits=[f'{v:,} {"on" if kind in ("spent","bought") else "from"} {n}' for n,v in named[:4]]
        more=sum(v for _,v in named[4:])
        if more:bits.append(f'{more:,} on other things' if kind in ('spent','bought') else f'{more:,} from other things')
        if rest:bits.append(f'{rest:,} I can\'t place')
        return text+(': '+', '.join(bits) if bits else '')
    text=(f'{when} {verb} {part(seen)}.' if seen else '')
    if told:text+=(' Besides that, on your word only: ' if seen else f'{when}, on your word: ')+part(told)+'.'
    return text


def row(entry):
    """What the entry is, for a table or list."""
    text=KINDS[entry['kind']]+(': '+entry['what'] if entry['what'] else '')
    return text+(' (likely)' if entry['likely'] else '')+('' if entry['seen'] else ' (your word)')
