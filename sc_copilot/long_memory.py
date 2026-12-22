"""What Nexus remembers between play sessions (owner request 2026-12-22): "remember that my org is Red Wind".

One small JSON file in the data folder on this PC. No network and no model: only the player's own words are kept, and only

- a fact the player asked Nexus to remember,
- the last goal and ship they named, what they said they bought, and a ship they said yes to adding.

The microphone hears the whole room, so speech gets stricter rules than typing: uncertain recognition never saves, a
"remember" that isn't clearly the player talking about themselves or to Nexus by name is asked back first, a purchase or ship
is kept only when it is in the records, and every fact saved is said out loud so "forget that" can undo it. Private mode saves, uses and
reads nothing, but can still delete. Settings > General > What Nexus remembers lists, edits and deletes everything.
"""
import datetime
import json
import re
import secrets
import unicodedata
from pathlib import Path

from .session_memory import LEAD

FORMAT='nexus-memory'
MAX_BYTES=256*1024
MAX_TEXT=200
PROMPT_CHARS=170        # core.answer passes 400 characters of player notes to the model, shared with this session's notes
LIMITS={'fact':100,'goal':1,'ship':1,'bought':20,'owned':30}
KINDS={'fact':'You asked','goal':'Last goal','ship':'Last ship','bought':'Bought','owned':'Your ship'}
SPOKEN_LIST=5

_LEAD=re.compile(LEAD.pattern,re.I)
_NAMED=re.compile(r"^(?:(?:hey|ok|okay|hi|yo|so|well)[,. ]+)*nexus\b|\bnexus[.!]*$",re.I)
_TAIL_NAME=re.compile(r"[, ]+nexus$",re.I)
REMEMBER=re.compile(r"^(?:please |can you |could you |i want you to |i need you to )?(?:remember|don't forget|never forget|keep in mind|make a note|take a note|note down)"
                    r"(?: this)?[:,]?(?: that)?[:,]? (?P<fact>.+)$",re.I)
# "Remember that time in Pyro?" and "remember when we..." are talk, not something to keep.
_TALK=re.compile(r"^(?:(?:one |the |last |this )?(?:time|day|night|week|weekend|year)\b|when\b|how\b|what\b|who\b|where\b|why\b|which\b|him\b|her\b|them\b|me\b|it\b|this\b|that\b|those\b|these\b|you\b"
                 r"|i (?:told|said|asked|mentioned|warned|love)\b)",re.I)
_OWN=re.compile(r"^(?:i|i'm|i've|i'd|i'll|we|we're|we've|we'll)\b|^(?:my|our) .*\b(?:is|are|was|were|has|have|isn't|aren't|starts?|costs?|needs?|likes?|flies|lives|plays?|runs?|can|can't|will|won't)\b",re.I)
_SECRET=re.compile(r"\b(?:pass ?words?|pass ?phrases?|pass ?codes?|pin (?:code|number)|credit card|card number|cvv|api key|security code|social security)\b",re.I)
_STANDING=re.compile(r"^i(?:'d)? (?:always |never |usually |really )?(?:prefer|like|love|hate|dislike|want|avoid|don't|do not|can't)\b|^i (?:always|never)\b|^call me\b|^i'm (?:a beginner|new|color ?blind|colou?r ?blind|deaf)\b",re.I)
FORGET_LAST=re.compile(r"^(?:forget|delete|scratch|don't remember) (?:that|that one|what i just (?:said|told you)|the last (?:one|thing|memory|note))$")
FORGET_ALL=re.compile(r"^(?:forget|delete|erase|wipe|clear) (?:everything(?: (?:you (?:know|remember)(?: about me)?|about me|i(?:'ve| have)?(?: ever)? (?:told|said)(?: (?:to )?you)?))?|(?:all )?(?:(?:of )?(?:your|my|the) )?memor(?:y|ies))$")
FORGET_ABOUT=re.compile(r"^(?:forget|delete|erase|remove)(?: (?:about|that|what i (?:said|told you) about|the (?:memory|note) (?:about|that)))? (?P<topic>.+)$")
LEFT_OFF=re.compile(r"^(?:where (?:did|were) we (?:leave|left) off|where we left off|what (?:were|was) (?:we|i) (?:doing|working on)(?: last (?:time|session|night))?|what did (?:we|i) do last (?:time|session)|what(?:'s| is| was) my (?:last|previous) (?:goal|plan|ship)|what was my (?:goal|plan|ship)(?: last (?:time|session|night))?)$")
SAME_GOAL=re.compile(r"^(?:(?:let's )?(?:pick up|carry on|continue)(?: from)? where we left off|(?:let's )?(?:keep|continue|carry on|go) (?:on )?(?:with )?(?:the )?(?:same|last|previous) goal|(?:the )?same goal(?: as (?:last (?:time|session|night)|before|yesterday))?)$")
ALL=re.compile(r"^(?:what do you remember(?: about me)?|what do you know about me|what have i (?:told you|asked you to remember)|what did i (?:tell you|ask you to remember)|list (?:your|my) memories)$")
ABOUT=re.compile(r"^(?:(?:what )?do you (?:still )?remember(?: anything)?|what (?:did|have) i (?:tell|told) you)(?: about)? (?P<topic>.+)$")
MY=re.compile(r"^(?:what|who|where|when)(?:'s| is| are| was| were) (?P<topic>(?:my|our) .+?)(?: again| called)?$")
WHAT_KIND=((re.compile(r"\bbought|\bbuy|\bpurchased"),'bought'),(re.compile(r"\bgoal|\bplan"),'goal'),(re.compile(r"\bship"),'ship'))
_STOP=frozenset("a an and are about as at be been did do does for from have has how i i'm i've in is it me my of on or our should so that this these those the their them then there they this to was we what what's when where which who will with you your can could would tell again".split())
_SWAP={'my':'your','mine':'yours','myself':'yourself','me':'you','i':'you',"i'm":"you're","i've":"you've","i'd":"you'd","i'll":"you'll"}


def tidy(value,limit=MAX_TEXT):
    """One line of the player's words without control or invisible characters, or ''."""
    if not isinstance(value,str):return ''
    text=''.join(' ' if unicodedata.category(c) in ('Cc','Zl','Zp') else c for c in value.replace('’',"'") if unicodedata.category(c) not in ('Cf','Cs','Co','Cn'))
    return ' '.join(text.split())[:limit].strip()


def words(text):
    """Distinct meaningful words, plural s dropped so "contracts" finds "contract"."""
    found=re.findall(r"[^\W_][\w'\-]*",str(text).casefold())
    return {w[:-1] if len(w)>3 and w.endswith('s') and not w.endswith('ss') else w for w in (re.sub(r"'s$",'',f) for f in found) if w not in _STOP}


def to_you(text):
    """'my org is Red Wind' -> 'your org is Red Wind', for reading it back."""
    text=re.sub(r"\bi (am|was)\b",lambda m:'you '+('are' if m[1].lower()=='am' else 'were'),text,flags=re.I)
    return re.sub(r"\b(i'm|i've|i'd|i'll|myself|mine|my|me|i)\b",lambda m:_SWAP[m[1].lower()],text,flags=re.I)


def day(iso,today):
    """'today', 'yesterday', '5 days ago' or 'on 3 November 2026'."""
    try:then=datetime.date.fromisoformat(iso);gap=(datetime.date.fromisoformat(today)-then).days
    except ValueError:return 'earlier'
    if gap<=0:return 'today'
    if gap==1:return 'yesterday'
    if gap<=14:return f'{gap} days ago'
    return f'on {then.day} {then.strftime("%B %Y")}'


def phrase_of(text):
    """The player's words with leading filler and her name removed, original casing kept."""
    if not isinstance(text,str) or len(text)>600 or text.lstrip().startswith('/'):return ''
    phrase=_LEAD.sub('',tidy(text,600),count=1).rstrip('.! ')
    return _TAIL_NAME.sub('',phrase).rstrip(' ,')


def parse(text):
    """('add', fact) | ('remind', reminder request) | ('forget_last'|'forget_all'|'left_off'|'same_goal'|'all', '') | ('forget'|'about'|'my', topic) | None. Pure."""
    phrase=phrase_of(text);low=phrase.casefold();asked=low.rstrip('? ')
    if not phrase:return None
    if FORGET_LAST.match(low):return 'forget_last',''
    if FORGET_ALL.match(low):return 'forget_all',''
    if LEFT_OFF.match(asked):return 'left_off',''
    if SAME_GOAL.match(asked):return 'same_goal',''
    if ALL.match(asked):return 'all',''
    if (match:=ABOUT.match(asked)):return 'about',match['topic']
    if (match:=MY.match(asked)):return 'my',match['topic']
    if (match:=FORGET_ABOUT.match(low)):return 'forget',match['topic']
    match=REMEMBER.match(phrase)
    if match and '?' not in phrase:
        fact=match['fact'].strip(' ,:')
        if len(fact)<3 or _TALK.match(fact):return None
        if fact.casefold().startswith('to '):
            from .timed_reminders import parse as timed
            if (timed('remind me '+fact) or ('',))[0]=='add':return 'remind','remind me '+fact   # "remember to sell my ore in 20 minutes"
        return 'add',fact
    return None


def saves(text):
    """True for a request that would add to or delete from the memory: never run on uncertain speech."""
    from .session_memory import FORGET
    found=parse(text)
    return found is not None and not FORGET.match(phrase_of(text).casefold()) and found[0] in ('add','remind','forget','forget_last','forget_all','same_goal')


def clearly_meant(text):
    """Spoken: is this the player telling Nexus about themselves (or using its name), rather than talk in the room?"""
    if _NAMED.search(tidy(text,600)):return True
    found=parse(text)
    return found is not None and found[0]=='add' and re.search(r"\b(?:remember|in mind|note)\b",str(text),re.I) is not None and _OWN.match(found[1]) is not None


class LongMemory:
    def __init__(self,path=None,*,today=None):
        self.path=Path(path) if path is not None else None
        self.today=today or (lambda:datetime.date.today().isoformat())
        self.private=False;self.on=True
        self.items=[]            # oldest first: {'id','kind','text','said'}
        self.recent=[]           # ids saved since Nexus started, newest last
        try:self._refresh()
        except OSError:pass      # in use by another program: read again before the first change

    # File ----------------------------------------------------------------------------------------------------
    def _refresh(self):
        """Read the file. Raises OSError when it exists but can't be read, so a change never replaces what it can't see."""
        if self.path is None:return
        from .safe_store import read,damaged
        if damaged(self.path,format=FORMAT,limit=MAX_BYTES):return   # keep what is in memory; the next save sets the file aside
        data=read(self.path,limit=MAX_BYTES);items=[];seen=set();counts={}
        for item in reversed(data.get('items') if isinstance(data.get('items'),list) else []):
            if not isinstance(item,dict):continue
            kind=item.get('kind');text=tidy(item.get('text'));said=item.get('said');ident=item.get('id')
            if kind not in LIMITS or not text or not isinstance(ident,str) or not re.fullmatch(r'[0-9a-f]{8}',ident) or ident in seen:continue
            if not isinstance(said,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',said) or counts.get(kind,0)>=LIMITS[kind]:continue
            seen.add(ident);counts[kind]=counts.get(kind,0)+1;items.append({'id':ident,'kind':kind,'text':text,'said':said})
        self.items=items[::-1];self.on=data.get('on') is not False

    def _write(self,items,on=None):
        on=self.on if on is None else on
        if self.path is not None:
            from .safe_store import write
            write(self.path,json.dumps({'format':FORMAT,'on':on,'items':items},ensure_ascii=False,indent=1),format=FORMAT,limit=MAX_BYTES)
        self.items=items;self.on=on

    # Changes: each raises OSError when it could not be saved, and then nothing changed ------------------------
    def active(self):return self.on and not self.private

    def add(self,kind,text):
        """Returns 'added', 'updated', 'full' or 'off'. A goal or ship replaces the last one; "my org is X" replaces the older "my org is Y"."""
        text=tidy(text)
        if not self.active() or not text:return 'off'
        self._refresh()
        if not self.on:return 'off'
        subject=re.match(r"(?:my|our) (?:[\w'\-]+ ){1,4}?(?:is|are)\b",text,re.I) if kind=='fact' else None
        def replaced(item):
            if item['kind']!=kind:return False
            old=item['text'].casefold()
            return LIMITS[kind]==1 or old==text.casefold() or subject is not None and old.startswith(subject[0].casefold()+' ')
        kept=[i for i in self.items if not replaced(i)];updated=len(kept)<len(self.items)
        same=[i for i in kept if i['kind']==kind]
        if len(same)>=LIMITS[kind]:
            if kind=='fact':return 'full'   # never drop something the player asked to keep
            kept.remove(same[0])
        item={'id':secrets.token_hex(4),'kind':kind,'text':text,'said':self.today()}
        self._write(kept+[item]);self.recent=(self.recent+[item['id']])[-50:]
        return 'updated' if updated else 'added'

    def edit(self,ident,text):
        text=tidy(text)
        if not text:raise ValueError('Write something, or delete the line.')
        if _SECRET.search(text):raise ValueError("Passwords and codes don't belong here.")
        self._refresh()
        if not any(i['id']==ident for i in self.items):raise ValueError('That line is no longer in the list.')
        self._write([{**i,'text':text} if i['id']==ident else i for i in self.items])

    def delete(self,idents):
        """Delete these entries, in private mode too. Returns how many were there."""
        idents=set(idents);self._refresh()
        kept=[i for i in self.items if i['id'] not in idents];gone=len(self.items)-len(kept)
        if gone:self._write(kept)
        return gone

    def clear(self):
        """Delete everything, with any damaged copies kept beside the file. The on/off choice stays."""
        on=self.on
        if self.path is not None:
            self.path.unlink(missing_ok=True)
            for extra in self.path.parent.glob(self.path.name+'.damaged-*'):extra.unlink(missing_ok=True)
        self.items=[];self.recent=[]
        if not on:self._write([],on=False)

    def switch(self,on):
        self._refresh();self._write(self.items,on=bool(on))

    # Reading -------------------------------------------------------------------------------------------------
    def last(self):
        """The newest entry saved since Nexus started, or None."""
        return next((i for ident in reversed(self.recent) for i in self.items if i['id']==ident),None)

    def one(self,kind):
        return next((i for i in reversed(self.items) if i['kind']==kind),None)

    def about(self,topic,every=False):
        """Entries that share a word with topic (all of its words with every=True), best match first."""
        wanted=words(topic)
        if not wanted:return []
        scored=[(len(wanted&words(i['text'])),n,i) for n,i in enumerate(self.items)]
        return [i for score,_,i in sorted(scored,key=lambda s:s[:2],reverse=True) if score and (not every or score==len(wanted))]

    def line(self,item):
        when=day(item['said'],self.today());text=item['text']
        return {'fact':to_you(text),'goal':f'your goal {when} was to {re.sub("^to ","",text,flags=re.I)}','ship':f'you were flying the {text} {when}',
                'bought':f'you bought the {text} {when}','owned':f'you own the {text}'}[item['kind']]

    def prompt(self,question):
        """Up to PROMPT_CHARS of what matters for this question, labelled as the player's word ('' when nothing does)."""
        if not self.active():return ''
        picked=self.about(question)[:4]
        picked+=[i for i in reversed(self.items) if i['kind']=='fact' and i not in picked and _STANDING.match(i['text'])][:2]
        out='';head='Player said in earlier sessions (unverified): '
        for item in picked:
            piece=item['text'] if item['kind']=='fact' else self.line(item)
            if len(head)+len(out)+len(piece)+3<=PROMPT_CHARS:out+=('; ' if out else '')+piece
        return head+out+'.' if out else ''


def known_item(kb,name):
    """Is this the name of a ship, item or commodity in the records? Keeps "I just bought a pizza for 20" out of the file."""
    if kb is None:return False
    tokens=re.findall(r'\w+',str(name).casefold())[:8]
    if not tokens:return False
    import sqlite3
    try:
        with kb.connect() as db:
            rows=db.execute('SELECT DISTINCT category FROM records WHERE records MATCH ? LIMIT 50',('name : "'+' '.join(tokens)+'"',)).fetchall()
    except sqlite3.Error:return False
    return any(c.startswith(('items','ships','vehicles','commodities')) for c, in rows)


TOO_LONG='That\'s too long for me to keep. Give it to me in one or two short sentences.'
UNSAVED="I couldn't save that: my memory file is in use or the disk is full. Try again in a moment."


def keep_session(memory,before,text,*,kb=None,spoken=False):
    """After SessionMemory.note: keep the goal, ship or purchase it just took in. before = snapshot(memory). Returns False when saving failed."""
    store=memory.lasting
    if store is None or not store.active():return True
    goal,ship,bought=before
    try:
        if memory.goal and memory.goal!=goal:
            # "Tonight I want to ..." is also how people talk to each other, so spoken it stays in this session only.
            if not spoken or re.match(r"^(?:my goal|set (?:my|a|the) )",phrase_of(text),re.I) or _NAMED.search(tidy(text,600)):store.add('goal',memory.goal)
        if memory.ship and memory.ship!=ship:
            from .conversation import one_ship
            if not spoken or one_ship(kb,memory.ship):store.add('ship',memory.ship)
        if memory.purchases and memory.purchases!=bought:
            new=memory.purchases[-1]
            if not spoken or known_item(kb,new['item']):store.add('bought',new['item']+(f' for {new["price"]:,} aUEC' if new['price'] else ''))
    except OSError:return False
    return True


def snapshot(memory):return memory.goal,memory.ship,memory.purchases


def _listed(store,items,limit=SPOKEN_LIST):
    shown='; '.join(store.line(i) for i in items[:limit]);more=len(items)-limit
    return shown+(f'; and {more} more, all listed in Settings, General, What Nexus remembers' if more>0 else '')


def kind(memory,text):
    """Kind for the spoken-command filter: 'recall' (read only), 'remember' (changes the file) or None. No side effects."""
    store=getattr(memory,'lasting',None);found=parse(text)
    if store is None or found is None:return None
    op,topic=found
    if op in ('add','remind'):return 'remember'
    if op=='forget_last':return 'remember' if memory.expects() and memory.pending[0]=='remember' or store.last() else None
    if op=='forget_all':return 'remember' if store.items else None
    if op=='forget':return 'remember' if store.about(topic,every=True) else None
    if op=='same_goal':return 'remember' if store.active() and store.one('goal') else None
    if op in ('all','left_off'):return 'recall'
    if store.private or not store.about(topic,every=op=='my'):return None
    return 'recall' if op=='about' or _answer_my(store,topic) else None


def _answer_my(store,topic):
    return next((i for i in reversed(store.items) if i['kind']=='fact' and re.match(re.escape(topic)+r" (?:is|are|was|were)\b",i['text'],re.I)),None)


def save_fact(memory,fact):
    store=memory.lasting
    try:result=store.add('fact',fact)
    except OSError:return UNSAVED
    if result=='full':return f'My memory is full at {LIMITS["fact"]} things. Delete some in Settings, General, What Nexus remembers.'
    if result=='off':return 'I didn\'t save that: remembering is switched off.'
    return ('Updated: ' if result=='updated' else 'I\'ll remember: ')+to_you(tidy(fact))+'.'


def answer_pending(memory,what,value):
    """The player said yes to 'remember' or 'forget_all' (conversation.handle)."""
    store=memory.lasting
    if store is None:return None
    if what=='remember':return save_fact(memory,value) if store.active() else 'Private mode is on or remembering is switched off, so I didn\'t save it.'
    try:store.clear()
    except OSError:return 'I couldn\'t delete my memory file: another program is using it. Nothing is confirmed deleted; try again.'
    memory.forget()
    return 'Done. I\'ve deleted everything you asked me to remember.'


def handle(memory,text,*,spoken=False):
    """Answer a memory request: (reply, tone) or None for any other text. ('remind' is conversation.handle's.)"""
    store=memory.lasting;found=parse(text)
    if store is None or found is None or found[0]=='remind' or kind(memory,text) is None:return None
    op,topic=found
    if op=='add':
        from .session_memory import RANK
        if RANK.match(topic.casefold()):return None   # "remember that I'm junior with Covalex": conversation.handle passes it on as a rank
        if _SECRET.search(topic):return 'I don\'t keep passwords or codes. Nothing saved.','note'
        if store.private:return 'Private mode is on, so I won\'t remember that.','note'
        if not store.on:return 'Remembering between sessions is switched off in Settings, General, What Nexus remembers. Nothing saved.','note'
        if spoken and not clearly_meant(text):
            memory.ask('remember',topic)
            return f'Should I remember this for next time: {to_you(topic)}? Say yes or no.','clarify'
        return save_fact(memory,topic),'note'
    if op=='same_goal':
        memory.goal=store.one('goal')['text']
        return f'Picking it back up. Goal for this session: {memory.goal}.','note'
    if op=='forget_all':
        count=len(store.items);memory.ask('forget_all',None)
        return f'That deletes {"the one thing" if count==1 else f"all {count} things"} I remember from you, for good. Say yes to delete, or no.','clarify'
    if op in ('forget_last','forget'):
        items=[store.last()] if op=='forget_last' else store.about(topic,every=True)
        if len(items)>1:
            return f'I remember {len(items)} things about that: {_listed(store,items)}. Tell me which one, or delete them in Settings, General, What Nexus remembers.','clarify'
        try:store.delete([items[0]['id']])
        except OSError:return 'I couldn\'t delete that: my memory file is in use. Try again in a moment.','note'
        drop_from_session(memory,items[0])
        return 'Forgotten: '+store.line(items[0])+'.','note'
    # Reading it back.
    if store.private:return 'Private mode is on, so I\'m leaving what you told me earlier alone.','status'
    if op=='left_off':
        items=[i for i in (store.one('goal'),store.one('ship')) if i]
        if not items:return 'You haven\'t told me a goal or a ship to pick up from. Say, for example: my goal is to buy a Prospector.','status'
        text='Last I heard, '+' and '.join(store.line(i) for i in items)+'.'
        return text+(' Say "same goal" to pick it back up.' if items[0]['kind']=='goal' and memory.goal is None else ''),'status'
    if op=='my':return (lambda line:line[:1].upper()+line[1:]+'.')(store.line(_answer_my(store,topic))),'status'
    if op=='about':return 'You told me: '+_listed(store,store.about(topic))+'.','status'
    session=memory.summary(spoken=True)
    # This session's goal, ship and purchases are already in the session line; facts only live here.
    items=[i for i in reversed(store.items) if i['kind']=='fact' or i['id'] not in store.recent]
    if not items:return (session or 'Nothing yet. Say, for example: remember that my org is Red Wind.'),'status'
    return ' '.join(p for p in (session,'From before, I remember: ' if session else 'I remember: ') if p)+_listed(store,items)+'.','status'


def recall_kind(memory,text):
    """"What's my goal" or "what have I bought" when this session has no answer: what the player said last time, or ''."""
    store=memory.lasting
    if store is None or not store.active():return ''
    low=phrase_of(text).casefold()
    kind_=next((k for pattern,k in WHAT_KIND if pattern.search(low)),None)
    if kind_ is None or {'bought':memory.purchases,'goal':memory.goal,'ship':memory.ship}[kind_]:return ''
    items=[i for i in reversed(store.items) if i['kind']==kind_]
    return 'Nothing new this session, but '+_listed(store,items)+'.' if items else ''


def drop_from_session(memory,item):
    """Forgetting a saved goal, ship or purchase also drops this session's copy, so it isn't repeated."""
    if item['kind']=='goal' and memory.goal==item['text']:memory.goal=None
    elif item['kind']=='ship' and memory.ship==item['text']:memory.ship=None
    elif item['kind']=='bought':memory.purchases=[p for p in memory.purchases if not (item['text']+' ').startswith(p['item']+' ')]
    elif item['kind']=='owned':memory.fleet=[s for s in memory.fleet if s!=item['text']]
