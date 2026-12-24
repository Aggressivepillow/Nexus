"""Make the cockpit "pull up" warning and put it into voice_clips.zip (developer tool; never runs on the player's PC).

Nexus's own Kokoro blend (Apache-2.0, synthetic) with a flat, clipped delivery, then narrow-band like a headset warning
channel. The owner picked this voice and asked for a crisp "Pull ... Up" with nothing after the P (2026-12-23), so the two
words are made separately and cut clean. No recording of an aircraft and no real person's voice is used.

    python scripts/make_pull_up.py --kokoro FOLDER_WITH_THE_KOKORO_FILES [--out DIR_FOR_A_SAMPLE]
"""
import argparse
import io
import json
import sys
import wave
import zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from sc_copilot import voice_mood
from sc_copilot.kokoro_voice import KokoroEngine
from sc_copilot.voice_clips import INDEX,PACK,RATE
from sc_copilot.voice_fx import _filter

VOICE,SPEED='nexus_signature',1.05
APART,AGAIN=0.2,0.4           # seconds between "Pull" and "Up", and before they are said again
FRAME=RATE//100

def crisp(x):
    """One word with nothing around it: from its first loud sound to the end of its last. For a stop such as the P of "up"
    that is 40 ms of a softened release; the breath after it, and the stray click Kokoro can add, are cut off."""
    import numpy as np
    level=np.array([np.sqrt(np.mean(x[i:i+FRAME]**2)) for i in range(0,len(x),FRAME)]);top=level.max()
    start=int(np.argmax(level>top*0.1))
    end=next((i for i in range(start+5,len(level)) if level[i]<top*0.02),len(level))      # the vowel is over: silence or a closure
    burst=next((i for i in range(end,min(end+8,len(level))) if level[i]>top*0.06),None)   # a P lets go just after its closure
    soft=None
    if burst is not None and burst-end<=3:soft,end=burst,burst+4
    word=x[max(0,start-1)*FRAME:end*FRAME].copy();fade=min(len(word),FRAME)
    if soft is not None:word[(soft-max(0,start-1))*FRAME:]*=0.45      # the release is heard, not a puff
    word[-fade:]*=np.linspace(1,0,fade)
    return word

def intercom(x):
    import numpy as np
    y=_filter(x.astype(float),RATE,dict(low=350,high=3600,order=3,presence=5.0));y/=np.abs(y).max()
    y=np.tanh(2.2*y)/np.tanh(2.2)                  # level without lifting the quiet ends of the word
    return (y*0.85).astype(np.float32)

def main():
    import numpy as np
    p=argparse.ArgumentParser();p.add_argument('--kokoro',required=True);p.add_argument('--out');a=p.parse_args()
    voice_mood.MOODS['cockpit']=voice_mood.Mood(pitch=1.04,range=0.45,floor=0.9,energy=0.9,bright=3.0)
    voice_mood.PAUSES['cockpit']=(0.0,0.0)
    engine=KokoroEngine(a.kokoro,VOICE);quiet=lambda s:np.zeros(int(RATE*s),np.float32)
    pull,up=(intercom(crisp(engine.synth(word,SPEED,VOICE,mood='cockpit'))) for word in ('Pull.','Up.'))
    once=np.concatenate([pull,quiet(APART),up])
    lines={'Pull up!':once,'Pull up! Pull up!':np.concatenate([once,quiet(AGAIN),once])}
    def wav(samples):
        data=io.BytesIO()
        with wave.open(data,'wb') as w:
            w.setnchannels(1);w.setsampwidth(2);w.setframerate(RATE);w.writeframes((samples*32767).astype('<i2').tobytes())
        return data.getvalue()
    if a.out:
        Path(a.out,'pull-up.wav').write_bytes(wav(lines['Pull up! Pull up!']));return
    with zipfile.ZipFile(PACK) as z:
        index=json.loads(z.read(INDEX));files={n:z.read(n) for n in index.values()}
    for text,samples in lines.items():files[index[text]]=wav(samples)
    with zipfile.ZipFile(PACK,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr(INDEX,json.dumps(index,sort_keys=True))
        for n in sorted(files):z.writestr(n,files[n])

if __name__=='__main__':main()
