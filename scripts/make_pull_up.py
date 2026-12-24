"""Make the "pull up" and "altitude" warnings and put them into voice_clips.zip (developer tool; never runs on the player's PC).

Kokoro's stock Bella voice (Apache-2.0, synthetic) as it comes: no filter and no pitch change, which the owner heard as
"pixelated" (2026-12-23). Only the silence around each word, and the breath after the P of "up", are cut. The words are made
one at a time, with a pause between them: the owner asked for a crisp "Pull ... Up" and picked this from samples.

    python scripts/make_pull_up.py --kokoro FOLDER_WITH_THE_KOKORO_FILES
"""
import argparse
import hashlib
import io
import json
import sys
import wave
import zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from sc_copilot.kokoro_voice import KokoroEngine
from sc_copilot.voice_clips import ALTITUDE,INDEX,PACK,RATE

VOICE='af_bella'
APART,AGAIN=0.2,0.45          # seconds between "Pull" and "Up", and before a call is said again
FRAME=RATE//100

def cut(x,stop=False):
    """One word without the silence around it. stop: it ends on a P, so it ends just after the lips let go."""
    import numpy as np
    level=np.array([np.sqrt(np.mean(x[i:i+FRAME]**2)) for i in range(0,len(x),FRAME)]);top=level.max();peak=int(level.argmax())
    start=max(0,int(np.argmax(level>top*0.03))-1)
    if stop:
        end=next((i for i in range(peak+1,len(level)) if level[i]<top*0.09),len(level))
        burst=next((i for i in range(end,min(end+14,len(level)-1)) if level[i+1]>level[i]*2 and level[i+1]>top*0.03),None)
        end=burst+5 if burst is not None else end+3
    else:end=max(i for i in range(peak,len(level)) if level[i]>top*0.03)+3
    word=x[start*FRAME:end*FRAME].copy();head=min(len(word),FRAME);tail=min(len(word),3*FRAME)
    word[:head]*=np.linspace(0,1,head);word[-tail:]*=np.linspace(1,0,tail)
    return word

def main():
    import numpy as np
    p=argparse.ArgumentParser();p.add_argument('--kokoro',required=True);a=p.parse_args()
    engine=KokoroEngine(a.kokoro,VOICE);quiet=lambda s:np.zeros(int(RATE*s),np.float32)
    pull,up,high=(cut(engine.synth(word,1.0,VOICE),word=='Up.') for word in ('Pull.','Up.','Altitude.'))
    once=np.concatenate([pull,quiet(APART),up])
    lines={'Pull up!':once,'Pull up! Pull up!':np.concatenate([once,quiet(AGAIN),once]),ALTITUDE:np.concatenate([high,quiet(AGAIN),high])}
    def wav(samples):
        data=io.BytesIO()
        with wave.open(data,'wb') as w:
            w.setnchannels(1);w.setsampwidth(2);w.setframerate(RATE);w.writeframes((samples*(0.9/float(np.abs(samples).max()))*32767).astype('<i2').tobytes())
        return data.getvalue()
    with zipfile.ZipFile(PACK) as z:
        index=json.loads(z.read(INDEX));files={n:z.read(n) for n in index.values()}
    for text,samples in lines.items():
        name=index.setdefault(text,hashlib.sha256(text.encode()).hexdigest()[:16]+'.wav');files[name]=wav(samples)
    with zipfile.ZipFile(PACK,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr(INDEX,json.dumps(index,sort_keys=True))
        for n in sorted(files):z.writestr(n,files[n])

if __name__=='__main__':main()
