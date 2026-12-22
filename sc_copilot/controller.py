"""The traffic controller: Marlow, the first of the crew beside the ship computer, with their own voice and character. The members the
player makes are in crew_members.py, which can also give the controller another name and story.

Owner request 2026-12-22 (Wingman AI's crew as the example; ideas only, none of its code). The microphone is always open and there
is no wake word, so `parse` works out who is meant: a call by name or job ("Control, ...", "Tower, ...", "ATC, ..."), or words that only
a controller would be asked ("requesting landing", "am I cleared to land?"). Everything else stays with the ship computer.

A controller must never invent a clearance. `Desk` keeps what was really seen: a hail the game accepted (official_telemetry) and
the hangar messages in the live log (game_log.py). Its answers are fixed sentences about exactly that, and `checked` takes any
clearance, hangar or request the model made up out of a freely worded answer. Pure: nothing here speaks or sends.
"""
import re
from dataclasses import dataclass,replace

CHARACTER={'name':'Marlow','manner':'crisp','job':'control','title':'traffic controller',
           'backstory':'You are the traffic controller on the comms, not the ship computer. Twenty-two years in the tower, first at Port Olisar, later wherever '
                       'the traffic was worst. You have watched every landing mistake a pilot can make, most of them twice, and you keep a mug from a station that no longer exists.',
           'attitude':'Calm, brief and dry. Radio manners, plain words, patient with new pilots, unimpressed by hot-dogging.'}
RULE=(' You are on the comms from the tower; the ship has its own computer. You can not see the hangar system from here: never say that a landing or departure was requested, '
      'cleared, granted or refused, and never give a hangar, pad or queue number.')
VOICE='controller_bright'     # the owner's pick, 2026-12-22
SPARE='controller_calm'     # when the ship computer already uses VOICE
CONTROL_NEWS=frozenset(('hangar-ready','hangar-queue','impounding','impounded'))   # reactions the controller says instead of Nexus
RECENT=30                     # seconds after the controller spoke in which "thanks" and "say again" are for them
KNOWN=600                     # a hangar call or request older than this is not repeated as current
READ_ONLY=frozenset(('hello','who','thanks','again','cleared','which','queue'))   # fine to answer when the words were heard badly

SURE=r"(?:(?:air )?traffic control(?:ler)?|a\.? ?t\.? ?c\.?|(?:flight|hangar|landing|station) control(?:ler)?)"
SHORT=r"(?:control(?:ler)?|tower|marlow)"
ANY=r"(?:"+SURE+r"|"+SHORT+r"|landing services)"
COMPUTER=re.compile(r"(?:(?:hey|ok|okay) )?nexus\b[,.!: ]*")
CALLED=re.compile(r"(?P<hey>(?:hey|hi|hello|ok|okay)[, ]+)?(?:the )?(?:(?P<sure>"+SURE+r")|"+SHORT+r")(?![\w'])(?P<mark>\s*[,.!:?]+)?\s*")
TAIL=re.compile(r",\s*"+r"(?:"+SURE+r"|"+SHORT+r")$")
ASKS=re.compile(r"(?:what|which|where|when|why|how|who|can|could|should|do|does|am)\b")     # not "is": "traffic control is busy"
FILLER=re.compile(r"^(?:(?:uh+|um+|so|well|please|okay|ok|yes|yeah)\b[, ]*)+")
SIGN_ON=re.compile(r"^this is [\w' -]{1,30}?[,.]? (?=request|asking|ready|inbound|coming|looking)")
PLACE=r"(?: (?:at|on|in|from|to) [\w' .-]{2,40})?(?: (?:please|now|again))*"
LAND=r"(?:(?:a |the |my |our )?(?:landing|docking)(?: (?:permission|clearance|request|services?|slot))?|(?:permission|clearance) (?:to|for) (?:land(?:ing)?|dock(?:ing)?)|to land)"
LEAVE=r"(?:(?:a |the |my |our )?(?:take ?off|departure|launch)(?: (?:permission|clearance|request))?|(?:permission|clearance) (?:to|for) (?:take ?off|departure|depart|leave|launch)|to (?:take ?off|depart|leave|launch))"
ASKING=r"(?:(?:i am |i'm |we are |we're )?(?:requesting|asking for)|request|ask for)"
WISH=r"(?:"+ASKING+r"|(?:can|could|may) (?:i|we|you) (?:please )?(?:get|have|give (?:me|us)|request|ask for)|(?:i|we)(?:'d| would) like|(?:i|we) (?:need|want)|(?:i'm |we're )?(?:ready|looking|inbound)(?: for)?|get (?:me|us)|give (?:me|us))"
HAIL=re.compile(r"(?:please )?(?:call|hail|contact|radio|raise)(?: up)? (?:the )?"+ANY+PLACE)
VIA=re.compile(r"(?:please )?(?:call|hail|contact|radio|ask|tell) (?:the )?"+ANY+r" (?:for |to (?:request|ask for|get) |and (?:request|ask for|ask|get) )(?P<what>.+)")
REQUEST={'land':re.compile(ASKING+' '+LAND+PLACE+r"|permission to (?:land|dock)"+PLACE+r"|landing permission"+PLACE),
         'leave':re.compile(ASKING+' '+LEAVE+PLACE+r"|permission to (?:take ?off|depart|launch)"+PLACE)}
WISHED={'land':re.compile(r"(?:"+WISH+r" )?(?:"+LAND+r"|(?:a |my )?(?:landing )?(?:hangar|pad))"+PLACE+r"|(?:(?:i'm|we're) )?coming in(?: to land| for (?:a )?landing)?"+PLACE),
        'leave':re.compile(r"(?:"+WISH+r" )?"+LEAVE+PLACE)}
DOORS=re.compile(r"open (?:the |my |our )?hangar(?: bay)?(?: doors?)?"+PLACE)
GO=r"(?:to land|for landing|to dock|to take ?off|for take ?off|for departure|to depart|to launch)"
CLEARED=re.compile(r"(?:am i|are we) (?:now |still |already )?(?:cleared|clear|allowed|good|okay|ok) "+GO+PLACE+
                   r"|do (?:i|we) have (?:a |any |my |our )?(?:(?:landing |takeoff )?(?:clearance|permission)(?: "+GO+r")?|(?:a )?(?:landing )?(?:hangar|pad)(?: yet| assigned| ready)+)"+PLACE+
                   r"|(?:is|has) (?:my|our) (?:landing )?(?:hangar|pad|landing|clearance) (?:been )?(?:ready|assigned|approved|cleared|confirmed|granted)(?: yet| now)*"
                   r"|(?:did|have) (?:they|you) (?:given?|assign(?:ed)?|clear(?:ed)?) (?:me|us)(?: (?:a|my) (?:hangar|pad)| "+GO+r")(?: yet)?")
CLEARED_NAMED=re.compile(r"(?:am i|are we) (?:now |still )?(?:cleared|clear|good|okay|ok)(?: to (?:go|come in|enter|leave))?|any (?:word|news)(?: yet)?|what's (?:my|our) status|(?:can|may) (?:i|we) (?:land|come in|take ?off|leave|go)(?: now| yet)*")
WHICH=re.compile(r"(?:which|what) (?:landing )?(?:hangar|pad)(?: number)? (?:is mine|is ours|am i (?:in|assigned|assigned to|cleared for)|do i (?:have|use|go to|land (?:at|in|on))|did (?:i|we) get|should i (?:use|land (?:at|in|on)))"
                 r"|(?:what|where)(?: is|'s) (?:my|our) (?:(?:landing )?pad|hangar)(?: number)?")
WHICH_NAMED=re.compile(r"where (?:do|should|can) (?:i|we) (?:land|go|park)|which (?:one|hangar|pad)")
QUEUE=re.compile(r"(?:where|what number|what place) (?:am i|are we) in the (?:hangar|landing) queue|how long is the (?:hangar|landing) queue|what(?: is|'s) (?:my|our) (?:place|position|number) in the (?:hangar|landing) queue")
QUEUE_NAMED=re.compile(r"(?:where|what number|what place) (?:am i|are we)(?: in (?:the |that )?(?:queue|line))?|how long is the (?:queue|line|wait)|what(?: is|'s) (?:my|our) (?:place|position|number)(?: in (?:the )?(?:queue|line))?|(?:am i|are we) next(?: in line)?")
HELLO=re.compile(r"|hi|hello|(?:do )?you (?:read|copy|hear)(?: me)?|come in|(?:are )?you there|radio check|good (?:morning|afternoon|evening)")
WHO=re.compile(r"who (?:are you|is this|am i (?:talking|speaking) (?:to|with))|who's this|what(?: is|'s) your name|introduce yourself|tell me about yourself")
THANKS=re.compile(r"(?:ok(?:ay)? |copy(?: that)? |great )?(?:thanks|thank you|cheers|much appreciated)(?: (?:a lot|very much|so much))?")
AGAIN=re.compile(r"say again|come again|(?:please |can you )?repeat(?: that| the last)?|what did you say|pardon")
SWITCH=re.compile(r"(?:please )?(?:(?:turn|switch) (?P<a>on|off) (?:the )?(?:"+SURE+r"|controller)(?: voice)?|(?:turn|switch) (?:the )?(?:"+SURE+r"|controller)(?: voice)? (?P<b>on|off)|(?P<c>enable|disable) (?:the )?(?:"+SURE+r"|controller))")


@dataclass(frozen=True)
class Call:
    kind:str              # land, leave, hail, cleared, which, queue, hello, who, thanks, again, on, off, or talk (anything else said to them)
    rest:str=''           # what was said to them, without the name
    computer:bool=False   # "Nexus, am I cleared to land?": the ship computer answers


def _kind(phrase,named,recent):
    if not named or phrase:
        for kind,pattern in REQUEST.items():
            if pattern.fullmatch(phrase):return kind
        if HAIL.fullmatch(phrase):return 'hail'
        via=VIA.fullmatch(phrase)
        if via:
            for kind,pattern in WISHED.items():
                if pattern.fullmatch(via['what']):return kind
        for kind,pattern in (('cleared',CLEARED),('which',WHICH),('queue',QUEUE)):
            if pattern.fullmatch(phrase):return kind
    if named:
        for kind,pattern in WISHED.items():
            if phrase and pattern.fullmatch(phrase):return kind
        if DOORS.fullmatch(phrase):return 'hail'
        for kind,pattern in (('cleared',CLEARED_NAMED),('which',WHICH_NAMED),('queue',QUEUE_NAMED),('hello',HELLO),('who',WHO)):
            if pattern.fullmatch(phrase):return kind
    if named or recent:
        if THANKS.fullmatch(phrase):return 'thanks'
        if AGAIN.fullmatch(phrase):return 'again'
    return None


def parse(text,recent=False):
    """The Call when the player is talking to the controller, else None. recent: the controller spoke a moment ago."""
    if not isinstance(text,str) or not 2<=len(text)<=400 or text.lstrip().startswith('/') or any(ord(c)<32 for c in text):return None
    plain=' '.join(text.replace('\u2019',"'").split());said=plain.casefold().rstrip('.!? ')
    computer=COMPUTER.match(said);start=computer.end() if computer else 0
    said=said[start:]
    switched=SWITCH.fullmatch(said)
    if switched:return Call('off' if {switched['a'],switched['b'],switched['c']}&{'off','disable'} else 'on')
    called=CALLED.match(said)
    if called:
        tail=said[called.end():]
        phrase=SIGN_ON.sub('',FILLER.sub('',tail,count=1),count=1)
        # Said without a pause, a name is also an ordinary word ("control surfaces", "tower of ..."), so what follows has to fit.
        marked=bool(called['mark'] or called['hey'] and not tail)
        kind=_kind(phrase,True,recent) if phrase or marked or called['sure'] else None
        if kind is not None:return Call(kind,phrase)
        if called['mark'] or (called['sure'] or called['hey']) and ASKS.match(phrase):
            return Call('talk',plain[start+called.end():])
        return None
    last=TAIL.search(said)
    if last:
        phrase=FILLER.sub('',said[:last.start()],count=1)
        return Call(_kind(phrase,True,recent) or 'talk',plain[start:start+last.start()]+('?' if plain.endswith('?') else ''))
    phrase=SIGN_ON.sub('',FILLER.sub('',said,count=1),count=1)
    kind=_kind(phrase,False,recent and not computer)
    return Call(kind,phrase,computer is not None and kind in READ_ONLY) if kind else None


# Calling the station ------------------------------------------------------------------------------------------------
def hail_action(catalog,kind):
    """The game's own action for calling traffic control, or None. catalog: actions the game listed. Only names that plainly
    say so count; a cargo loading area is another request."""
    found=[]
    for action in catalog:
        words=set(action.name.split('_'))
        if not ('atc' in words or {'landing','request'}<=words) or words&{'loading','cargo','cancel','dock','docking','target','gear'}:continue
        landing,leaving=bool(words&{'landing','land'}),bool(words&{'takeoff','departure','depart','launch'})
        if landing and kind=='leave' and not leaving or leaving and kind!='leave' and not landing:continue
        found.append((not (landing if kind!='leave' else leaving),len(words),action.name,action))
    return min(found)[3] if found else None


def ago(seconds):
    if seconds<45:return 'just now'
    minutes=max(1,round(seconds/60))
    return 'about a minute ago' if minutes==1 else f'about {minutes} minutes ago'


class Desk:
    """What the controller really knows, and their fixed sentences about it."""
    def __init__(self):
        self.asked=None;self.ready=None;self.place=None;self.landed=None
        self.last='';self.spoke=None;self.turn=0

    def event(self,event,now):
        if event.kind=='hangar-ready':self.ready=now;self.place=None
        elif event.kind=='hangar-queue':self.place=(event.amount,now);self.ready=None

    def update(self,values):
        """Setting down or lifting off ends whatever was arranged before it."""
        landed=values.get('landed') if isinstance(values,dict) else None
        if type(landed) is not bool:return
        if self.landed is not None and landed!=self.landed:self.asked=self.ready=self.place=None
        self.landed=landed

    def sent(self,kind,now):
        """The game accepted the hail. An answer to an earlier one no longer counts."""
        self.asked=(kind,now);self.ready=self.place=None

    def said(self,text,now):self.last=text;self.spoke=now
    def recent(self,now):return self.spoke is not None and 0<=now-self.spoke<=RECENT

    def pick(self,*lines):
        self.turn+=1;return lines[self.turn%len(lines)]

    def news(self,kind,fact,flying):
        """A reaction in the controller's words: the same fact, and what to do about it when the player is flying."""
        extra={'hangar-ready':' Follow the marker and bring it in slow.','hangar-queue':' Hold clear until your hangar is called.'}.get(kind,'') if flying else ''
        return fact+extra

    def sending(self,kind,name=''):
        """Said while the hail goes out, so it claims nothing about the answer."""
        copy=self.pick('Copy','Heard you')+(', '+name if name else '')+'.'
        if kind=='leave':return copy+' Your departure call is going out now. Stay put until the hangar doors are open.'
        return copy+' Your landing call is going out now. Hold clear until a hangar is called.'

    def status(self,now,*,listening=True):
        """"Am I cleared?" from what was seen, never more than that."""
        if self.ready is not None and 0<=now-self.ready<=KNOWN:
            return f'Your hangar was called ready {ago(now-self.ready)}. '+('Go when the doors are open.' if self.landed else 'Follow the marker, gear down, nice and slow.')
        if self.place is not None and 0<=now-self.place[1]<=KNOWN:
            return f'Not yet. You were number {self.place[0]} in the hangar queue {ago(now-self.place[1])}.'
        blind='' if listening else " I can't hear the hangar calls right now, so watch your visor for the answer."
        if self.asked is not None and 0<=now-self.asked[1]<=KNOWN:
            what='departure' if self.asked[0]=='leave' else 'landing'
            return f'Nothing confirmed yet. Your {what} call went out {ago(now-self.asked[1])}.'+blind
        want='requesting departure' if self.landed else 'requesting landing'
        return f'I have nothing confirmed for you. Say "{want}" and I\'ll put the call out.'+blind

    def which(self,now,*,listening=True):
        if self.ready is not None and 0<=now-self.ready<=KNOWN:return "It's ready, but the number doesn't reach me. Follow the marker on your visor."
        return self.status(now,listening=listening)

    def queue(self,now,*,listening=True):
        if self.place is not None and 0<=now-self.place[1]<=KNOWN:return f'You were number {self.place[0]} {ago(now-self.place[1])}. I\'ll call it when your hangar is ready.'
        if self.ready is not None and 0<=now-self.ready<=KNOWN:return self.status(now,listening=listening)
        return "I don't have a queue number for you."+('' if self.asked else ' Say "requesting landing" and I\'ll put the call out.')

    def answer(self,call,now,*,name='',listening=True,me='Marlow'):
        """The fixed reply to a read-only call."""
        if call.kind in ('cleared','which','queue'):return {'cleared':self.status,'which':self.which,'queue':self.queue}[call.kind](now,listening=listening)
        if call.kind=='again':return self.last or 'Nothing to repeat yet. Go ahead.'
        end=', '+name if name else ''
        if call.kind=='hello':return self.pick(f'Control here. Go ahead{end}.',f'Reading you clear{end}. What do you need?')
        if call.kind=='who':return me+', traffic control. '+('Twenty-two years of telling pilots to slow down. ' if me=='Marlow' else '')+'Your ship has its own computer; I handle landings and departures.'
        return self.pick(f'Safe flying{end}.',f'Any time{end}. Mind the doors.')


# Freely worded answers ------------------------------------------------------------------------------------------------
def pack(character,brief=False):
    """The controller as a personality pack for core.answer, with the rule about clearances added."""
    from .own_character import pack as own_pack
    made=own_pack(character,brief);return replace(made,tone=made.tone+RULE)


PLACES=r"(?:hangar|pad|landing pad|bay|slot)"
STATE=r"(?:ready|open|opened|assigned|reserved|waiting|clear|cleared|confirmed|approved|booked|yours)"
CLAIM=re.compile(r"\b(?:you|we|you guys)(?:'re| are|'ve been| have been| were|'ve got| have| got)(?: \w+){0,2}? (?:cleared|clear (?:to|for)|assigned|approved|(?:landing |departure |takeoff )?(?:clearance|permission)|next in|number \w+|good to (?:land|go))"
                 r"|(?:^|[,;:]\s*)(?:cleared|clear) (?:to|for) (?:land|dock|take|depart|the|"+PLACES+r")"
                 r"|\b(?:clearance|permission|landing request|departure request|request|landing|departure|takeoff)(?: \w+){0,2}? (?:is |was |are |has been |have been )?(?:now )?(?:granted|approved|confirmed|received|accepted|denied|refused|sent|logged)\b"
                 r"|\b(?:permission|clearance) (?:to|for) (?:land|dock|take ?off|depart)\w* (?:is )?(?:granted|denied)\b"
                 r"|\b(?:your|the|a) (?:\w+ )?"+PLACES+r"(?: \w+)?(?: is|'s| has been| was) (?:\w+ )?"+STATE+r"\b"
                 r"|\b(?:hangar|pad|bay)(?: number)? (?:\d+|one|two|three|four|five|six|seven|eight|nine|ten)\b"
                 r"|\bi(?:'ve| have)(?: \w+)? (?:cleared|assigned|requested|reserved|booked|opened|approved)\b|\b(?:cleared|assigned|approved) (?:you|your)\b"
                 r"|\bi(?:'ve|'ll| have| will|'m| am)?(?: \w+)? (?:clear(?:ed|ing)?|assign(?:ed|ing)?|request(?:ed|ing)?|reserv(?:ed|ing)|book(?:ed|ing)?|open(?:ed|ing)|approv(?:ed|ing)) (?:you|your|a|the)\b",re.I)
NOT_YET=re.compile(r"\b(?:once|until|when|if|after|before|unless|whether|wait for|make sure)\b[^,;]*$",re.I)


def claims(sentence):
    """True when the sentence says that a landing, departure or hangar was arranged. "Wait until you're cleared" does not."""
    return any(not NOT_YET.search(sentence[:m.start()]) for m in CLAIM.finditer(sentence.replace('\u2019',"'")))


def checked(text,instead=''):
    """The model's answer without sentences that claim an arrangement; instead: what is really known, said when one was removed."""
    if not isinstance(text,str):return ''
    pieces=re.split(r'((?<=[.!?])\s+|\n+)',text);kept=[];removed=False
    for i in range(0,len(pieces),2):
        if claims(pieces[i]):removed=True;continue
        kept.append(pieces[i]+(pieces[i+1] if i+1<len(pieces) else ''))
    out=''.join(kept).strip()
    return ' '.join(p for p in ((instead if removed else ''),out) if p)
