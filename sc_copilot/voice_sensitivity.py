"""Bounded PCM gain; never change OS microphone settings or claim noise removal."""
import math
import struct

def gain_plan(metrics,baseline=None):
    peak=metrics['peak_dbfs'];rms=metrics['rms_dbfs']
    if peak is None or rms is None:
        return 0.0,'Digital silence: check microphone routing or mute.'
    if metrics['clipped_pct']>0 or peak>=-1:
        return 0.0,'Reduce physical microphone gain and repeat calibration; clipping cannot be repaired.'
    if baseline is None or baseline['rms_dbfs'] is None:
        return 0.0,'Measure a matching ambient baseline before adaptive gain.'
    if rms-baseline['rms_dbfs']<12:
        return 0.0,'Low speech-to-ambient level difference; move microphone closer or reduce background noise.'
    if peak>=-12:
        return 0.0,'Peak level adequate; no digital boost recommended.'
    boost=min(12.0,-12.0-peak)
    return boost,f'Optional digital boost {boost:.1f} dB; keep microphone and environment unchanged.'

def prepare(pcm,baseline=None):
    from .voice_training import audio_metrics
    metrics=audio_metrics(pcm)
    db,advice=gain_plan(metrics,baseline)
    if db<=0:return pcm,db,advice
    scale=10**(db/20)
    out=bytearray(len(pcm))
    for i,(sample,) in enumerate(struct.iter_unpack('<h',pcm)):
        struct.pack_into('<h',out,i*2,max(-32768,min(32767,round(sample*scale))))
    return bytes(out),db,advice
