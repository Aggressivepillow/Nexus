"""Local-only training metrics; no audio retention or acoustic model changes."""
import math
import re
import struct
import time
from .voice import RATE,MAX_BYTES

PHRASES=(
    'Assess my ship condition and quantum fuel.',
    'Compare the Gladius and Arrow.',
    'Show my crew readiness.',
    'Review cooling and power allocation.',
    'Plan a salvage operation near Orison.',
    'Check hydrogen fuel and navigation mode.',
    'Review my mining equipment and refinery options.',
    'Show the Polaris and Carrack specifications.',
    'Explain shield regeneration and distortion damage.',
    'Review the current operation before departure.',
)

def tokens(text):
    return re.findall(r"[^\W_]+",text.casefold())[:500]

def word_errors(expected,actual):
    a,b=tokens(expected),tokens(actual)
    if not a:raise ValueError('Expected phrase is empty.')
    prev=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        row=[i]
        for j,y in enumerate(b,1):
            row.append(min(row[-1]+1,prev[j]+1,prev[j-1]+(x!=y)))
        prev=row
    return prev[-1],len(a)

def audio_metrics(pcm):
    if not isinstance(pcm,bytes) or not pcm or len(pcm)%2 or len(pcm)>MAX_BYTES:
        raise ValueError('Invalid or empty training recording.')
    n=len(pcm)//2;peak=0;squares=0;clipped=0
    for (sample,) in struct.iter_unpack('<h',pcm):
        amplitude=abs(sample)
        peak=max(peak,amplitude);squares+=sample*sample
        clipped+=int(amplitude>=32760)
    rms=math.sqrt(squares/n)
    return {'seconds':n/RATE,'peak_dbfs':20*math.log10(peak/32768) if peak else None,
            'rms_dbfs':20*math.log10(rms/32768) if rms else None,'clipped_pct':100*clipped/n}

def evaluate(transcriber,pcm,path,reference,*,cpu_threads=2,vocabulary=()):
    metrics=audio_metrics(pcm)
    started=time.monotonic()
    actual=transcriber.transcribe(pcm,path,cpu_threads=cpu_threads,**({'vocabulary':vocabulary} if vocabulary else {}))
    elapsed=time.monotonic()-started
    errors,total=word_errors(reference,actual)
    def db(v):return 'silence' if v is None else f'{v:.1f} dBFS'
    return '\n'.join([
        'Local voice training result (single trial; no audio saved).',
        'Expected: '+reference,'Recognized: '+(actual or '(no speech)'),
        f'Word errors: {errors}/{total}; word error rate {100*errors/total:.1f}%.',
        f'Recording: {metrics["seconds"]:.2f}s; peak {db(metrics["peak_dbfs"])}; RMS {db(metrics["rms_dbfs"])}; clipped samples {metrics["clipped_pct"]:.2f}%.',
        f'Transcription elapsed: {elapsed:.2f}s (may include model loading).',
        'Vocabulary assistance: '+('enabled' if vocabulary else 'disabled')+'.',
        'Compare quiet and normal gameplay audio trials. These metrics do not measure wake-word reliability or speaker identity. No model weights changed.',
    ])
