"""Timings for one hands-free voice exchange, so delay can be measured instead of guessed.

Only durations are kept (in memory, last 20 exchanges): no audio, transcript, reply text or paths.
"""
import time
from collections import deque

STEPS=(('heard','wake word heard'),('speech_end','you stopped talking'),('transcribed','transcribed'),
       ('first_text','first words written'),('first_audio','first words spoken'),('done','reply finished'))
HISTORY=deque(maxlen=20)

class Trace:
    def __init__(self,origin='wake',clock=time.monotonic):
        self.clock=clock;self.origin=origin;self.marks={'heard':clock()};self.notes=[]
    def mark(self,step):
        if step in dict(STEPS) and step not in self.marks:self.marks[step]=self.clock()
    def note(self,text):
        if isinstance(text,str) and len(self.notes)<4:self.notes.append(text[:120])
    def seconds(self,a,b):
        if a in self.marks and b in self.marks and self.marks[b]>=self.marks[a]:return self.marks[b]-self.marks[a]
        return None
    def summary(self):
        parts=[]
        for (a,_),(b,label) in zip(STEPS,STEPS[1:]):
            value=self.seconds(a,b)
            if value is not None:parts.append(f'{label} +{value:.1f}s')
        wait=self.seconds('speech_end','first_audio')
        head=f'Voice timing ({self.origin}): '+(f'{wait:.1f}s from end of speech to first spoken word. ' if wait is not None else '')
        return head+'; '.join(parts)+('. '+' '.join(self.notes) if self.notes else '')
    def finish(self):
        self.mark('done')
        if self not in HISTORY:HISTORY.append(self)
        return self.summary()

def report():
    if not HISTORY:return 'No voice exchanges timed yet this session. Say the wake word and ask something, then check again.'
    lines=[trace.summary() for trace in HISTORY]
    waits=sorted(w for w in (t.seconds('speech_end','first_audio') for t in HISTORY) if w is not None)
    if waits:lines.insert(0,f'Median wait from end of speech to first spoken word: {waits[len(waits)//2]:.1f}s over {len(waits)} exchanges.')
    return '\n'.join(lines)

def model_note(metrics):
    """Short hint from Ollama's own timing fields (load time means the model was not kept in memory)."""
    if not isinstance(metrics,dict):return ''
    load=metrics.get('load_duration_ms');speed=metrics.get('generated_tokens_per_second')
    out=[]
    if isinstance(load,(int,float)) and load>=1500:out.append(f'Model load {load/1000:.1f}s (tick Settings > "AI runs on its own GPU" to keep it loaded).')
    if isinstance(speed,(int,float)) and speed>0:out.append(f'Model speed {speed:.0f} tokens/s.')
    return ' '.join(out)
