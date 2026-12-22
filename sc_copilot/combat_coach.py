"""Combat coach: plain-word dogfighting tips for a pilot who is still learning (owner request 2026-12-21).

Separate from the combat watch, which only calls out danger. The coach has its own switch and does two things: a short tip
during a fight that fits what the player's own ship is doing, and the basics explained when asked ("how do I match their
vector?") or in one line after a fight. A term is explained the first time it comes up in a session.

The telemetry has no enemies at all, so nothing here claims to know where a target is, how it moves or whether a shot hit.
Advice only: nothing here sends an action. The basics follow community guides for Alpha 4.6 to 4.10 and the comments in
CIG's SDK 5.0.4 (coupled flight, ESP); they are general advice, not tested in game by Nexus.
"""
import math
import re

GAP=20           # seconds between tips in a fight
AGAIN=150        # the same tip is not repeated sooner
OPENING=8        # let the player settle into the fight before the first general tip
SETTLED=4        # general tips wait until nothing has hit for this long
HOLD=2           # a state must last this long before it gets a tip
SLOW=50          # meters per second; under this a ship in a fight is easy to hit
AFTER=(4,25)     # seconds after a fight ends in which one lesson may be given

# key: (first time, with the term explained; later reminder)
TIPS={
    'escape':("Time to get out. Turn away at an angle, not in a straight line, and boost. Come back when your shields have recovered.",'Break off at an angle and boost.'),
    'missile':("Drop a flare, then change direction. Flares are decoys the missile can chase instead of you.",'Flare, then change direction.'),
    'slow':("You're nearly standing still, so you're easy to hit. Strafe: slide sideways or up and down while you keep aiming.",'Too slow. Keep strafing.'),
    'decoupled':("You're decoupled. That means the ship keeps drifting the old way while you turn. If you're losing them, switch back to coupled.",'Still decoupled. Go coupled if you drift away.'),
    'boost':("Boost is running dry. It's your short burst of extra thrust, so save it for dodging and getting away.",'Save your boost for dodging.'),
    'vector':("Try to match their vector. That means flying the same direction and speed as them, so they stay still in your sights.",'Match their vector: same direction, same speed.'),
    'jousting':("Avoid jousting. That's flying head-on at each other, over and over. Slow down before you pass, and slide to one side.",'Slow down before you pass them, and slide to one side.'),
    'strafe':("Keep strafing. That means sliding sideways or up and down while your nose stays on them. It makes you harder to hit.",'Keep strafing while you aim.'),
    'range':("If your shots keep missing, get closer. Fire from where you hit them, not from as far as the guns reach.",'Missing? Close the distance.'),
}
GENERAL=('vector','strafe','jousting','range')

# Answers to a question. One idea each, what to do first.
BASICS={
    'vector':"Matching a vector means flying the same direction and speed as your target. Get behind or beside them, then adjust your throttle until the distance stops changing. They'll hang almost still in your sights, and most of your shots will land. Keep a little sideways movement so you're not an easy target yourself.",
    'jousting':"Jousting is when two ships fly head-on at each other, pass, turn around and do it again. You only get a second to shoot, and the bigger guns win. Slow down before you pass, slide to one side, and turn with them so you end up behind or beside them.",
    'strafe':"Strafing means sliding sideways, up or down while your nose stays on the target. Change direction every second or two, because a steady slide is easy to predict. Pair it with small throttle changes so you keep your distance.",
    'decoupled':"In coupled flight the ship goes where you point it, and stops drifting for you. Decoupled, it keeps moving the old way while you turn freely, so you can fly past someone and still shoot at them. Learn coupled first. Decoupled makes it easy to drift too far out or into something.",
    'range':"Fight at the distance where your shots actually land. Too far and they dodge everything, too close and you fly past them. If you keep missing, close in. If you keep overshooting, slow down earlier.",
    'boost':"Boost is a short burst of extra thrust that runs out and refills. Use quick taps to change direction or dodge. Don't hold it to chase, or you'll fly past them. Always keep some back for getting away.",
    'missiles':"When you get a missile warning, drop a flare or chaff and change direction at the same time. Flares, called decoys in game, give the missile something else to chase. Chaff, called noise, hides you from its radar. Don't drop them all at once, and don't keep flying straight.",
    'power':"You can move power between weapons, shields and engines. Before a fight and when you're taking hits, favour shields. When you have a clean shot, favour weapons. When you need to dodge or run, favour engines. I can't see how it's split, so check your power display.",
    'shields':"Treat falling shields as a timer. When they get low, stop trading shots, slide away at an angle and let them recover. If only one side is weak, turn a stronger side toward the enemy.",
    'escape':"Leave before your hull is taking the hits. Turn away at an angle, boost, and drop a flare if something is locked on you. Get out of their line of fire before you switch to NAV, the travel mode, because your shields and weapons are off in it.",
    'esp':"ESP is an aiming aid. It softens your controls when your nose is close to the target, so small corrections are easier. It doesn't aim for you. If your aim feels sluggish near a target, try it turned down or off.",
}
OVERVIEW=("Start with three things. First, match their vector: fly the same direction and speed as them, so they stay still in your sights. "
          "Second, keep strafing, which means sliding sideways while you aim, so you're hard to hit. Third, leave early: when your shields are nearly gone, turn away and boost. "
          "Fight one enemy at a time, and practise in Arena Commander, where losing a ship costs nothing. Ask me about any of those, or about boost, missiles, power or range.")
LEAD=(r"(?:(?:so|ok|okay|and|but|nexus|hey nexus)[, ]+)*(?:how (?:do|can|should|would) (?:i|you|we)|how (?:close|far)|how to|how does|how do|what(?:'s| is| are| does| do)|when (?:should|do) i|should i|why (?:should|do|would|does|is|are) ?(?:i|you|we)?"
      r"|explain|tell me about|teach me(?: about| how to| to)?|help me(?: with| to)?)\b")
FIGHT=r'\b(?:combat|(?:dog ?)?fight(?:s|ing)?|battle|enemy|enemies)\b'
TOPICS=(
    ('vector',r"\b(?:match(?:ing)? (?:(?:a|the|their|his|her|its|an?|my) )?(?:(?:enemy|target|opponent)(?:'?s)? )?(?:vectors?|velocity|speed)|vector matching|velocity matching)\b",False),
    ('jousting',r'\bjoust(?:s|ing)?\b',False),
    ('strafe',r'\bstraf(?:e|ing)\b',False),
    ('decoupled',r'\b(?:de-?coupled|decoupling|coupled)\b',False),
    ('missiles',r'\b(?:dodge|avoid|escape|beat|shake|evade|survive) (?:a |the )?missiles?\b|\b(?:use|using) (?:my |the )?(?:flares?|chaff|countermeasures|decoys?)\b|^.{0,30}\b(?:flares|chaff|countermeasures)$',False),
    ('esp',r'\b(?:esp|enhanced stick precision)\b',False),
    ('escape',r'\b(?:escape|get away|disengage|run away|break off|leave)\b',True),
    ('range',r'\b(?:range|distance|how (?:close|far))\b',True),
    ('boost',r'\b(?:boost|afterburner)\b',True),
    ('power',r'\bpower\b',True),
    ('shields',r'\bshields?\b',True),
)
GENERAL_ASK=re.compile(r"(?:give me |any |got any |i need |i want )?(?:some |more )?(?:combat|dog ?fight(?:ing)?|fighting) (?:tips|advice|help|basics|lessons?|coaching)"
                       r"|(?:(?:how (?:do|can) i|teach me(?: how)? to|help me(?: to)?) (?:get better (?:at|in) |win |survive |learn |improve (?:at|in|my) )?(?:a |in |more |at )*(?:combat|dog ?fight(?:s|ing)?|fight(?:s|ing)?)(?: (?:better|skills))?)"
                       r"|why do i (?:keep|always) (?:dying|losing|die|lose)(?: in (?:combat|fights|dogfights|arena commander))?")
SWITCH=re.compile(r"(?:please )?(?:(?:turn|switch) (on|off) (?:the |your |my )?combat (?:coach(?:ing)?|tips)|(?:turn|switch) (?:the |your |my )?combat (?:coach(?:ing)?|tips) (on|off)|combat (?:coach(?:ing)?|tips) (on|off)|(start|stop|enable|disable) (?:the )?combat (?:coach(?:ing)?|tips))")
HELP='/dogfight [topic or ship]. Topics: '+', '.join(BASICS)+'.'


def _phrase(text):
    if not isinstance(text,str) or len(text)>200:return ''
    return ' '.join(text.casefold().replace('\u2019',"'").strip().rstrip('.?!').split())


def switch(text):
    """True for "combat coach on", False for "turn off the combat coach", None for anything else."""
    phrase=re.sub(r"^(?:(?:hey |ok |okay )?nexus[, ]+)",'',_phrase(text));match=SWITCH.fullmatch(phrase)
    return None if match is None else next(g for g in match.groups() if g) in ('on','start','enable')


def topic(text):
    """The basic a question is about, 'overview' for a general one, or None. Words with other meanings (range, power,
    boost, shields) need the question to be about fighting."""
    phrase=_phrase(text)
    if not phrase:return None
    if GENERAL_ASK.fullmatch(phrase):return 'overview'
    if not re.match(LEAD,phrase):return None
    for key,pattern,fighting in TOPICS:
        if re.search(pattern,phrase) and (not fighting or re.search(FIGHT,phrase)):return key
    return None


def reply(text):
    key=topic(text)
    return None if key is None else OVERVIEW if key=='overview' else BASICS[key]


def command(verb,args):
    if verb!='/dogfight':return None
    if not args or args==['']:return OVERVIEW
    key=args[0].casefold() if len(args)==1 else ''
    if key not in BASICS:raise ValueError('Usage: '+HELP)
    return BASICS[key]


def project(frame,present):
    """The two pilot settings the tips need. An absent flag inside a present setting is the documented false."""
    out={}
    for key in ('coupled','esp'):
        setting=present(frame,'vehicle.state.flight.settings.ifcs_'+key)
        if setting is not None:out['ifcs_'+key]=present(setting,'active') is True
    return out


def _number(value):return type(value) in (int,float) and math.isfinite(value)


class Coach:
    """Picks at most one tip at a time from the player's own ship state. update() is safe to call several times a second."""
    def __init__(self):
        from .combat_watch import Tracker
        self.tracker=Tracker();self.said={};self.last=-math.inf;self.since={};self.missile=False;self.missile_at=-math.inf
        self.fight=None;self.ended=None;self.general=0

    def held(self,key,on,now):
        """True once a state has lasted HOLD seconds."""
        if not on:self.since.pop(key,None);return False
        return now-self.since.setdefault(key,now)>=HOLD

    def candidates(self,values,fight,now):
        from .combat_watch import lit,pct
        shield,hull,speed=pct(values.get('shield_pct')),pct(values.get('hull_pct')),values.get('speed_raw')
        missile=lit(values.get('warning_missile'))
        if missile and not self.missile:self.missile_at=now
        self.missile=missile;recent=now-fight.last_threat<=SETTLED
        slow=self.held('slow',_number(speed) and 0<=speed<SLOW,now);drifting=self.held('decoupled',values.get('ifcs_coupled') is False,now)
        if recent and shield is not None and shield<=10 and hull is not None and hull<=70:yield 'escape'
        if now-self.missile_at<=6 and values.get('decoy_amount')!=0:yield 'missile'
        if recent and slow:yield 'slow'
        if values.get('boost_critical') is True:yield 'boost'
        if recent and drifting:yield 'decoupled'
        if not recent and now-fight.started>=OPENING:yield GENERAL[self.general%len(GENERAL)]

    def update(self,values,now,*,quiet=True):
        """A tip to say now, or None. quiet: nothing else is being said, so a tip may be used up."""
        flying=isinstance(values,dict) and values.get('landed') is not True and values.get('vehicle_type') in (None,'spaceship')
        self.tracker.update(values if flying else {},now);self.tracker.pending.clear()
        fight=self.tracker.current
        if fight is None:
            if self.fight is not None:
                self.ended=now if not self.fight.interrupted else None;self.lesson=self.after(self.fight);self.fight=None;self.since={}
            return self.debrief(now,quiet)
        self.fight=fight;self.ended=None
        for key in self.candidates(values,fight,now):
            if not quiet or now-self.last<GAP:continue
            if now-self.said.get(key,-math.inf)<AGAIN:
                if key in GENERAL:self.general+=1
                continue
            if key in GENERAL:self.general+=1
            return self.say(key,now)
        return None

    def say(self,key,now):
        text=TIPS[key][key in self.said];self.said[key]=self.last=now
        return text

    @staticmethod
    def after(fight):
        """The lesson that fits how the fight went, from the player's own shields and hull."""
        if fight.min_shield is not None and fight.min_shield<=10:return 'Your shields ran out in that one. Next time, break off when they pass 25 percent and let them recover.'
        if fight.min_hull is not None and fight.start_hull is not None and fight.start_hull-fight.min_hull>=10:return 'You took some hull damage there. Keep sliding sideways while you aim, so fewer shots land.'
        return None

    def debrief(self,now,quiet):
        if self.ended is None or now-self.ended<AFTER[0]:return None
        if now-self.ended>AFTER[1]:self.ended=None;return None
        if not quiet:return None
        self.ended=None
        return self.lesson
