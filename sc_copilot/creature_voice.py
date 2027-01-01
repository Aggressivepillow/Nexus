"""The sound of Splicer, the one male voice: a deep, rasping, layered creature voice made from an ordinary Kokoro voice.

Owner request 2027-01-01: one male voice as close as possible to Abathur from Heroes of the Storm. It is an original voice: stock Kokoro
voices and the arithmetic below. Pitch, pace and the balance of low and high sound were set by measuring clips the owner sent. No recording of the game or its actor is used in it, shipped with it or given to a model.

``apply`` lowers pitch and throat size together (the voice is made faster, then played slower), then adds a rasp that beats at half the
voice's own pitch, a quieter copy a few notes lower and a short wet throat echo. Pure numpy, per sentence, no state.
"""
from dataclasses import dataclass,replace


@dataclass(frozen=True)
class Creature:
    drop:float=0.87      # size: pitch and resonances together; 1 is the plain voice
    rasp:float=0.6       # depth of the half-pitch roughness, 0 to 1
    under:float=0.75     # level of the lower copy
    under_drop:float=0.7
    breath:float=0.10    # noise that follows the voice
    air:float=0.0        # hissing breath above 4 kHz that follows the voice
    treble:float=0.0     # dB above about 3.8 kHz
    chest:float=3.5      # dB around 100 Hz
    wet:float=0.35       # throat echo
    drive:float=1.8
    pitch:float=0.9      # the three below steer Kokoro itself, on top of the mood
    range:float=0.7
    pace:float=0.9


SPLICER=Creature(drop=0.8,pitch=0.86,pace=0.8,range=0.9,rasp=0.55,under=0.35,under_drop=0.75,breath=0.2,air=0.4,treble=9,chest=5,wet=0.2)
PLAIN_WARNING=0.15       # share of the effect in alert and urgent lines, so the words stay clear
MIN_HZ,MAX_HZ=45,260
PEAK=0.95


def delivery(mood,c):
    """The mood said the creature's way: lower, flatter and slower, without another voice's phrasing."""
    return replace(mood,pitch=mood.pitch*c.pitch,range=mood.range*c.range,pace=mood.pace*c.pace/c.drop,lean=())


def in_mood(c,mood):
    """(creature, share) for a mood: a warning is nearer to the plain voice, and not slowed, so every word is understood."""
    if mood not in ('alert','urgent'):return c,1.0
    return replace(c,drop=max(c.drop,0.94),pitch=max(c.pitch,0.9),range=1.0,pace=1.0),PLAIN_WARNING


def resample(x,step):
    """Play x at `step` times its speed (below 1: slower and lower)."""
    import numpy as np
    count=int(len(x)/step)
    return np.interp(np.arange(count)*step,np.arange(len(x)),x) if count else x[:0]


def stretch(x,length,rate,window=0.04):
    """x at another length with the same pitch: overlapping windows, each moved to where it fits the last one best."""
    import numpy as np
    size=int(rate*window)//2*2;hop=size//2;seek=int(rate*0.012)
    if len(x)<size+2*seek or length<size:return np.interp(np.linspace(0,max(0,len(x)-1),length),np.arange(len(x)),x) if len(x) else np.zeros(length)
    out=np.zeros(length+size);weight=np.hanning(size+1)[:size];ratio=(len(x)-size)/max(1,length-size);last=0
    for start in range(0,length,hop):
        want=min(len(x)-size,int(start*ratio));at=want
        if start:
            follow=x[min(last+hop,len(x)-size):][:size]
            low=max(0,want-seek);area=x[low:min(len(x),want+seek+size)]
            if len(area)>size:at=low+int(np.argmax(np.correlate(area,follow,'valid')))
        out[start:start+size]+=x[at:at+size]*weight;last=at
    return out[:length]


def pitch_track(x,rate,hop):
    """Pitch in Hz per hop, 0 where there is no clear voice."""
    import numpy as np
    small=rate//8000 or 1;y=x[:len(x)//small*small].reshape(-1,small).mean(axis=1);r=rate/small
    size=int(r*0.045);step=max(1,round(hop/small));lo,hi=int(r/MAX_HZ),int(r/MIN_HZ);out=[]
    loud=np.sqrt(np.mean(y**2)) if len(y) else 0
    for start in range(0,len(y),step):
        part=y[start:start+size]
        if len(part)<size or np.sqrt(np.mean(part**2))<0.25*loud:out.append(0.0);continue
        part=(part-part.mean())*np.hanning(size);spectrum=np.fft.rfft(part,2*size);fit=np.fft.irfft(np.abs(spectrum)**2)[:hi+1]
        best=lo+int(np.argmax(fit[lo:hi]));out.append(r/best if fit[best]>0.35*fit[0] else 0.0)
    return np.array(out)


def envelope(x,rate,seconds=0.012):
    import numpy as np
    n=max(1,int(rate*seconds));total=np.cumsum(np.concatenate((np.zeros(n),np.abs(x),np.zeros(n))))
    return (total[2*n-n//2:][:len(x)]-total[n-n//2:][:len(x)])/n


def apply(samples,c=SPLICER,rate=24000,share=1.0,seed=0):
    """float32 mono in and out; the result is 1/drop times as long. share: how much of the rasp, layer and echo to add."""
    import numpy as np
    x=np.asarray(samples,dtype=np.float32)
    if not len(x) or not x.any():return x
    peak=float(np.abs(x).max());y=resample(x.astype(np.float64),c.drop);n=len(y);t=np.arange(n)
    hop=rate//100;track=pitch_track(y,rate,hop);voiced=track>0
    low=np.zeros(n);gate=np.zeros(n)
    if voiced.any():
        spots=np.arange(len(track))*hop
        hz=np.interp(t,spots[voiced],track[voiced]);gate=np.convolve(np.interp(t,spots,voiced.astype(float)),np.ones(hop)/hop,'same')
        phase=np.pi*np.cumsum(hz)/rate      # half the pitch: every second beat of the voice is weaker, which is what a growl is
        low=0.5-0.5*np.cos(phase+0.6*np.sin(2*np.pi*7.3*t/rate))
    rough=y*(1-share*c.rasp*gate*low)
    if c.under:rough=rough+share*c.under*stretch(resample(y,c.under_drop),n,rate)
    rng=np.random.default_rng(seed);f=np.maximum(np.fft.rfftfreq(n,1/rate),1);follow=envelope(y,rate)*(0.4+0.6*low)
    def noise(shape):
        out=np.fft.irfft(np.fft.rfft(rng.standard_normal(n))*shape,n);return out/max(float(np.std(out)),1e-9)
    rough=rough+share*c.breath*noise(np.exp(-0.5*(np.log2(f/1700)/0.7)**2))*follow
    wet=np.zeros(n)
    for ms,gain in ((13,0.6),(23,-0.45),(37,0.35),(59,0.22)):
        d=int(rate*ms/1000)
        if d<n:wet[d:]+=gain*rough[:n-d]
    rough=rough+share*c.wet*wet
    top=max(float(np.abs(rough).max()),1e-9);drive=1+(c.drive-1)*share
    rough=np.tanh(drive*rough/top)/np.tanh(drive)
    shelf=1/(1+(3800/f)**4);chest=np.exp(-0.5*(np.log2(f/100)/0.7)**2)
    rough=np.fft.irfft(np.fft.rfft(rough)*10**(share*(c.treble*shelf+c.chest*chest)/20)/np.sqrt(1+(50/f)**4),n)
    if c.air:rough=rough+share*c.air*noise(1/np.sqrt((1+(4200/f)**6)*(1+(f/11000)**6)))*follow      # after the drive, so it stays a hiss
    return (rough*min(PEAK,peak)/max(float(np.abs(rough).max()),1e-9)).astype(np.float32)
