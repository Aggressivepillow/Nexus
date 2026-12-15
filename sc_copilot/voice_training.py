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

def noise_baseline(pcm):
    metrics=audio_metrics(pcm)
    if not 3<=metrics['seconds']<=10:raise ValueError('Record at least 3 seconds and at most 10 seconds of ambient audio.')
    if metrics['clipped_pct']>0:raise ValueError('Ambient recording clipped; reduce input gain and retry.')
    return metrics

def level_comparison(metrics,baseline):
    if baseline is None:return 'No matching microphone baseline; measure ambient noise first.'
    speech=metrics['rms_dbfs'];ambient=baseline['rms_dbfs']
    if speech is None or ambient is None:return 'Level comparison unavailable: digital silence in one recording. Check microphone routing or noise gate.'
    delta=speech-ambient
    return f'Spoken recording RMS minus ambient RMS: {delta:+.1f} dB. Relative whole-recording level only, not measured speech SNR.'

def calibration_report(metrics):
    level=metrics['rms_dbfs']
    return (f'Ambient baseline: {metrics["seconds"]:.2f}s; RMS '+('digital silence' if level is None else f'{level:.1f} dBFS')+
            '. No audio retained. Keep microphone, gain and environment unchanged for comparison. Repeat after changing settings.')

def evaluate_trial(transcriber,pcm,path,reference,*,cpu_threads=2,vocabulary=(),baseline=None,adaptive=False):
    metrics=audio_metrics(pcm)
    from .voice_sensitivity import gain_plan,prepare
    boost,advice=gain_plan(metrics,baseline)
    if adaptive:pcm,applied,_=prepare(pcm,baseline)
    else:applied=0.0
    started=time.monotonic()
    actual=transcriber.transcribe(pcm,path,cpu_threads=cpu_threads,**({'vocabulary':vocabulary} if vocabulary else {}))
    elapsed=time.monotonic()-started
    errors,total=word_errors(reference,actual)
    warnings=getattr(transcriber,'last_warnings',('diagnostics unavailable',))
    def db(v):return 'silence' if v is None else f'{v:.1f} dBFS'
    report='\n'.join([
        'Local voice training result (single trial; no audio saved).',
        'Expected: '+reference,'Recognized: '+(actual or '(no speech)'),
        f'Word errors: {errors}/{total}; word error rate {100*errors/total:.1f}%.',
        f'Recording: {metrics["seconds"]:.2f}s; peak {db(metrics["peak_dbfs"])}; RMS {db(metrics["rms_dbfs"])}; clipped samples {metrics["clipped_pct"]:.2f}%.',
        f'Transcription elapsed: {elapsed:.2f}s (may include model loading).',
        'Vocabulary assistance: '+('enabled' if vocabulary else 'disabled')+'.',
        level_comparison(metrics,baseline),
        'Sensitivity guidance: '+advice,
        f'Digital gain applied: {applied:.1f} dB. Audio measurements above are before preprocessing.',
        'Recognition diagnostics (heuristic, not confidence percentage): '+(', '.join(warnings) if warnings else 'no configured warning triggered')+'.',
        'Compare quiet and normal gameplay audio trials. These metrics do not measure wake-word reliability or speaker identity. No model weights changed.',
    ])

    from .voice_learning import propose
    return {'report':report,'candidates':propose(actual,reference)}

def evaluate(transcriber,pcm,path,reference,*,cpu_threads=2,vocabulary=(),baseline=None):
    return evaluate_trial(transcriber,pcm,path,reference,cpu_threads=cpu_threads,vocabulary=vocabulary,baseline=baseline)['report']
