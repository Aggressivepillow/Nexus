"""Combat coach: plain-word dogfighting tips for a pilot who is still learning (owner request 2026-12-21).

Separate from the combat watch, which only calls out danger. The coach has its own switch and does two things: a short tip
during a fight that fits what the player's own ship is doing, and the basics explained when asked ("how do I match their
vector?") or in one line after a fight. A term is explained the first time it comes up in a session.

The telemetry has no enemies at all, so nothing here claims to know where a target is, how it moves or whether a shot hit.
Advice only: nothing here sends an action. The basics are general advice, not tested in game by Nexus. Sources, read 2026-12-23:
- NAV switches shields, weapons and countermeasures off, hold B to switch: CIG's Master Modes guide, https://api.star-citizen.wiki/comm-links/20053
- range, aiming, breaking off, power under fire, which enemy first: https://boostroom.com/blog/best-pve-combat-tips-dogfighting-and-ship-upgrades (Alpha 4.6)
- power keys and what power does: https://atlasreeve.com/guides/power-management/ (updated 2026-07-25)
- flare and chaff keys, flares first: https://starcitizen.tools/Guide:New_Player_Guide (edited 2026-06-06)
- pips and ESP: https://starcitizen.tools/Guide:Controls (edited 2026-07-13); coupled flight, ESP, flares and chaff: CIG's SDK 5.0.4 comments
"""
import math
import re

GAP=20           # seconds between tips in a fight
URGENT_GAP=8     # a tip that can save the ship waits only this long after another one
AGAIN=150        # a habit tip is not repeated sooner, and the wait doubles each time
GENERAL_AGAIN=600   # the same for the general tips
PER_FIGHT=2      # general tips in one fight
OPENING=8        # let the player settle into the fight before the first general tip
SETTLED=4        # general tips wait until nothing has hit for this long
OVER=15          # and stop when nothing has hit for this long: the fight is probably over
HOLD=2           # a state must last this long before it gets a tip
SLOW=50          # meters per second; under this a ship in a fight is easy to hit
LOW_SHIELD=25    # percent: time to leave, while there is still something left to leave with
AFTER=(4,25)     # seconds after a fight ends in which one lesson may be given
DEATH=10         # seconds between losing the ship's readings and the news of the pilot's death
PRAISE_AGAIN=600
LONG=20          # a fight at least this long can earn praise; a bump in the hangar can't
FOLLOW_UP=45     # seconds in which "what does that mean?" is about the last tip
NAV='VEHICLE_MASTER_MODE_NAVIGATION'

# key: (first time, with the term explained; later reminder). The thing to do comes first: there is no time to wait for it.
TIPS={
    'nav':("You're in NAV, the travel mode, so your shields, weapons and flares are off. Keep running, or switch to SCM to fight.",'Still in NAV: no shields, no weapons. Run, or switch to SCM.'),
    'no_shields':("Your shields are off. Turn them back on, and stay out of their line of fire until they fill up.",'Your shields are still off. Turn them on.'),
    'missile':("Drop a flare now, then turn hard. Flares are decoys the missile can chase instead of you.",'Flare, then turn hard.'),
    'chaff':("Drop chaff now, then turn hard. You're out of flares, but chaff can make the missile lose you.",'No flares left. Drop chaff, then turn hard.'),
    'no_flares':("No flares or chaff left. Boost and turn hard, and keep changing direction so it can't follow you easily.",'Nothing left to drop. Boost and turn hard.'),
    'escape':("Break off now. Turn away at an angle, not in a straight line, and boost. Come back when your shields have recovered.",'Break off at an angle and boost. Let your shields recover.'),
    'no_weapons':("Your weapons are off. Turn them on before you go after anyone.",'Your weapons are still off.'),
    'slow':("You're nearly standing still, so you're easy to hit. Strafe: slide sideways or up and down while you keep aiming.",'Too slow. Keep strafing.'),
    'decoupled':("You're decoupled. That means the ship keeps drifting the old way while you turn. If you're losing them, switch back to coupled.",'Still decoupled. Go coupled if you drift away.'),
    'boost':("Let your boost refill. It's your short burst of extra thrust, so use quick taps and keep some for getting away.",'Save your boost for dodging.'),
    'vector':("Try to match their vector. That means flying the same direction and speed as them, so they stay still in your sights.",'Match their vector: same direction, same speed.'),
    'jousting':("Avoid jousting. That's flying head-on at each other, over and over. Slow down before you pass, and slide to one side.",'Slow down before you pass them, and slide to one side.'),
    'strafe':("Keep strafing. That means sliding sideways or up and down while your nose stays on them. It makes you harder to hit.",'Keep strafing while you aim.'),
    'aim':("Shoot at the pip, not at the ship. The pip is the small marker that shows where to aim at a moving target.",'Aim at the pip, in short bursts.'),
    'range':("If your shots keep missing, get closer. Fire from where you hit them, not from as far as the guns reach.",'Missing? Close the distance.'),
}
URGENT=('nav','no_shields','missile','chaff','no_flares','escape')   # may come soon after another tip, and repeat at a steady pace
REPEAT={'nav':30,'no_shields':30,'missile':40,'chaff':40,'no_flares':40,'escape':60}
# "What does that mean?" after a tip: the basic that explains it.
EXPLAINS={'nav':'nav','no_shields':'shields','chaff':'missiles','missile':'missiles','no_flares':'missiles','no_weapons':'power','slow':'strafe'}
# One lesson after a fight, from the player's own readings. Each is worded differently the next times it fits.
LESSONS={
    'nav':("You were hit while you were in NAV, where your shields are off. Next time, get clear first and switch to NAV after that.",
           "That was NAV again: no shields while they were shooting. Get out of their line of fire before you switch."),
    'flares':("There was a missile warning in that one, and you didn't drop a flare or chaff. Next time, drop one as soon as you hear it.",
              "You still had flares when that missile came. Drop one first, then turn."),
    'shields':("Your shields ran out in that one. Next time, break off when they pass 25 percent and let them recover.",
               "Shields gone again. Leave a little sooner: at 25 percent, turn away and boost.",
               "Your shields hit bottom there. Going away for a moment to recover is not losing."),
    'hull':("You took some hull damage there. Keep sliding sideways while you aim, so fewer shots land.",
            "More hull damage. Change direction every second or two, so they can't predict you.",
            "Your hull took hits there. If you can't shake them, leave earlier."),
    'died':("Next time, pick one enemy, keep moving sideways, and leave as soon as your shields pass 25 percent.",
            "Try it again a little more carefully: stay out of the front of their guns, and break off early."),
    'good':("Good flying. Your shields never dropped below {:.0f} percent in that one.","Well flown. Lowest your shields got was {:.0f} percent."),
}
LESSON_BASICS={'nav':'nav','flares':'missiles','shields':'shields','hull':'strafe','died':'escape'}
GENERAL=('vector','strafe','aim','jousting','range')

# Answers to a question. One idea each, what to do first.
BASICS={
    'vector':"Matching a vector means flying the same direction and speed as your target. Get behind or beside them, then adjust your throttle until the distance stops changing. They'll hang almost still in your sights, and most of your shots will land. Keep a little sideways movement so you're not an easy target yourself.",
    'jousting':"Jousting is when two ships fly head-on at each other, pass, turn around and do it again. You only get a second to shoot, and the bigger guns win. Slow down before you pass, slide to one side, and turn with them so you end up behind or beside them.",
    'strafe':"Strafing means sliding sideways, up or down while your nose stays on the target. Change direction every second or two, because a steady slide is easy to predict. Pair it with small throttle changes so you keep your distance.",
    'decoupled':"In coupled flight the ship goes where you point it, and stops drifting for you. Decoupled, it keeps moving the old way while you turn freely, so you can fly past someone and still shoot at them. Learn coupled first. Decoupled makes it easy to drift too far out or into something.",
    'range':"Fight at the distance where your shots actually land. Too far and they dodge everything, too close and you fly past them. If you keep missing, close in. If you keep overshooting, slow down earlier.",
    'boost':"Boost is a short burst of extra thrust that runs out and refills. Use quick taps to change direction or dodge. Don't hold it to chase, or you'll fly past them. Always keep some back for getting away.",
    'missiles':"When you get a missile warning, drop a flare and turn hard at the same time. Flares, also called decoys, give the missile something else to chase. Chaff, also called noise, makes a cloud that can break its lock. The usual keys are H for flares and J for chaff. Don't drop them all at once, and remember they don't work in NAV.",
    'power':"You can move power between weapons, shields and engines. Before a fight and when you're taking hits, favour shields. When you have a clean shot, favour weapons. When you need to dodge or run, favour engines, because boost refills faster. The usual keys are F5 for weapons, F6 for engines, F7 for shields and F8 to even it out. I can't see how it's split, so check your power display.",
    'shields':"Treat falling shields as a timer. When they get low, stop trading shots, slide away at an angle and let them recover. If only one side is weak, turn a stronger side toward the enemy.",
    'escape':"Leave before your hull is taking the hits. Turn away at an angle, boost, and drop a flare if something is locked on you. Get out of their line of fire before you switch to NAV, the travel mode, because your shields, weapons and flares are off in it.",
    'nav':"NAV is the travel mode and SCM is the fighting mode. In NAV you fly much faster, but your shields, weapons and flares are off. In SCM they all work. The usual way to switch is holding B, and it takes a moment. So in a fight stay in SCM, get out of their line of fire, and only then go to NAV to leave.",
    'aim':"Shoot at the pip, not at the ship. The pip is the small marker near a moving target that shows where to aim so your shots arrive when it does. Get close, match their speed, and fire short bursts while the pip is under your aim. Move smoothly instead of jerking after it.",
    'many':"Pick one and finish it before you turn to the next. Start with the one that is hurting you most, or one you can finish quickly, and leave the big ship for last. Keep moving sideways, and don't sit between them. If your shields drop fast, leave. There's no shame in that.",
    'chased':"Don't fly straight. Keep changing direction: slide sideways, up and down, with quick taps of boost. Then slow down and turn toward them, so they fly past or have to face you. If your shields are low, turn away at an angle and boost instead. Drop a flare if you hear the missile warning.",
    'esp':"ESP is an aiming aid. It softens your controls when your nose is close to the target, so small corrections are easier. It doesn't aim for you. If your aim feels sluggish near a target, try it turned down or off.",
}
OVERVIEW=("Start with four things. One, keep strafing: slide sideways while you aim, so you're hard to hit. Two, match their vector: fly their direction and speed. "
          "Three, shoot at the pip, the small marker that shows where to aim. Four, leave early: when your shields pass 25 percent, turn away at an angle and boost. "
          "Fight one enemy at a time, and practise in Arena Commander, where losing a ship costs nothing. Ask me about any of those.")
LEAD=(r"(?:(?:so|ok|okay|and|but|nexus|hey nexus)[, ]+)*(?:how (?:do|can|should|would) (?:i|you|we)|how (?:close|far)|how to|how does|how do|what(?:'s| is| are| does| do)|when (?:should|do) i|should i|which (?:one|enemy|target|ship) (?:do|should) i|why (?:should|do|would|does|is|are) ?(?:i|you|we)?"
      r"|explain|tell me about|teach me(?: about| how to| to)?|help me(?: with| to)?)\b")
FIGHT=r'\b(?:combat|(?:dog ?)?fight(?:s|ing)?|battle|enemy|enemies)\b'
FOOT=re.compile(r'\b(?:on foot|fps|rifle|pistol|shotgun|sniper|mining|tractor|salvag\w*|bunker)\b')   # aiming and crowds outside a cockpit
THEM=r"(?:him|her|them|it|someone|somebody|an? (?:ship|enemy|fighter|pirate))"
TOPICS=(
    ('chased',r"\b(?:on|off) my (?:tail|six)\b|\b(?:chasing|following|behind) me\b|\bbeing chased\b|\bshake (?:off )?"+THEM+r"(?: off)?$",False),
    ('many',r"\b(?:fight|beat|handle|deal with|take on|survive) (?:against )?(?:two|three|four|several|multiple|many|more than one|a group)\b|\boutnumbered\b|\b(?:shoot|attack|target|fight|kill) first$",False),
    ('aim',r"\baim(?:ing)?(?: better| at (?:a |the )?(?:target|enemy|enemies|ships?|them))?$|\bpips?\b|\blead (?:my |the |a )?(?:shots?|targets?)\b|\b(?:hit|hitting) (?:anything|anyone|them|my target|the target|a moving target)\b|\bi (?:keep|always) miss(?:ing)?(?: them| my shots| everything)?$",False),
    ('vector',r"\b(?:match(?:ing)? (?:(?:a|the|their|his|her|its|an?|my) )?(?:(?:enemy|target|opponent)(?:'?s)? )?(?:vectors?|velocity|speed)|vector matching|velocity matching)\b",False),
    ('jousting',r'\bjoust(?:s|ing)?\b',False),
    ('strafe',r'\bstraf(?:e|ing)\b',False),
    ('decoupled',r'\b(?:de-?coupled|decoupling|coupled)\b',False),
    ('missiles',r'\b(?:dodge|avoid|escape|beat|shake|evade|survive) (?:a |the )?missiles?\b|\b(?:use|using) (?:my |the )?(?:flares?|chaff|countermeasures|decoys?)\b|^.{0,30}\b(?:flares|chaff|countermeasures)$',False),
    ('esp',r'\b(?:esp|enhanced stick precision)\b',False),
    ('escape',r'\b(?:escape|get away|disengage|run away|break off|leave)\b',True),
    ('shields',r'\bshields? (?:are|is|go|goes|get|gets|run|runs) (?:down|low|gone|out)\b',False),
    ('nav',r'\bnav\b',True),
    ('range',r'\b(?:range|distance|how (?:close|far))\b',True),
    ('boost',r'\b(?:boost|afterburner)\b',True),
    ('power',r'\bpower\b',True),
    ('shields',r'\bshields?\b',True),
)
GENERAL_ASK=re.compile(r"(?:give me |any |got any |i need |i want )?(?:some |more )?(?:combat|dog ?fight(?:ing)?|fighting) (?:tips|advice|help|basics|lessons?|coaching)"
                       r"|(?:(?:how (?:do|can) i|teach me(?: how)? to|help me(?: to)?) (?:get better (?:at|in) |win |survive |learn |improve (?:at|in|my) )?(?:a |in |more |at )*(?:combat|dog ?fight(?:s|ing)?|fight(?:s|ing)?)(?: (?:better|skills))?)"
                       r"|why do i (?:keep|always) (?:dying|losing|die|lose)(?: in (?:combat|fights|dogfights|arena commander))?")
# Said in the middle of trouble, with no question word in front.
TROUBLE=re.compile(r"(?:(?:i(?:'ve| have)? got |there(?:'s| is) )?(?:someone|somebody|a ship|an enemy|a pirate|they|they're|he|he's|she|she's)(?:'s| is| are)? (?:on my (?:tail|six)|behind me|chasing me|following me)|i'?m (?:being chased|outnumbered))"
                   r"(?:[,.!]? (?:what (?:do|should) i do|how do i (?:shake|lose) (?:them|him|her|it)(?: off)?|help(?: me)?|any (?:tips|advice)))")
MISSING=re.compile(r"i (?:can't|cannot|can not) (?:hit|aim at) (?:anything|anyone|them|my target|the target)|i (?:keep|always) miss(?:ing)?(?: them| my shots| everything)?")
MEANING=re.compile(r"(?:what (?:does|did) (?:that|this|it) mean|what do you mean(?: by that)?|how (?:do|can) i do that|how|explain(?: that| it)?(?: please)?|what(?:'s| is) that|tell me more|say more)")
NAME=re.compile(r"^(?:(?:hey |ok |okay )?nexus[, ]+)")
SWITCH=re.compile(r"(?:please )?(?:(?:turn|switch) (on|off) (?:the |your |my )?combat (?:coach(?:ing)?|tips)|(?:turn|switch) (?:the |your |my )?combat (?:coach(?:ing)?|tips) (on|off)|combat (?:coach(?:ing)?|tips) (on|off)|(start|stop|enable|disable) (?:the )?combat (?:coach(?:ing)?|tips))")
HELP='/dogfight [topic or ship]. Topics: '+', '.join(BASICS)+'.'


def _phrase(text):
    if not isinstance(text,str) or len(text)>200:return ''
    return ' '.join(text.casefold().replace('\u2019',"'").strip().rstrip('.?!').split())


def switch(text):
    """True for "combat coach on", False for "turn off the combat coach", None for anything else."""
    phrase=NAME.sub('',_phrase(text));match=SWITCH.fullmatch(phrase)
    return None if match is None else next(g for g in match.groups() if g) in ('on','start','enable')


def topic(text):
    """The basic a question is about, 'overview' for a general one, or None. Words with other meanings (range, power,
    boost, shields) need the question to be about fighting."""
    phrase=NAME.sub('',_phrase(text))
    if not phrase:return None
    if TROUBLE.fullmatch(phrase):return 'many' if 'outnumbered' in phrase else 'chased'
    if MISSING.fullmatch(phrase):return 'aim'
    if GENERAL_ASK.fullmatch(phrase):return 'overview'
    if not re.match(LEAD,phrase):return None
    for key,pattern,fighting in TOPICS:
        if re.search(pattern,phrase) and (not fighting or re.search(FIGHT,phrase)) and not (key in ('aim','many') and FOOT.search(phrase)):return key
    return None


def trouble(text):
    """A cry for help in a fight ("someone's on my tail, what do I do?"), which has no question word in front."""
    return TROUBLE.fullmatch(NAME.sub('',_phrase(text))) is not None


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
        self.tracker=Tracker();self.said={};self.times={};self.last=-math.inf;self.since={};self.missile=False;self.missile_at=-math.inf
        self.fight=None;self.ended=None;self.lost=None;self.lesson=None;self.taught={};self.praised=-math.inf;self.topic=None
        self.begin()

    def begin(self):
        """Forget what belongs to one fight."""
        self.general=0;self.low=None;self.nav_hit=False;self.dry=False;self.dries=0
        for key in URGENT:
            if key in self.said:self.said[key]=-math.inf   # a new fight: say it again at once, in the short words

    def held(self,key,on,now):
        """True once a state has lasted HOLD seconds."""
        if not on:self.since.pop(key,None);return False
        return now-self.since.setdefault(key,now)>=HOLD

    def candidates(self,values,fight,now,watched=False):
        from .combat_watch import lit,pct
        shield,hull,speed=pct(values.get('shield_pct')),pct(values.get('hull_pct')),values.get('speed_raw')
        missile=lit(values.get('warning_missile'));recent=now-fight.last_threat<=SETTLED
        if missile and not self.missile:self.missile_at=now
        self.missile=missile
        dry=values.get('boost_critical') is True
        if dry and not self.dry:self.dries+=1
        self.dry=dry;nav=values.get('master_mode')==NAV;in_nav=self.held('nav',nav,now)
        # In NAV everything is off by design, so a switch only counts outside it. A ship without shields or guns also reports "off".
        off=not nav and shield is not None and values.get('power_shield_generators') is False;unshielded=self.held('no_shields',off,now)
        unarmed=self.held('no_weapons',not nav and bool(values.get('weapon_entries_reported')) and values.get('power_weapons') is False,now)
        slow=self.held('slow',_number(speed) and 0<=speed<SLOW,now);drifting=self.held('decoupled',values.get('ifcs_coupled') is False,now)
        if nav:self.nav_hit=self.nav_hit or in_nav and recent
        elif not off and shield is not None:self.low=shield if self.low is None else min(self.low,shield)
        if values.get('qt_state')=='traveling' or values.get('operator_mode')=='turret':return   # already gone, or not the one flying
        if recent and in_nav:yield 'nav'
        if recent and unshielded:yield 'no_shields'
        if not nav and (missile or now-self.missile_at<=6):
            flares,chaff=values.get('decoy_amount'),values.get('noise_amount')
            if flares!=0:yield 'missile'
            elif chaff!=0:
                if chaff is not None:yield 'chaff'
            else:yield 'no_flares'
        if recent and not nav and not off and (shield is not None and shield<=LOW_SHIELD or hull is not None and hull<=50 and fight.start_hull is not None and fight.start_hull-hull>=10):yield 'escape'
        if recent and unarmed:yield 'no_weapons'
        if recent and slow:yield 'slow'
        if dry and (not watched or self.dries>1):yield 'boost'   # the combat watch calls out the first one in a fight
        if recent and drifting:yield 'decoupled'
        if SETTLED<now-fight.last_threat<=OVER and now-fight.started>=OPENING and self.general<PER_FIGHT and not nav and not unarmed:yield from sorted(GENERAL,key=lambda k:self.times.get(k,0))

    def wait(self,key):
        """Seconds before the same tip may come again."""
        return REPEAT.get(key) or (GENERAL_AGAIN if key in GENERAL else AGAIN)*2**(max(1,self.times.get(key,1))-1)

    def update(self,values,now,*,quiet=True,dead=False,watched=False):
        """A tip to say now, or None. quiet: nothing else is being said, so a tip may be used up. dead: the pilot died and is
        not back yet. watched: the combat watch gives its own callouts, so the coach need not say the same."""
        flying=isinstance(values,dict) and not dead and values.get('landed') is not True and values.get('vehicle_type') in (None,'spaceship')
        self.tracker.update(values if flying else {},now);self.tracker.pending.clear()
        fight=self.tracker.current
        if fight is None:
            if self.fight is not None:
                if self.fight.interrupted:self.lost=(self.fight,now)
                else:self.finish(self.fight,now)
                self.fight=None;self.since={}
            if self.lost is not None:   # readings that stop are not a finished fight, unless the pilot died
                if now-self.lost[1]>DEATH:self.lost=None
                elif dead:self.finish(self.lost[0],now,died=True);self.lost=None
            return self.debrief(now,quiet)
        if self.fight is not fight:self.begin()
        self.fight=fight;self.ended=self.lost=None
        for key in self.candidates(values,fight,now,watched):
            if not quiet or now-self.last<(URGENT_GAP if key in URGENT else GAP) or now-self.said.get(key,-math.inf)<self.wait(key):continue
            if key in GENERAL:self.general+=1
            return self.say(key,now)
        return None

    def say(self,key,now):
        text=TIPS[key][key in self.said];self.said[key]=self.last=now;self.times[key]=self.times.get(key,0)+1
        self.topic=(EXPLAINS.get(key,key),now)
        return text

    def explain(self,text,now):
        """The basic behind the last tip for "what does that mean?", or None. Anything else said ends the chance."""
        topic,self.topic=self.topic,None
        if topic is None or not 0<=now-topic[1]<=FOLLOW_UP or not MEANING.fullmatch(NAME.sub('',_phrase(text))):return None
        return BASICS[topic[0]]

    def finish(self,fight,now,died=False):
        self.ended=now;self.lesson=self.after(fight,now,died)

    def after(self,fight,now,died=False):
        """The lesson key that fits how the fight went, from the player's own shields, hull and flares."""
        lost=fight.start_hull is not None and fight.min_hull is not None and fight.start_hull-fight.min_hull>=10
        spared=fight.decoys_last and fight.used(fight.decoys_start,fight.decoys_last)==0 and not fight.used(fight.noise_start,fight.noise_last)
        if self.nav_hit and (lost or died):return 'nav'
        if fight.missiles and spared and (lost or died):return 'flares'
        if self.low is not None and self.low<=10:return 'shields'
        if died:return 'died'
        if lost:return 'hull'
        if fight.ended-fight.started>=LONG and self.low is not None and self.low>=50 and not self.nav_hit and now-self.praised>=PRAISE_AGAIN:return 'good'
        return None

    def debrief(self,now,quiet):
        if self.ended is None or now-self.ended<AFTER[0]:return None
        if now-self.ended>AFTER[1]:self.ended=None;return None
        if not quiet:return None
        self.ended=None;key=self.lesson
        if key is None:return None
        count=self.taught.get(key,0);self.taught[key]=count+1;self.topic=(LESSON_BASICS[key],now) if key in LESSON_BASICS else None
        if key=='good':self.praised=now
        return LESSONS[key][count%len(LESSONS[key])].format(self.low or 0)
