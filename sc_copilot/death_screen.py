"""The death screen (owner request 2026-12-27, in the spirit of other games' "you died" moments): words, sounds and the shuffle.

The headline words are Nexus's own (the quotes under them are in death_quotes.py) and the sounds are computed from tones and noise. No other game's audio,
fonts or artwork is used or fetched. The player can type their own words and add their own sound files to the shuffle.
Which moment it was comes from event_sounds.Watcher ('death' from telemetry, 'ship-lost' from the game log).
"""
import array
import filecmp
import math
import os
import random
import re
import shutil
import wave
from pathlib import Path

from .death_quotes import QUOTES,line
from .event_sounds import MAX_BYTES,TYPES

KEYS=('death','ship-lost')
SHOWN=6.0              # seconds on screen, fades included
QUOTED=9.0             # longer with a quote to read
HIT=2.4                # the game recordings players use build up first: their WASTED sound's big hit, when the word lands
AGAIN=8.0              # a ship and its pilot often go together: within this, one sound, and the death screen wins
LOOKS={'shuffle':'Shuffle both looks','street':'Street: grey wash and a slammed word','ember':'Ember: dark band and slow red letters',
       'classic':'Only WASTED and YOU DIED, taking turns'}
ONLY={'wasted':'street','died':'ember'}     # one of the two, for the preview after choosing its sound
WORDS={
    'street':{'ship-lost':('TOTALLED','HULL GONE','WRITTEN OFF')},
    'ember':{'ship-lost':('SHIP LOST','VESSEL SUNDERED','ADRIFT NO MORE')},
}
# The owner's two (2026-12-31): look -> (words, built-in sound). Every other death, between them, a funny one.
CLASSIC={'street':('WASTED','flash'),'ember':('YOU DIED','bell')}
FUNNY=('SKILL ISSUE','TOTALLY INTENDED','NICE PARKING','GRAVITY WINS','BONK','OOF','RESPAWN TAX DUE','CLAIM IT, CHAMP','TASK FAILED',
       'SPACE 1, YOU 0','THAT LOOKED EXPENSIVE','BLAME THE ELEVATOR','DEFINITELY A 30K','YOU TRIED','UNSCHEDULED NAP','WALK IT OFF',
       'SEE YOU IN MED BAY','FLATLINED')
UNDER={'death':'You died','ship-lost':'You lost your ship'}


def _plain(text):return re.sub(r'[^a-z]','',text.lower())


def is_named(path,word):
    """Their own sound for the WASTED or YOU DIED screen, told by its file name."""
    return _plain(word) in _plain(Path(path).stem)


def own_words(text):
    """The player's words, separated by commas."""
    return tuple(w for w in (' '.join(part.split())[:40] for part in (text or '').split(',')) if w)[:12]


class Bag:
    """Shuffle: everything comes once before anything comes again, and never the same twice in a row."""
    def __init__(self,rng=None):self.rng=rng or random.Random();self.left=[];self.last=None
    def next(self,items):
        items=list(items)
        if not items:return None
        self.left=[i for i in self.left if i in items]
        if not self.left:
            self.left=items[:];self.rng.shuffle(self.left)
        if len(self.left)>1 and self.left[-1]==self.last:self.left.insert(0,self.left.pop())
        elif self.left==[self.last] and len(items)>1:self.left=[i for i in items if i!=self.last];self.rng.shuffle(self.left)
        self.last=self.left.pop();return self.last


class Director:
    """Decides what one death or lost ship looks and sounds like."""
    def __init__(self,rng=None):
        self.rng=rng or random.Random();self.sounds=Bag(self.rng);self.looks=Bag(self.rng);self.quotes=Bag(self.rng);self.kinds=Bag(self.rng);self.funny=Bag(self.rng);self.words={};self.shown=None

    def moment(self,key,now):
        """None: stay as it is. Else True when a new sound is due, False when only the words change (death after its ship)."""
        if self.shown is not None and now-self.shown[1]<AGAIN:
            was=self.shown[0]
            if was=='death' or key==was:return None
            self.shown=(key,now);return False
        self.shown=(key,now);return True

    def quote(self):return line(self.quotes.next(QUOTES))

    def pick(self,key,choice,builtin,files,words=''):
        """(look, big words, sound): sound is a built-in name or the player's file."""
        looks=(choice,) if choice in WORDS else tuple(WORDS)
        mine=own_words(words);files=list(files);death=key=='death' and not mine
        if choice=='classic' or choice in ONLY:
            if choice in ONLY:looks=(ONLY[choice],)
            if key=='death':     # their words don't replace these two: they were asked for by name
                look=self.looks.next(looks);word,signature=CLASSIC[look];named=[f for f in files if is_named(f,word)]
                return look,word,self.sounds.next(named) if named else signature
        files_named=[f for f in files if any(is_named(f,w) for w,_ in CLASSIC.values())]
        if death and self.kinds.next(('classic','funny'))=='classic':
            look=self.looks.next(looks);word,signature=CLASSIC[look]
            named=[f for f in files if is_named(f,word)]     # their own copy of that sound, by its file name
            if named:return look,word,self.sounds.next(named)
            return look,word,signature if builtin or not files else self.sounds.next(files)
        files=[f for f in files if f not in files_named]     # a sound chosen for one of the two plays with that screen only
        signatures={s for _,s in CLASSIC.values()} if death else set()
        made=[name for name,(look,_) in SOUNDS.items() if look in looks and name not in signatures]
        sound=self.sounds.next((made if builtin or not files else [])+files)
        look=SOUNDS[sound][0] if sound in SOUNDS else self.looks.next(looks)
        if death:return look,self.funny.next(FUNNY),sound
        lines=mine or WORDS[look][key]
        return look,self.words.setdefault((key,look),Bag(self.rng)).next(lines),sound


# The player's own files -------------------------------------------------------------------------------------------
class Pool:
    def __init__(self,folder):self.folder=Path(folder)

    def files(self):
        try:return sorted(p for p in self.folder.iterdir() if p.suffix.lower() in TYPES and p.is_file())
        except OSError:return []

    def choose(self,word,source):
        """Make this the one sound of the WASTED or YOU DIED screen, whatever the file is called. A copy: the original can go."""
        source=Path(source);old=[p for p in self.files() if is_named(p,word)]
        target=self.add(source,word.lower(),len(old))
        for path in self.files():
            if path!=target and (path in old or filecmp.cmp(path,target,shallow=False)):path.unlink(missing_ok=True)
        return target

    def add(self,source,name='',replacing=0):
        """Copy one more sound into the shuffle. Raises ValueError with a message for the player, or OSError."""
        source=Path(source)
        if source.suffix.lower() not in TYPES:raise ValueError('Pick a sound file: '+', '.join(t[1:].upper() for t in TYPES)+'.')
        if not source.is_file():raise ValueError('That file is not there any more.')
        size=source.stat().st_size
        if not size:raise ValueError('That file is empty.')
        if size>MAX_BYTES:raise ValueError(f'That file is larger than {MAX_BYTES//1024//1024} MB. Pick a shorter sound.')
        if len(self.files())-replacing>=40:raise ValueError('That is 40 sounds already. Remove them before adding more.')
        name=name or ' '.join(re.sub(r"[^\w .,'()-]+",' ',source.stem).split())[:60].strip(' .') or 'sound'
        self.folder.mkdir(parents=True,exist_ok=True)
        target=self.folder/(name+source.suffix.lower());part=self.folder/'adding.part'
        try:
            with source.open('rb') as read,part.open('wb') as write:shutil.copyfileobj(read,write,1024*1024)
            os.replace(part,target)
        finally:part.unlink(missing_ok=True)
        return target

    def clear(self):
        for path in self.files():path.unlink(missing_ok=True)


# The built-in sounds ----------------------------------------------------------------------------------------------
RATE=22050
VERSION=1              # in the file name: raise it when a sound changes


def _tone(out,at,length,hz,level,decay=0.0,glide=1.0,attack=0.005,partials=((1,1.0),)):
    """Add a tone. glide: the pitch ends at hz*glide. decay: how fast it dies away."""
    start=int(at*RATE);count=min(int(length*RATE),len(out)-start);sin=math.sin;exp=math.exp
    for ratio,strength in partials:
        phase=0.0
        for i in range(count):
            t=i/RATE
            phase+=math.tau*hz*ratio*(1+(glide-1)*i/count)/RATE
            env=min(1.0,t/attack,(length-t)/0.08)*exp(-decay*t)
            out[start+i]+=level*strength*env*sin(phase)


def _noise(out,at,length,level,decay,soft=0.9,seed=1):
    """A burst of low noise: an impact or a rumble."""
    rng=random.Random(seed);start=int(at*RATE);count=min(int(length*RATE),len(out)-start);held=0.0
    for i in range(count):
        t=i/RATE;held=held*soft+(rng.random()*2-1)*(1-soft)
        out[start+i]+=level*held*min(1.0,t/0.003)*math.exp(-decay*t)*3


def _room(out,seconds=0.11,keep=0.38):
    """An echo tail."""
    gap=int(seconds*RATE)
    for delay,part in ((gap,keep),(int(gap*1.7),keep*0.6)):
        for i in range(delay,len(out)):out[i]+=out[i-delay]*part


def slam(out):
    _noise(out,0,1.2,0.9,5);_tone(out,0,1.6,92,0.9,2.2,0.35)
    for hz in (110,130.8,155.6):_tone(out,0.55,3.0,hz,0.16,0.9,0.97,0.02,((1,1.0),(2.005,0.4),(3.01,0.2)))


def tapestop(out):
    for hz in (220,277.2,329.6):_tone(out,0,1.9,hz,0.26,0.4,0.12,0.01,((1,1.0),(2,0.35),(3,0.15)))
    _noise(out,1.75,1.0,0.8,6,0.95,2);_tone(out,1.75,2.0,55,0.8,1.6,0.7)


def flatline(out):
    for at in (0.0,0.28,0.95,1.23):_tone(out,at,0.22,62,0.95,14,0.7);_noise(out,at,0.1,0.25,30)
    _tone(out,1.8,2.2,880,0.22,0.15,1.0,0.02);_tone(out,1.8,2.2,55,0.3,0.6)


def flash(out):
    """A camera crack, then a slow heavy hit that sags: for WASTED."""
    _noise(out,0,0.18,1.0,28,0.25,5);_tone(out,0,0.3,1760,0.3,14,0.5)
    _noise(out,0.12,1.4,0.7,3.5,0.93,6);_tone(out,0.12,2.6,70,1.0,1.3,0.45)
    for hz in (98,116.5,146.8):_tone(out,0.5,3.6,hz,0.18,0.7,0.82,0.05,((1,1.0),(2.01,0.45),(3.02,0.2)))


def bell(out):
    for ratio,level,decay in ((0.5,0.5,0.5),(1.0,0.6,0.8),(1.19,0.35,1.1),(1.5,0.25,1.4),(2.0,0.3,1.7),(2.74,0.18,2.4),(4.07,0.1,3.5)):
        _tone(out,0,4.3,98*ratio,level,decay)
    _noise(out,0,0.3,0.4,18,0.7,3)


def choir(out):
    for hz in (73.4,110,146.8,174.6,220):
        for drift in (0.996,1.004):_tone(out,0,4.4,hz*drift,0.11,0.25,1.0,1.4,((1,1.0),(2,0.3),(3,0.12)))
    _tone(out,1.3,2.8,36.7,0.5,0.7,1.0,0.1)


def abyss(out):
    for at,hz in ((0.0,293.7),(0.55,233.1),(1.1,196),(1.65,146.8)):_tone(out,at,2.4,hz,0.3,1.6,0.995,0.01,((1,1.0),(2.01,0.25),(3,0.1)))
    _tone(out,0,4.2,48,0.55,0.35,0.6,0.8);_noise(out,0,4.0,0.12,0.4,0.985,4)


# name -> (look, how to make it)
SOUNDS={'flash':('street',flash),'slam':('street',slam),'tape stop':('street',tapestop),'flatline':('street',flatline),
        'bell':('ember',bell),'choir':('ember',choir),'abyss':('ember',abyss)}


def samples(name):
    out=[0.0]*int(RATE*4.6);SOUNDS[name][1](out);_room(out)
    peak=max(map(abs,out)) or 1.0;fade=int(RATE*0.3);scale=30000/peak
    for i in range(fade):out[-1-i]*=i/fade
    return array.array('h',(int(v*scale) for v in out))


def made(name,folder):
    """The WAV of a built-in sound, computed the first time it is wanted."""
    path=Path(folder)/f'{name.replace(" ","-")}-{VERSION}.wav'
    if not path.is_file():
        path.parent.mkdir(parents=True,exist_ok=True);part=path.with_suffix('.part')
        try:
            with wave.open(str(part),'wb') as wav:
                wav.setparams((1,2,RATE,0,'NONE',''));wav.writeframes(samples(name).tobytes())
            os.replace(part,path)
        finally:part.unlink(missing_ok=True)
    return path
