"""Radio chatter: short made-up exchanges between other ships, the traffic controller and the crew (owner request 2026-12-22, a Wingman
AI feature as the example; every line here is our own).

It is scenery, so it must never be taken for something real or useful: nobody speaks to the player, no line reports danger, damage, a
clearance or a hangar, and none reads as a question or a command for Nexus (tests hold every line to that). The lines are written out
instead of asked from the local model, which would have to be checked for the same things and would work while the game runs.
Pure: what is said and how often. When it has to be quiet is decided in chatter_qt.py.
"""
import random
import re
from dataclasses import dataclass

EVERY={'rare':(1200,1800),'some':(540,960),'often':(240,420)}      # seconds from one exchange to the next
OFTEN={'rare':'Rarely (about every 25 minutes)','some':'Now and then (about every 12 minutes)','often':'Often (about every 5 minutes)'}
CALM=45                # seconds without speech, warnings or a fight before an exchange may start
GAP=2.0                # seconds between lines; the microphone listens again in between
ECHO=8                 # seconds after a line in which the microphone may still hand over its last words
CALLS=('Kestrel Four','Old Copper','Juniper Two','Marigold','Slow Comet','Tin Whistle','Harbor Nine','Blue Lantern','Second Breakfast','Paper Crane','Long Walk','Dusty Anna')
SHIPS=('Freelancer','Cutter','Aurora','Avenger','Nomad','Mustang','Caterpillar','Prospector')
GOODS=('tea','ceramic tiles','farm tools','bed frames','noodles','paint','seed potatoes','musical instruments')
STRANGERS=('am_puck','bf_emma','am_michael','af_bella','bm_fable','af_nicole','am_fenrir','af_heart','bm_george')     # voices for other ships
PORT,SPACE,SHIP='port','space','ship'      # near a station, on the open channel, or between the crew on board


@dataclass(frozen=True)
class Script:
    where:str
    lines:tuple          # (who, text). control: the traffic controller; one, two: other ships; any, other: crew members; else a crew job


def _s(where,*lines):return Script(where,tuple(tuple(line.split(': ',1)) for line in lines))


SCRIPTS=(
    # Near a station
    _s(PORT,'control: {one}, you are parked across two bays.','one: They looked like one from up here.','control: They usually do.'),
    _s(PORT,'control: {one}, your running lights are still on from yesterday.','one: Copy. That explains the moths.'),
    _s(PORT,'one: This is {one}. Long day today.','control: Every one of them, {one}. Safe travels.'),
    _s(PORT,'control: {one}, slow down near the windows, please. People are eating.','one: Slowing down. Smells good from here.'),
    _s(PORT,'one: This is {one}, outbound with {goods} up to the ceiling.','control: Copy, {one}. That beats last week.'),
    _s(PORT,'control: {one}, you left a crate on the deck.','one: It is empty.','control: It is still a crate, {one}.'),
    _s(PORT,'two: That is the cleanest {ship} I have seen all week.','one: It is the only thing I washed all week.'),
    _s(PORT,'one: The coffee on this station got better.','two: They cleaned the machine.','one: So that was it.'),
    _s(PORT,'control: To the pilot humming on this channel, it is still open.','one: Sorry about that.','control: Nice tune, though.'),
    _s(PORT,'two: {one}, you still owe me lunch.','one: I remember it the other way around.','two: You always do.'),
    _s(PORT,'one: My {ship} came back from the paint shop today. They got the color wrong.','two: I like it.','one: Me too. Annoying.'),
    _s(PORT,'control: {two}, good to have you back. It has been a while.','two: Took the long way around, Control. Worth it.'),
    # Other ships, anywhere
    _s(SPACE,'one: {two}, I have {goods} on board and nobody who wants them.','two: Try the next moon. They take anything.'),
    _s(SPACE,'one: Quiet out here today.','two: I like quiet.','one: Same here. Just wanted to tell somebody.'),
    _s(SPACE,'two: {one}, that is a lot of dust on your {ship}.','one: It is holding the paint on.'),
    _s(SPACE,'one: Three hours of rocks, {two}. Gray ones, mostly.','two: And the others?','one: Darker gray.'),
    _s(SPACE,'one: I finally fixed the squeak in my seat.','two: And now?','one: Now I can hear the other one.'),
    _s(SPACE,'two: {one}, the sunrise is worth a look on your side.','one: Already looking. Not a bad office.'),
    _s(SPACE,'one: First week with the {ship}, {two}. I am keeping it.','two: Everybody says that in the first week.'),
    _s(SPACE,'one: My sister wants to learn to fly.','two: Good for her.','one: She wants to learn in my ship.','two: Ah.'),
    _s(SPACE,'two: This is {two}, signing off. Dinner is getting cold.','one: Enjoy it, {two}. Same time tomorrow.'),
    _s(SPACE,'one: I packed for two days, {two}. That was six days ago.','two: Turn the socks inside out.','one: That was day four.'),
    _s(SPACE,'one: I counted the crates again. Still one too many.','two: Most people have the other problem, {one}.'),
    _s(SPACE,'two: Someone out here is playing old music on the open channel.','one: Leave it. It is a good one.'),
    # On board, with the crew the player made
    _s(SHIP,'any: Somebody finished the good coffee.','other: There was good coffee?'),
    _s(SHIP,'any: I put the spare blankets in the aft locker.','other: Good. I was cold back there last night.'),
    _s(SHIP,'any: Your turn to do the dishes.','other: I did them yesterday.','any: You rinsed one cup.'),
    _s(SHIP,'any: I found your other glove.','other: Finally. Where was it?','any: On your hand, most of last week.'),
    _s(SHIP,'any: Nice and calm today.','other: I will take it.'),
    _s(SHIP,'any: Cards later?','other: Only if we play for snacks again.','any: You still owe me eleven.'),
    _s(SHIP,'engineer: That rattle behind the galley is gone.','any: And the cause?','engineer: A spoon.'),
    _s(SHIP,'engineer: Whoever borrowed my small wrench, it goes in the red box.','any: It is in the red box.','engineer: The other red box.'),
    _s(SHIP,'gunner: I cleaned the turret glass. You can see your face in it.','any: That could go either way.','gunner: For some of us.'),
    _s(SHIP,'navigator: There is a comet on the old charts that nobody ever named.','any: Name it, then.','navigator: I have a list. It is a long list.'),
    _s(SHIP,'quartermaster: We are two cups short.','any: One is in my bunk.','quartermaster: Then we are one cup short and I know whose fault it is.'),
    _s(SHIP,'medic: Somebody ate all the vitamins shaped like stars.','any: They taste better than the round ones.','medic: They are the same ones.'),
    _s(SHIP,'first officer: I wrote a chore list and hung it in the galley.','any: I saw it. Lovely handwriting.','first officer: That is not what it is for.'),
    _s(SHIP,'science officer: The moss sample moved a little overnight.','any: Moved?','science officer: Grew. I meant grew.'),
)


def spoken(text):return ' '.join(re.sub(r"[^a-z0-9' ]+",' ',str(text).casefold().replace('\u2019',"'")).split())


def cast(script,crew,computer,rng):
    """{who: (name, voice)} for a script, or None when somebody it needs is not on duty. crew: crew_members.Member, in order; no two parts
    share a voice, and nobody sounds like the ship computer."""
    from .kokoro_voice import VOICES
    need=list(dict.fromkeys(who for who,_ in script.lines));on=[m for m in crew if m.enabled];parts={};used={computer}
    for who in sorted(need,key=lambda w:w in ('any','other')):          # named jobs first, so "any" is somebody else
        if who in ('one','two'):continue
        fits=[m for m in on if (m.control if who=='control' else not m.control and (who in ('any','other') or m.job==who)) and m.voice not in used]
        if not fits:return None
        member=rng.choice(fits);parts[who]=(member.name,member.voice);used.add(member.voice)
    names=[c for c in CALLS if spoken(c) not in {spoken(m.name) for m in on}]
    strangers=[v for v in STRANGERS if v in VOICES and v not in used|{m.voice for m in on}] or [v for v in STRANGERS if v not in used]
    for name,voice,who in zip(rng.sample(names,2),rng.sample(strangers,min(2,len(strangers))),('one','two')):parts[who]=(name,voice)
    named=[who for who in ('one','two') if any('{'+who+'}' in text for _,text in script.lines)]
    return parts if all(who in parts for who in need+named) else None      # a big crew can leave too few voices for two strangers


class Exchanges:
    """Picks the next exchange. Nothing comes back until everything else that fits has been heard."""
    def __init__(self,rng=None):self.rng=rng or random.Random();self.heard=[]

    def wait(self,often):return self.rng.uniform(*EVERY.get(often,EVERY['some']))

    def next(self,crew,computer,*,port=False,avoid=()):
        """[(name, voice, text)], or [] when nothing fits. port: near a station. avoid: names not to use, such as the player's callsign."""
        ready=[]
        for i,script in enumerate(SCRIPTS):
            if script.where==PORT and not port:continue
            parts=cast(script,crew,computer,self.rng)
            if parts is not None:ready.append((i,parts))
        if not ready:return []
        places=sorted({SCRIPTS[i].where for i,_ in ready})
        fresh=[r for r in ready if r[0] not in self.heard] or ready
        where=self.rng.choice([p for p in places if any(SCRIPTS[i].where==p for i,_ in fresh)])
        index,parts=min((r for r in fresh if SCRIPTS[r[0]].where==where),key=lambda r:(self.heard.index(r[0]) if r[0] in self.heard else -1,self.rng.random()))
        if index in self.heard:self.heard.remove(index)
        self.heard.append(index)
        taken={spoken(a) for a in avoid if a}
        others=[who for who in ('one','two') if who in parts];used=[parts[who][0] for who in others]
        spare=[c for c in CALLS if spoken(c) not in taken and c not in used]
        for who in others:
            if spoken(parts[who][0]) in taken:parts[who]=(spare.pop(),parts[who][1])
        words={**{who:parts[who][0] for who in others},'ship':self.rng.choice(SHIPS),'goods':self.rng.choice(GOODS)}
        return [(*parts[who],text.format(**words)) for who,text in SCRIPTS[index].lines]


def echo(text,line):
    """The microphone heard (part of) this line, not the player: nearly all its words are in the line."""
    said=spoken(text).split();known=set(spoken(line).split())
    return len(said)>=2 and sum(w in known for w in said)>=0.75*len(said)


CHATTER=r"(?:(?:the |that |your )?(?:radio|comms?|background|crew) (?:chatter|talk))"
SWITCH=re.compile(r"(?:please )?(?:(?:turn |switch )?(?:"+CHATTER+r" (?P<a>on|off)|(?P<b>on|off) "+CHATTER+r")|(?P<c>start|stop|mute|enable|disable) "+CHATTER+r"|(?P<d>no more|less|more) "+CHATTER+r")(?: please)?")


def switch(text):
    """'on', 'off', 'less' or 'more' for "radio chatter off" and the like, else None."""
    if not isinstance(text,str) or len(text)>120:return None
    m=SWITCH.fullmatch(re.sub(r"^(?:hey |ok |okay )?nexus ",'',spoken(text)))
    if m is None:return None
    word=next(g for g in m.groups() if g)
    return {'on':'on','start':'on','enable':'on','less':'less','more':'more'}.get(word,'off')
