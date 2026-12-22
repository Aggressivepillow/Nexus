"""How Nexus sounds when she says something: calm for answers, urgent for "get out of there".

Every mood uses the player's chosen voice. Only the delivery changes: pitch, melody, pace, vocal effort and loudness
(``kokoro_mood`` steers the first three inside Kokoro). Moods are chosen by the caller that knows how serious a line is,
never by the model's text, so a reply cannot make itself sound like an alarm.
"""
from dataclasses import dataclass

@dataclass(frozen=True)
class Mood:
    pitch:float=1.0      # pitch factor
    range:float=1.0      # melody: above 1 moves further from the average pitch, below 1 is flatter
    floor:float=0.0      # lowest pitch as a share of the average, so an alarm does not sink at the end of a sentence
    energy:float=0.0     # vocal effort
    pace:float=1.0       # multiplies the player's speech speed
    lean:tuple=()        # (stock voice, share): borrow part of that voice's phrasing, not its sound
    bright:float=0.0     # dB above about 1.5 kHz: a raised voice carries more there
    loud:float=0.0       # dB, with a soft limit

MOODS={'neutral':Mood(),
       'calm':Mood(pitch=0.98,range=1.15,floor=0.6,energy=0.0,pace=0.97,lean=('af_heart',0.35)),
       'light':Mood(pitch=1.07,range=1.4,floor=0.6,energy=0.3,pace=1.03,lean=('af_heart',0.6),bright=1.0),
       'alert':Mood(pitch=1.14,range=1.25,floor=0.72,energy=0.6,pace=1.08,lean=('af_heart',0.4),bright=2.0,loud=1.5),
       'urgent':Mood(pitch=1.32,range=1.3,floor=0.78,energy=1.0,pace=1.16,lean=('af_bella',0.5),bright=4.0,loud=3.5)}
PEAK=0.95
# Mood -> (shortest pause at a comma, silence before the next sentence), seconds. Owner report 2026-12-22: replies sounded like one run-on
# sentence, because Kokoro may give a comma no time and each sentence loses its silence when it is rendered on its own. Warnings do not wait.
PAUSES={'neutral':(0.3,0.3),'calm':(0.3,0.3),'light':(0.25,0.25),'alert':(0.1,0.1),'urgent':(0.0,0.0)}
EXPRESSION={'full':('Full: warnings sound urgent',1.0),'half':('Gentle: half as strong',0.5),'off':('Off: one even tone',0.0)}
DEFAULT_EXPRESSION='full'
# Lines worth having ready before they are needed: rendered while Nexus is quiet, so they start without a wait.
READY=(('Pull up! Pull up!','urgent'),('Collision warning!','urgent'),('Shields down!','urgent'),('Break off.','urgent'),
       ('Missile warning.','urgent'),('Get out of there.','urgent'),*((f'Hull {n} percent.','urgent') for n in range(25,-1,-1)))

def tone(mood,strength=1.0):
    """The mood's settings, moved part of the way from neutral (strength 0 to 1)."""
    m=MOODS.get(mood)
    if m is None:raise ValueError('Unknown voice mood.')
    k=max(0.0,min(1.0,float(strength)));mix=lambda name,base:base+(getattr(m,name)-base)*k
    return Mood(mix('pitch',1.0),mix('range',1.0),m.floor*k,m.energy*k,mix('pace',1.0),(m.lean[0],m.lean[1]*k) if m.lean and k else (),m.bright*k,m.loud*k)

def mood_for_warning(text):
    """Flight callouts that end with "!" need action now; the others are a heads-up."""
    return 'urgent' if str(text).rstrip().endswith('!') else 'alert'

def words(text,mood,strength=1.0):
    """An urgent line is said as an exclamation; Kokoro phrases "!" and "." differently. The words stay the same."""
    if mood!='urgent' or not strength:return text
    text=str(text).rstrip()
    return text[:-1]+'!' if text.endswith('.') and not text.endswith('..') else text

def finish(samples,m,rate=24000):
    """Brightness and loudness of a Mood. float32 mono in and out, same length."""
    import numpy as np
    x=np.asarray(samples,dtype=np.float32)
    if not len(x) or not (m.bright or m.loud):return x
    y=x.astype(np.float64)
    if m.bright:
        f=np.fft.rfftfreq(len(y),1/rate);f[0]=1e-3
        shelf=1/(1+(1500/f)**2)*1/(1+(f/9000)**4)      # up from 1.5 kHz, back to normal in the hiss above 9 kHz
        y=np.fft.irfft(np.fft.rfft(y)*(1+(10**(m.bright/20)-1)*shelf),len(y))
    y*=10**(m.loud/20)
    knee=0.6;over=np.abs(y)>knee                       # below the knee nothing changes; above it peaks bend instead of clipping
    y[over]=np.sign(y[over])*(knee+(PEAK-knee)*np.tanh((np.abs(y[over])-knee)/(PEAK-knee)))
    return y.astype(np.float32)
