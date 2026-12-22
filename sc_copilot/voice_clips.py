"""Warnings and jokes recorded ahead of time in an acted voice, so they play at once and sound meant.

The recordings in ``voice_clips.zip`` were made by ``scripts/record_voice_clips.py`` with Qwen3-TTS (Apache-2.0) from a
synthetic voice that was designed from a text description; no real person's voice is in it. Nexus only plays files.
A reply uses the recordings only when every sentence of it has one, so the voice never changes half way through.
"""
import io
import json
import re
import wave
import zipfile
from functools import lru_cache
from pathlib import Path

PACK=Path(__file__).with_name('voice_clips.zip')
INDEX='index.json'
RATE=24000
MAX_CLIP=RATE*2*20                      # bytes: no recording is near 20 seconds
HULL_HIGHEST,SHIELD_HIGHEST=75,50       # the highest percentages combat_watch calls out

def lines():
    """{sentence as the speaker receives it: 'urgent' or 'light'} for everything that should have a recording."""
    from .banter import INTROS,JOKES
    from .combat_watch import LIGHTS,Life
    from .speech_stream import SentenceStream
    urgent=[f'Hull {n} percent. Get out of there.' for n in range(HULL_HIGHEST+1)]
    urgent+=[f'Shields {n} percent. Put more power into shields.' for n in range(SHIELD_HIGHEST+1)]
    urgent+=['Shields down! Break off.',*LIGHTS.values(),'Out of flares.','Out of chaff.','Boost is spent. More power to engines brings it back faster.',
             'Shields are holding. You can put more power into weapons.','Missile warning. Countermeasure counts unknown.',
             'Pull up! Pull up!','Pull up!','Collision warning!','Proximity warning. Something is close.','Check gear.',*Life.DOWNED,*Life.DEAD,*Life.BACK]
    result={}
    for kind,texts in (('urgent',urgent),('light',[*INTROS.values(),*JOKES])):
        for text in texts:
            stream=SentenceStream('high')
            for piece in stream.feed(text)+stream.finish():result.setdefault(piece,kind)
    return result

@lru_cache(maxsize=4)
def _index(path):
    try:
        with zipfile.ZipFile(path) as z:index=json.loads(z.read(INDEX))
        return {str(k):str(v) for k,v in index.items()}
    except (OSError,KeyError,ValueError,zipfile.BadZipFile,AttributeError):return {}

def plan(sentences,path=PACK):
    """The sentences to play from recordings, or None when this reply should be spoken live instead."""
    have=_index(str(path));sentences=list(sentences)
    if not sentences or not have:return None
    if all(s in have for s in sentences):return sentences
    # The missile warning ends with live counts. In a fight the short warning matters more; the counts stay on screen.
    if sentences[0]=='Missile warning.' and sentences[0] in have and all(re.search(r'\d.* reported\.$',s) for s in sentences[1:]):return sentences[:1]
    return None

def load(sentence,path=PACK):
    """float32 mono samples at 24 kHz, or None when there is no usable recording."""
    name=_index(str(path)).get(sentence)
    if name is None:return None
    import numpy as np
    try:
        with zipfile.ZipFile(path) as z:
            if z.getinfo(name).file_size>MAX_CLIP+1024:return None
            with wave.open(io.BytesIO(z.read(name))) as w:
                if (w.getframerate(),w.getnchannels(),w.getsampwidth())!=(RATE,1,2):return None
                data=w.readframes(w.getnframes())
    except (OSError,KeyError,EOFError,wave.Error,zipfile.BadZipFile):return None
    return np.frombuffer(data,dtype='<i2').astype(np.float32)/32767
