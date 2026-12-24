"""Radio chatter: short made-up exchanges between other pilots (owner request 2026-12-22, a Wingman AI feature as the example; every
line here is our own).

It is scenery, so it must never be taken for something real or useful: nobody speaks to the player, no line reports danger, damage, a
clearance or a hangar, and none reads as a question or a command for Nexus (tests hold every line to that). Since 2026-12-23 (owner:
"it needs to make more sense") every exchange is two other pilots using radio calls, opens by saying who is calling whom, stands on its
own, and says nothing that could be about the player's ship or surroundings. The lines are written out instead of asked from the local
model. Pure: what is said and how often. When it has to be quiet is decided in chatter_qt.py.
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
PILOTS=2


@dataclass(frozen=True)
class Script:
    lines:tuple          # (who, text): one and two, the two pilots


def _s(first,answer,last):
    return Script((('one','{two}, this is {one}. '+first+' Over.'),('two','{one}, {two}. '+answer+' Over.'),('one',last+' {one} out.')))


SCRIPTS=(
    _s('Still owe you lunch. I have not forgotten.','I had. Thanks for the reminder.','Me and my big radio.'),
    _s('I am hauling {goods} again.','That is the third load this month.','Somebody out there really loves them.'),
    _s('I finally fixed the squeak in my seat.','So you can relax now.','No. Now I can hear the other one.'),
    _s('I packed for two days. That was six days ago.','Turn your socks inside out.','That was day four.'),
    _s('My sister wants to learn to fly.','Good for her.','She wants to learn in my {ship}.'),
    _s('The paint shop gave my {ship} the wrong color.','Send it back.','I would, but I like it. That is the annoying part.'),
    _s('First week with my new {ship}. I am keeping it.','Everybody says that in the first week.','Then ask me in the second.'),
    _s('I counted my crates and there is one too many.','Most people have the other problem.','Most people did not pack my crates.'),
    _s('I tried the noodle place you told me about.','And what did you think?','I went back twice. The same day.'),
    _s('I have taught myself to cook on my {ship}.','What can you make?','Toast. I am very proud of the toast.'),
    _s('My mother says I never call.','You are on the radio all day.','That is what I told her. It made it worse.'),
    _s('I named the plant in my cabin after you.','I am touched. How is it doing?','It mostly sits there. So, just like you.'),
    _s('Cards again when we both get some leave.','You still owe me from last time.','Then I should be easy to beat.'),
    _s('I found my lucky glove.','Where was it?','On my hand. I looked for an hour.'),
)


def spoken(text):return ' '.join(re.sub(r"[^a-z0-9' ]+",' ',str(text).casefold().replace('\u2019',"'")).split())


class Exchanges:
    """Picks the next exchange. Nothing comes back until everything else has been heard."""
    def __init__(self,rng=None):self.rng=rng or random.Random();self.heard=[]

    def wait(self,often):return self.rng.uniform(*EVERY.get(often,EVERY['some']))

    def next(self,crew,computer,*,avoid=()):
        """[(name, voice, text)], or [] when two other voices can't be found. crew: crew_members.Member; a pilot never sounds like one
        of them or like the ship computer unless the crew is so big that nothing else is left. avoid: names not to use, such as the
        player's callsign."""
        from .kokoro_voice import VOICES
        on=[m for m in crew if m.enabled]
        voices=[v for v in STRANGERS if v in VOICES and v not in {computer,*(m.voice for m in on)}]
        if len(voices)<PILOTS:voices=[v for v in STRANGERS if v in VOICES and v!=computer]
        taken={spoken(a) for a in (*avoid,*(m.name for m in on)) if a}
        names=[c for c in CALLS if spoken(c) not in taken]
        fresh=[i for i in range(len(SCRIPTS)) if i not in self.heard]
        index=self.rng.choice(fresh) if fresh else self.heard[0]
        if index in self.heard:self.heard.remove(index)
        self.heard.append(index)
        parts=dict(zip(('one','two'),zip(self.rng.sample(names,PILOTS),self.rng.sample(voices,PILOTS))))
        words={'one':parts['one'][0],'two':parts['two'][0],'ship':self.rng.choice(SHIPS),'goods':self.rng.choice(GOODS)}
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
