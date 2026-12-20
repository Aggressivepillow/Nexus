"""Short spoken personality around deterministic replies: callsign, openers and action quips.

Templates only, no model call, so replies stay instant. A wrapper only adds words before or after a reply; it
never edits, rounds or adds a number, and an action line says what was sent, never that it worked. Nothing here
mentions an audience, chat or stream: Nexus talks to one player.
"""
import re

FLAVOURED=frozenset(('balanced','casual','veteran','immersive','cyberpunk','abathur','netrunner','engineer'))
CALLSIGN=re.compile(r"[A-Za-z][A-Za-z0-9 '\-]{0,23}")
NO_AUDIENCE=('This is a private one-to-one session with the player: never address or mention an audience, chat, '
             'viewers, subscribers or a stream.')
OPENERS={'status':('Here you go.','Checking.','Right.'),'note':('Noted.','Got it.','Logged.'),
         'clarify':('Sorry,','Hm,','Say again?'),'undo':('My bad.','Reversing that.','Putting it back.')}
# Action id tokens -> a quip. Says nothing about the result, which arrives later from the game.
QUIPS=(({'shield','shields'},'Anyone lurking out here is in for a rough day.'),
       ({'quantum','qdrive','qt'},'Spooling up.'),({'flightready','engine','engines','power'},'Bringing her to life.'),
       ({'gear','landing'},'Watch the ground.'),({'light','lights','headlight','headlights'},'Let there be light.'),
       ({'door','doors','ramp','ramps'},'Mind the gap.'),({'scan','ping','radar'},'Eyes open.'),
       ({'atc','hangar'},'Calling the tower.'),({'decoupled','decouple'},'Hold on.'),({'mining','salvage','tractor'},'Tools out.'))
GOODNIGHT=re.compile(r"^(?:(?:ok(?:ay)?|alright|all right|right)[, ]+)?(?:it'?s done[, ]+)?(?:good ?night|night night|i'?m (?:logging|heading) (?:off|out)|logging (?:off|out)|signing off|i'?m done for (?:the night|tonight|today)|that'?s it for (?:tonight|today))(?: nexus)?$")


def valid_callsign(value):
    """'' clears it. Letters first, up to 24 letters, digits, spaces, apostrophes or hyphens."""
    if not isinstance(value,str) or any(ord(c)<32 for c in value):return False
    value=value.strip()
    return value=='' or bool(CALLSIGN.fullmatch(value))


def friendly(action):
    """landing_gear_toggle -> landing gear toggle (game ids are snake_case; drop a leading v_)."""
    words=[w for w in str(action).split('_') if w]
    if words[:1]==['v']:words=words[1:]
    return ' '.join(words) or str(action)


class Voice:
    """Per-session phrasing. Rotates openers instead of random choice so tests are deterministic and repeats are rare."""
    def __init__(self,style='balanced',callsign='',pack=''):
        from .personality_packs import get
        self.style=style if isinstance(style,str) else 'balanced';self.callsign=callsign if valid_callsign(callsign) else '';self.count=0
        self.pack=get(pack);self.pack_key=pack if isinstance(pack,str) else ''

    @property
    def flavoured(self):return self.pack is not None or self.style in FLAVOURED

    def name(self,always=False):
        """', Vega' every third reply (or always), else ''."""
        if not self.callsign.strip():return ''
        return ', '+self.callsign.strip() if always or self.count%3==1 else ''

    def _next(self,kind):
        self.count+=1
        options=(self.pack.openers if self.pack else OPENERS).get(kind) or OPENERS.get(kind,('',))
        return options[self.count%len(options)]

    def wrap(self,text,kind='status'):
        """Add an opener and maybe the callsign around text; text itself is kept exactly."""
        if not isinstance(text,str) or not text.strip():return text
        opener=self._next(kind)
        if not self.flavoured:return text
        name=self.name()
        if kind=='clarify':return name[2:]+', '+text if name else text
        if not opener:return text
        if name:opener=opener.rstrip('.,?')+name+('.' if opener[-1:]=='.' else opener[-1:] or '.')
        return opener+' '+text

    def action_sent(self,action,count=1):
        """Spoken line for an action just handed to the game."""
        self.count+=1
        tokens=set(str(action).split('_'))
        line=f'Sending {friendly(action)}.'
        if not self.flavoured:return line
        quip=next((q for words,q in ((self.pack.quips if self.pack else ()) or QUIPS) if words&tokens),'')
        name=self.name()
        return (line[:-1]+name+'.' if name else line)+(' '+quip if quip else '')

    def chain_sent(self,actions):
        names=[friendly(a) for a in actions]
        self.count+=1
        joined=names[0] if len(names)==1 else ', '.join(names[:-1])+' and '+names[-1]
        line=f'Sending {joined}.'
        if not self.flavoured:return line
        name=self.name()
        return line[:-1]+name+'.' if name else line

    def goodnight(self,summary):
        name=self.callsign.strip()
        night=self.pack.goodnight if self.pack else 'Good night'
        head=(night+', '+name+'.') if name and self.flavoured else night+'.'
        return head+(' '+summary if summary else '')

    def prompt_rule(self):
        """Extra system-prompt text for model answers."""
        rule=NO_AUDIENCE
        if self.pack:rule+=' Character: '+self.pack.tone
        if self.callsign.strip():rule+=' The player\'s callsign is '+self.callsign.strip()+'; use it now and then, not in every reply.'
        return rule
