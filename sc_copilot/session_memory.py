"""Short-term session memory: what Nexus sent this session and what the player told it.

In memory only, bounded, never written to logs, gone when Nexus closes. The part worth keeping between sessions is saved
separately by long_memory.py (``lasting``). Player statements are their word,
not verified game state (telemetry has no cargo SCU, reputation or rank), and are labelled that way wherever they
are used. In private mode no player statements are kept; the action journal still works for "undo that" because it
never leaves memory.
"""
import re
import time
from collections import deque
from dataclasses import dataclass,field

MAX_ACTIONS=20
MAX_NOTES=12
MAX_TEXT=80
PENDING_TTL=30.0
NUMBER_WORDS={'a':1,'an':1,'one':1,'two':2,'three':3,'four':4,'five':5,'six':6,'seven':7,'eight':8,'nine':9,'ten':10,
              'a couple of':2,'a couple':2,'couple of':2,'some':None,'several':None}
RANKS=('trainee','rookie','junior','member','experienced','senior','master','associate','contractor','apprentice','veteran')
# Leading words the player says before the point ("no, come on, I've got the Railen").
LEAD=re.compile(r"^(?:(?:no|nah|yes|yeah|well|ok|okay|so|hey|look|listen|come on|alright|right|actually|nexus)[,. ]+)+")
CONTRACT=re.compile(r"^i(?: have|'ve| just)? (?:taken|took|accepted|grabbed|picked up|got|have) (?P<n>a couple of|a couple|couple of|an?|one|two|three|four|five|six|seven|eight|nine|ten|some|several|\d{1,2})?\s*(?:new )?(?:missions?|contracts?|jobs?)(?:[,:.]? (?:to |that |which )?(?P<what>.+))?$")
# "I just finished the bounty contract for 25k": kept in the game session log as the player's word (session_log.Tracker.report).
FINISHED=re.compile(r"^i(?:'ve| have)?(?: just)? (?:finished|completed|turned in|handed in|wrapped up|done) (?:the |a |an |my |that |this |another |one )?"
                    r"(?P<what>[a-z0-9][a-z0-9 .'\-]{0,50}?)?\s*(?P<kind>contract|mission|job|bounty|delivery|haul)s?"
                    r"(?:,? (?:and )?(?:got paid|got|it paid|that paid|paid|for|worth|made) (?P<price>\d[\d,]*(?:\.\d+)?\s*(?:k|thousand|m|mil|million)?)(?: auec| uec| credits)?)?$")
PURCHASE=re.compile(r"^i (?:just )?(?:bought|purchased|picked up) (?:an? |the |my )?(?P<item>[a-z0-9][a-z0-9 .'\-]{1,60}?)(?: for (?P<price>\d[\d,]*(?:\.\d+)?\s*(?:k|thousand|m|mil|million)?)(?: auec| uec| credits)?)?$")
RANK=re.compile(r"^i(?:'m| am)(?: still| now)? (?:a |an )?(?P<rank>"+'|'.join(RANKS)+r")(?: (?:with|at|for|in) (?P<org>[a-z0-9][a-z0-9 .'\-]{1,40}))?$")
SHIP=re.compile(r"^i(?:'m| am) (?:flying|hauling in|hauling with|in|using|taking) (?:an? |the |my )(?P<ship>[a-z0-9][a-z0-9 .'\-]{1,40})$")
FLEET=re.compile(r"^(?:(?:please )?(?:add|put) (?:an? |the |my )?(?P<a>[a-z0-9][a-z0-9 .'\-]{1,40}?) (?:to|in|into) my (?:fleet|hangar)"
                 r"|i(?: own| have|'ve got| got) (?:an? |the |my )?(?P<b>[a-z0-9][a-z0-9 .'\-]{1,40}?),? (?:(?:it's|it is|which is|that's) )?(?:part of|in) my (?:fleet|hangar))$")
GOAL=re.compile(r"^(?:my goal (?:for )?(?:tonight |today |this session )?is(?: to)?|(?:tonight|today|this session),? i want to|set (?:my|a|the) (?:session )?goal(?: to)?:?|the plan (?:tonight |today )?is to) (?P<goal>[a-z0-9].{3,100})$")
# A statement with a question in it goes to the advisors and model instead ("I have two contracts, what next?").
QUESTIONISH=re.compile(r"\b(?:what|how|which|why|where|when|should i|can i|could you|would you|is it|are they|do i)\b")
WHAT_DID=re.compile(r"^what (?:did you (?:just )?do|have you done|actions? did you (?:send|run))(?: so far| this session)?$")
RECALL=re.compile(r"^(?:what (?:have i|did i) (?:bought|buy|purchased|taken|take|accepted)|what (?:contracts|missions) (?:have i|did i) (?:take|taken|accept|accepted)|what(?:'s| is) my (?:goal|plan|ship|rank)|what do you remember|what do you know about (?:me|my session))(?: so far| this session| tonight| today)?$")
UNDO=re.compile(r"^(?:undo(?: that| it| the last (?:action|command|one))?|reverse (?:that|it|the last (?:action|command))|put it back|change it back|switch it back|revert that|fix that)$")
FORGET=re.compile(r"^forget (?:this session|everything i (?:told|said)(?: you)?|my session notes)$")
# Direction tokens in game action ids and their opposites.
SWAPS=(('on','off'),('open','close'),('deploy','retract'),('lock','unlock'),('enable','disable'),('activate','deactivate'),
       ('engage','disengage'),('up','down'),('extend','retract'),('start','stop'),('increase','decrease'))


def clean(text):
    return ' '.join(str(text).split())[:MAX_TEXT]


def price(raw):
    if not raw:return None
    raw=raw.replace(',','').strip()
    match=re.fullmatch(r'(\d+(?:\.\d+)?)\s*(k|thousand|m|mil|million)?',raw)
    if match is None:return None
    value=float(match[1])*{'k':1e3,'t':1e3,'m':1e6}.get((match[2] or '')[:1],1)
    return int(value) if 0<value<10**10 else None


def count(raw):
    if raw is None:return None
    return int(raw) if raw.isdigit() else NUMBER_WORDS.get(raw)


@dataclass
class SessionMemory:
    clock:object=time.monotonic
    actions:deque=field(default_factory=lambda:deque(maxlen=MAX_ACTIONS))
    contracts:list=field(default_factory=list)   # [{'count': int|None, 'what': str}]
    purchases:list=field(default_factory=list)   # [{'item': str, 'price': int|None}]
    ranks:dict=field(default_factory=dict)       # org or '' -> rank
    fleet:list=field(default_factory=list)       # ships the player said they own
    ship:str|None=None
    goal:str|None=None
    misheard:int=0
    pending:tuple|None=None                      # ('clarify'|'fleet'|'slot'|'power'|'remember'|'forget_all'|'money', value, created)
    lasting:object=None                          # long_memory.LongMemory: what is kept between sessions
    money:object=None                            # money_log.Keeper: wallet changes and what the player says about them

    # Pending one-turn questions ------------------------------------------------------------------------------
    def ask(self,kind,value):self.pending=(kind,value,self.clock())
    def take(self):
        """The live pending question, consumed; expired ones are dropped."""
        pending,self.pending=self.pending,None
        if pending is None or not 0<=self.clock()-pending[2]<=PENDING_TTL:return None
        return pending
    def expects(self):
        return self.pending is not None and 0<=self.clock()-self.pending[2]<=PENDING_TTL

    # Actions -------------------------------------------------------------------------------------------------
    def record_action(self,name,origin):
        if isinstance(name,str) and name:self.actions.append((self.clock(),name,origin))

    def last_action(self):
        return self.actions[-1][1] if self.actions else None

    def undo_target(self,catalog):
        """(action or None, explanation). The opposite listed id, or the same id again for a toggle."""
        last=self.last_action()
        if last is None:return None,'I haven\'t sent any game action this session, so there is nothing to undo.'
        by_name={a.name:a for a in catalog}
        tokens=last.split('_')
        for i,token in enumerate(tokens):
            for a,b in SWAPS:
                other=b if token==a else a if token==b else None
                if other:
                    name='_'.join(tokens[:i]+[other]+tokens[i+1:])
                    if name in by_name:return by_name[name],''
        if 'toggle' in tokens and last in by_name:return by_name[last],''
        return None,f'The game doesn\'t list an opposite for {last.replace("_"," ")}, so I can\'t undo it. Nothing sent.'

    def describe_actions(self,limit=5):
        if not self.actions:return 'I haven\'t sent any game actions this session.'
        recent=[name.replace('_',' ') for _,name,_ in list(self.actions)[-limit:]]
        head=f'This session I sent {len(self.actions)} game action'+('s' if len(self.actions)!=1 else '')
        return head+'. Most recent last: '+', '.join(recent)+'.'

    # Player statements ---------------------------------------------------------------------------------------
    def note(self,text,*,private=False):
        """Parse a player statement. Returns ('note', reply) | ('fleet', ship) | ('finished', (title, payout)) | None.
        Nothing kept in private mode."""
        phrase=LEAD.sub('',str(text).casefold().strip().rstrip('.!'),count=1).replace('’',"'")
        if not phrase or len(phrase)>200 or '?' in phrase or QUESTIONISH.search(phrase):return None
        match=FLEET.match(phrase)
        if match:
            ship=clean(match['a'] or match['b'])
            return ('fleet',ship) if not private else ('note',f'Private mode is on, so I won\'t save the {ship} to your hangar.')
        match=FINISHED.match(phrase)
        if match:
            title=clean(' '.join(p for p in (match['what'],match['kind']) if p))
            if private:return 'note',f'Nice work on the {title}. Private mode is on, so I won\'t log it.'
            return 'finished',(title,price(match['price']))
        kind=None;reply=None
        match=CONTRACT.match(phrase)
        if match:
            n=count(match['n']);what=clean(match['what'] or '')
            kind='contract';reply=('Two' if n==2 else str(n) if n else 'Your')+(' contract' if n==1 else ' contracts')+(f': {what}' if what else '')+'. I haven\'t checked them against the mission data.'
            if not private:self.contracts=(self.contracts+[{'count':n,'what':what}])[-MAX_NOTES:]
        if kind is None and (match:=PURCHASE.match(phrase)):
            item=clean(match['item']);cost=price(match['price'])
            kind='purchase';reply=f'The {item}'+(f' for {cost:,} aUEC' if cost else '')+', logged.'
            if not private:self.purchases=(self.purchases+[{'item':item,'price':cost}])[-MAX_NOTES:]
        if kind is None and (match:=RANK.match(phrase)):
            org=clean(match['org'] or '');rank=match['rank']
            kind='rank';reply=f'{rank.title()}'+(f' with {org.title()}' if org else '')+'. I can\'t see reputation in telemetry, so I\'ll go by what you told me.'
            if not private:self.ranks[org]=rank
        if kind is None and (match:=SHIP.match(phrase)):
            kind='ship';self.ship=None if private else clean(match['ship']);reply=f'Flying the {clean(match["ship"])}, got it.'
        if kind is None and (match:=GOAL.match(phrase)):
            goal=clean(match['goal'])
            kind='goal';reply=f'Goal set for this session: {goal}. I\'ll keep suggestions pointed at it.'
            if not private:self.goal=goal
        if kind is None:return None
        if private:reply+=' Private mode is on, so I won\'t remember it.'
        return 'note',reply

    def add_fleet(self,ship):
        ship=clean(ship)
        if ship and ship.casefold() not in (s.casefold() for s in self.fleet):self.fleet=(self.fleet+[ship])[-MAX_NOTES:]

    def forget(self):
        self.contracts=[];self.purchases=[];self.ranks={};self.fleet=[];self.ship=None;self.goal=None;self.pending=None

    def recall(self,text):
        phrase=str(text).casefold().strip().rstrip('?.!').replace('’',"'")
        if WHAT_DID.match(phrase):return self.describe_actions()
        if not RECALL.match(phrase):return None
        return self.summary(spoken=True) or 'You haven\'t told me anything about this session yet.'

    def summary(self,spoken=False):
        """Player-stated notes in one line ('' when none). spoken=False adds the unverified label for prompts."""
        parts=[]
        if self.ship:parts.append(f'flying the {self.ship}')
        if self.goal:parts.append(f'goal: {self.goal}')
        for org,rank in self.ranks.items():parts.append(f'{rank}'+(f' with {org}' if org else ''))
        if self.contracts:
            total=sum(c['count'] or 1 for c in self.contracts)
            parts.append(f'{total} contract'+('s' if total!=1 else '')+' taken'+(' ('+'; '.join(c['what'] for c in self.contracts if c['what'])[:160]+')' if any(c['what'] for c in self.contracts) else ''))
        if self.purchases:
            parts.append('bought '+', '.join(p['item']+(f' for {p["price"]:,} aUEC' if p['price'] else '') for p in self.purchases))
        if self.fleet:parts.append('fleet additions: '+', '.join(self.fleet))
        if not parts:return ''
        text='; '.join(parts)
        return ('You told me: '+text+'.') if spoken else 'Player said this session (unverified): '+text+'.'

    def recap(self):
        """Spoken end-of-session lines from this memory (the game session log adds money and time separately)."""
        parts=[]
        if self.actions:parts.append(f'{len(self.actions)} game action'+('s' if len(self.actions)!=1 else '')+' sent')
        if self.contracts:
            total=sum(c['count'] or 1 for c in self.contracts);parts.append(f'{total} contract'+('s' if total!=1 else '')+' taken')
        if self.purchases:parts.append('bought '+', '.join(p['item'] for p in self.purchases))
        if self.fleet:parts.append('added '+', '.join(self.fleet)+' to the fleet')
        if self.misheard:parts.append(f'{self.misheard} thing'+('s' if self.misheard!=1 else '')+' I didn\'t catch')
        if not parts:return ''
        return 'Tonight: '+(parts[0] if len(parts)==1 else ', '.join(parts[:-1])+' and '+parts[-1])+'.'
