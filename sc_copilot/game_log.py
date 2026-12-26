"""Live, read-only Game.log reader: contracts, zones, injuries, hangar calls and destroyed ships as typed events.

Owner decision 2026-12-22: read the log live while playing (it had been retired). Nexus only reads the file: no game
memory, no input, no network, and nothing from it is saved except kill counts in the player's own achievements.
Raw lines, paths, handles and other players' names never leave this module. An event holds a kind, a short cleaned name
(a contract title, a body part, a ship class) and the time.

Two line formats, both seen in the owner's logs of 4.10 and 5.0 (August to December 2026):
- `<SHUDEvent_OnNotification> Added notification "Contract Accepted:  Pirate Swarm: " [30] to queue...`, the messages on
  the visor. TITLES holds their wording from the game's own English text file. Seen live: contract accepted, armistice,
  monitored space, jurisdiction, emergency services. The others follow that file and are not confirmed in a log yet.
- `<Vehicle Destroyed> Vehicle '..' [id] class '..' (owner player [id], driver [id]) destroyed: reason [Combat] ... killer '..' [id]`.
- `<FatalCollision> Fatal Collision occured for vehicle X .. PlayerPilot: 1 .. Relative Vel: x: .., y: .., z: ..`, the
  player's own ship hitting something hard (seen in 5.0).
- `<Debug Hostility Events> [OnHandleHit] Hit FROM a TO ship. Being sent to child name`, a hit on a ship, by attacker. Seen
  only in one 5.0 session with computer pilots (August to December 2026 logs); it names no weapon.
No line seen says missile, torpedo or a damage type.
Shop and commodity terminals (owner request 2026-12-26) log each request: `<...::SendShopBuyRequest> Sending SShopBuyRequest - playerId[..]
shopName[..] .. client_price[..] itemName[..] quantity[..]`, and SendShopSellRequest, SendCommodityBuyRequest (price, quantity in cSCU),
SendCommoditySellRequest (amount). The field names follow what public log tools read; they have not been seen in this player's log. A request is
not a payment, so money_log.py takes the wallet's word where telemetry gives one.
A game in another language, or a changed wording, simply gives no events.
"""
import os
import re
import time
from dataclasses import dataclass,field,replace
from datetime import datetime,timezone
from pathlib import Path

from .actor_situation import plain

HEAD=4*1024*1024        # bytes searched for who the player is when joining a log that is already running
BLOCK=1024*1024         # most bytes read in one poll
BACKLOG=8*1024*1024     # further behind than this: skip to the newest part
MAX_LINE=8192
FRESH=20                # seconds; an older line is history, not something happening now
JOIN=4                  # a visor message may span this many lines
SEEN=400
STAMP=re.compile(r'<(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?)Z> ')
OPEN='<SHUDEvent_OnNotification> Added notification "'
NOTE=re.compile(r'<SHUDEvent_OnNotification> Added notification "(.*?)" \[\d+\] to queue',re.S)
IDS=re.compile(r'MissionId: \[([0-9A-Za-z-]{1,64})\](?:, ObjectiveId: \[([0-9A-Za-z_.-]{1,80})\])?')
ENDED=re.compile(r'<EndMission>.{0,200}?MissionId\[([0-9A-Za-z-]{1,64})\]')
WRECK=re.compile(r"<Vehicle Destroyed> Vehicle '[^']{1,120}' \[(\d+)\] class '([A-Za-z0-9_]{1,100})' \(owner player \[(\d+)\], driver \[(\d+)\]\) "
                 r"destroyed: reason \[(\w{1,40})\].{0,80}? killer '[^']{0,120}' \[(\d+)\]")
PLAYER=re.compile(r'\bplayerGEID=(\d{4,20})\b')
HANDLE=re.compile(r'\bnickname="([^"]{1,60})"')
CRASH=re.compile(r"<FatalCollision> Fatal Collision occure?d for vehicle ([A-Za-z0-9_]{1,100}) \[[^\n]{0,400}?PlayerPilot: 1\b")
SPEED=re.compile(r"Relative Vel: x: (-?\d{1,7}(?:\.\d+)?), y: (-?\d{1,7}(?:\.\d+)?), z: (-?\d{1,7}(?:\.\d+)?)")
HIT=re.compile(r"\[OnHandleHit\] Hit FROM ([A-Za-z0-9_.-]{1,100}) TO ([A-Za-z0-9_]{1,100})\. Being sent to child ([A-Za-z0-9_.-]{1,100})")
NUMBERED=re.compile(r'_\d{6,}$')
CLEAN=re.compile(r"[^\w .,'()#/&:+-]+")
BODY=re.compile(r'\b(head|torso|left arm|right arm|left leg|right leg)\b',re.I)
# The start of the visor message -> kind. What follows it is the name. None: known and deliberately ignored.
TITLES=(
    ('received blueprint:','blueprint'),('received blueprint','blueprint'),
    ('contract accepted:','contract-accepted'),('contract complete:','contract-complete'),('contract failed:','contract-failed'),
    ('contract withdrawn:','contract-withdrawn'),('contract shared:','contract-shared'),
    ('new objective:','objective-new'),('objective complete:','objective-complete'),('objective failed:','objective-failed'),
    ('objective withdrawn:','objective-withdrawn'),
    ('entering armistice zone','armistice-enter'),('leaving armistice zone','armistice-leave'),
    ('entered monitored space','monitored-enter'),('exited monitored space','monitored-leave'),
    ('monitored space down','monitored-down'),('monitored space restored','monitored-back'),
    ('standby, local emergency services','rescue'),('hangar request completed','hangar-ready'),
    ('your vehicle is being impounded','impounding'),('obstructing parking area','impounding'),('exit the restricted area','impounding'),
    ('vehicle impounded:','impounded'),('bleeding: you are bleeding','bleeding'),('you are bleeding','bleeding'),
)
NAMED=frozenset(k for _,k in TITLES if k.startswith(('contract','objective','blueprint')))
JURISDICTION=re.compile(r'entered (.{2,60}?) jurisdiction\b',re.I)
INJURY=re.compile(r'\b(minor|moderate|severe) injury detected\b',re.I)
TIER=re.compile(r'\btier ([123]) treatment required\b',re.I)
FINE=re.compile(r'fined (\d{1,9}) uec\b',re.I)
# A successful medical bed treatment: "<MED BED HEAL> ... surgery event Success head: false rightArm: true".
HEAL='<MED BED HEAL>'
HEALED=(('head','head'),('torso','torso'),('leftArm','left arm'),('rightArm','right arm'),('leftLeg','left leg'),('rightLeg','right leg'))
QUEUE=re.compile(r'joined hangar queue\.\s*your place: (\d{1,3})\b',re.I)
# Boarding and leaving a ship: its voice channel is "<ship> : <owner>". Only the ship is kept; the owner is a player's handle.
CHANNEL=re.compile(r"you have (joined|left)(?: the)? channel '(.{1,80}) : [^':]*'",re.I)


@dataclass(frozen=True)
class Event:
    kind:str
    name:str=''
    amount:int=0
    extra:str=''
    token:str=''      # identifies a destroyed ship; for counting a kill once, never shown
    mission:str=field(default='',compare=False)     # the contract and objective an event belongs to (hauling.py)
    objective:str=field(default='',compare=False)
    full:str=field(default='',compare=False)         # an objective's words, not cut to the spoken length; a trade's shop
    count:int=field(default=0,compare=False)         # how many of an item, or cSCU of goods, a trade was for


def cleaned(text,limit=70):
    text=' '.join(CLEAN.sub(' ',str(text)).split()).strip(' :-')
    return text if len(text)<=limit else text[:limit].rsplit(' ',1)[0]


def notice(message):
    """The event for one visor message, or None."""
    text=' '.join(str(message).replace('\\n',' ').split());low=text.casefold()
    for start,kind in TITLES:
        if low.startswith(start):
            if kind not in NAMED:return Event(kind)
            name=cleaned(plain(text[len(start):]))
            # A hauling leg with a long place name does not fit the spoken name, so objectives keep the whole line too.
            return Event(kind,name,full=cleaned(plain(text[len(start):]),200) if kind.startswith('objective') else '') if name else None
    if m:=CHANNEL.match(text):
        name=cleaned(m[2])
        return Event('boarded' if m[1].casefold()=='joined' else 'ship-left',name) if name else None
    if m:=JURISDICTION.match(text):return Event('jurisdiction',cleaned(m[1]))
    if m:=INJURY.search(text):
        part=BODY.search(text);tier=TIER.search(text)
        return Event('injury',part[1].lower() if part else '',int(tier[1]) if tier else 0,m[1].lower())
    if m:=FINE.match(text):return Event('fined',amount=int(m[1]))
    if m:=QUEUE.match(text):return Event('hangar-queue',amount=int(m[1]))
    return None


def ended(line):
    """A contract that ended for any reason, by its id."""
    m=ENDED.search(line)
    return Event('mission-ended',mission=m[1]) if m else None


def healed(line):
    """Which body parts a medical bed just treated, or None."""
    if HEAL not in line or 'surgery event Success' not in line:return None
    parts=','.join(part for key,part in HEALED if key+': true' in line)
    return Event('healed',parts) if parts else None


def wreck(line,player):
    """A destroyed ship that concerns the player: 'kill', or 'ship-lost' for the one they flew or own. None for others'."""
    m=WRECK.search(line)
    if m is None or not player:return None
    ident,name,owner,driver,reason,killer=m.groups()
    mine=driver==player or driver=='0' and owner==player
    if mine:return Event('ship-lost',name,extra=reason.casefold(),token=ident)
    if killer==player and reason.casefold()=='combat':return Event('kill',name,extra='combat',token=ident)
    return None


def collision(line):
    """The player's own ship hitting something hard, with the speed of impact in meters per second."""
    m=CRASH.search(line)
    if m is None:return None
    v=SPEED.search(line)
    speed=round(sum(float(n)**2 for n in v.groups())**.5) if v else 0
    return Event('collision',NUMBERED.sub('',m[1]),amount=speed if speed<100000 else 0)


def hit(line,handle):
    """A hit on the ship the player is in: who kind of attacker, never their name. None for hits on anyone else."""
    m=HIT.search(line)
    if m is None or not handle:return None
    attacker,ship,child=m.groups()
    if child!=handle or attacker==handle:return None
    who=('turret' if 'gunner' in attacker.casefold() else 'computer pilot') if attacker.startswith('PU_') else 'another attacker'
    return Event('ship-hit',NUMBERED.sub('',ship),extra=who)


TRADE=re.compile(r'::Send(Shop|StandardItem|Commodity)(Buy|Sell)Request>')
FIELD=re.compile(r'\b([A-Za-z_]{2,30})\[([^\[\]]{0,120})\]')
ANSWERED=re.compile(r'(?:ShopFlowResponse|ShopCommodity(?:Buy|Sell)Response)\b[^\n]{0,600}?\bresult\[(\w{1,40})\]')


def trade(line,player):
    """What the player asked a terminal to buy or sell: extra 'bought' or 'sold', amount in aUEC, name the item's class or the
    goods' resource id, full the shop. Merit shops and other players' requests give nothing."""
    m=TRADE.search(line)
    if m is None:return None
    fields=dict(FIELD.findall(line[m.end():]))
    if player and fields.get('playerId',player)!=player:return None
    shop=fields.get('shopName','')
    if re.search(r'klescher|prison|merit',shop,re.I) or fields.get('currencyType','aUEC').casefold() not in ('auec','uec'):return None
    goods=m[1]=='Commodity';side='bought' if m[2]=='Buy' else 'sold'
    price=fields.get('price' if goods and side=='bought' else 'amount' if goods else 'client_price','')
    count=fields.get('quantity','').split()
    try:price=float(price);count=float(count[0]) if count else 0
    except ValueError:return None
    if not 0.5<=price<10**12 or not 0<=count<10**9:return None
    name=fields.get('resourceGUID' if goods else 'itemName','')
    return Event('trade',cleaned(name),round(price),side,full=cleaned(shop.removeprefix('SCShop_').replace('_',' '),60),count=round(count))


def refused(line):
    """The terminal said no to the last request."""
    m=ANSWERED.search(line)
    return Event('trade-refused') if m and m[1].casefold()!='success' else None


def stamp_of(line):
    m=STAMP.match(line)
    if not m:return None
    try:return datetime.fromisoformat(m[1]).replace(tzinfo=timezone.utc).timestamp()
    except ValueError:return None


class Reader:
    """Follows one Game.log. `poll` returns the events that just happened; it opens the file only while reading, so the
    game can rename it at its next launch. Raises nothing: `status` says what is wrong."""
    def __init__(self,path,*,clock=time.time):
        self.path=Path(path);self.clock=clock;self.status='waiting'
        self.player=None;self.handle=None;self.identity=None;self.offset=0;self.partial=b'';self.message=None;self.seen=[]
        self.joined=False

    def _join(self,stream,size):
        """Starting beside a running game: find out who the player is, then only listen to what comes next."""
        left=min(size,HEAD)
        for raw in stream.read(left).splitlines():
            if b'playerGEID=' in raw:self._who(raw.decode('utf-8','replace'))
        self.offset=size

    def _who(self,line):
        if (m:=PLAYER.search(line)) and m[1].strip('0'):
            self.player=m[1]
            if n:=HANDLE.search(line):self.handle=n[1]

    def poll(self):
        try:
            info=self.path.stat();identity=(info.st_dev,info.st_ino)
            if self.identity is not None and (identity!=self.identity or info.st_size<self.offset):
                self.offset=0;self.partial=b'';self.message=None;self.player=None;self.handle=None   # the game started again
            fresh=self.identity is None;self.identity=identity
            if info.st_size==self.offset and not fresh:self.status='reading';return []
            with self.path.open('rb') as stream:
                if fresh and not self.joined:self.joined=True;self._join(stream,info.st_size);self.status='reading';return []
                if info.st_size-self.offset>BACKLOG:
                    self.offset=info.st_size-BLOCK;self.partial=b'';self.message=None
                stream.seek(self.offset);block=stream.read(BLOCK);self.offset+=len(block)
        except FileNotFoundError:self.status='missing';self.identity=None;self.offset=0;self.joined=True;self.partial=b'';self.message=None;return []
        except OSError:self.status='unreadable';return []
        self.status='reading'
        lines=(self.partial+block).split(b'\n');self.partial=lines.pop()[-MAX_LINE:]
        return self.feed(raw.decode('utf-8','replace').rstrip('\r') for raw in lines if len(raw)<=MAX_LINE)

    def feed(self,lines):
        out=[]
        for line in lines:
            if self.message is not None:            # the rest of a message with a line break in it
                self.message.append(STAMP.sub('',line,count=1))
                text='\n'.join(self.message)
                if NOTE.search(text) or len(self.message)>JOIN:self.message=None;self._add(out,self._note(text))
                continue
            if 'playerGEID=' in line:self._who(line);continue
            opened=OPEN in line
            traded=TRADE.search(line) or 'result[' in line and ANSWERED.search(line)
            if not opened and not traded and HEAL not in line and not any(tag in line for tag in ('<Vehicle Destroyed>','<FatalCollision>','[OnHandleHit]','<EndMission>')):continue
            when=stamp_of(line)
            if when is None or not -FRESH<=self.clock()-when<=FRESH:continue
            if traded and not opened:self._add(out,trade(line,self.player) or refused(line))
            elif not opened:
                self._add(out,collision(line) if '<FatalCollision>' in line else hit(line,self.handle) if '[OnHandleHit]' in line else ended(line) if '<EndMission>' in line else healed(line) or wreck(line,self.player))
            elif NOTE.search(line):self._add(out,self._note(line))
            else:self.message=[line]
        return out

    @staticmethod
    def _note(text):
        m=NOTE.search(text)
        event=notice(m[1]) if m else None
        if event is not None and (ids:=IDS.search(text,m.end())):event=replace(event,mission=ids[1],objective=ids[2] or '')
        return event

    def _add(self,out,event):
        if event is None:return
        if event.token:                             # a wreck is reported again as it breaks up further
            if event.token in self.seen:return
            self.seen=(self.seen+[event.token])[-SEEN:]
        out.append(event)


CHANNELS=('LIVE','HOTFIX','PTU','EPTU','TECH-PREVIEW')   # each has its own Game.log beside LIVE


def locate(data_dir,drives=None):
    """Game.log of the game being played: the most recently written one of the installed game's channels, beside the folder
    chosen for StarStrings or the usual install places. None if not found."""
    from .starstrings import load_state,resolve_game_dir
    folder,_=resolve_game_dir(load_state(data_dir),drives)
    if not folder:return None
    best=Path(folder)/'Game.log';newest=-1.0
    for path in (Path(folder).parent/channel/'Game.log' for channel in CHANNELS):
        try:written=path.stat().st_mtime
        except OSError:continue
        if written>newest:best,newest=path,written
    return best


def kill_mark(event):
    """What achievements.Progress counts for a kill; it stores only a hash of the token."""
    return (f'ship-kill/{event.token}',{'kills':1}) if event.kind=='kill' and event.token else None


# Class names carry the maker first and, for computer pilots, their role after it: DRAK_Buccaneer_EA_AI_PIR.
AI=re.compile(r'_(?:EA|PU|AI|NPC|PIR|Pirate)(?:_.*)?$',re.I)


def ship_name(class_name,lookup=None):
    """'Buccaneer' for DRAK_Buccaneer_EA_AI_PIR. lookup(class) may give the record's own name."""
    if not isinstance(class_name,str) or not re.fullmatch(r'[A-Za-z0-9_]{1,100}',class_name):return ''
    base=AI.sub('',class_name)
    if lookup is not None:
        found=lookup(base)
        if isinstance(found,str) and found:return found
    maker,_,rest=base.partition('_')
    return ' '.join((rest if rest and maker.isupper() else base).split('_'))
