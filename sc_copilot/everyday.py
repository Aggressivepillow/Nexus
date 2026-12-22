"""Small choices of the player: extra words to recognise, own stop phrases, the line under an answer, and what a stream may not show.

Plain logic; the settings rows are in everyday_qt.py. Everything here is typed by the player or measured on this PC.
"""
import math
import re

from .voice_vocabulary import valid_term

MAX_WORDS=20
MAX_PHRASES=12
SLOW_MS=4000             # an answer that has not started by then gets one of these lines
SLOW=('One moment.','Checking.','Give me a second.')
HIDDEN='•••'
PHRASE=re.compile(r"[a-z][a-z' ]{2,39}")


def _unique(values,limit,fit):
    kept=[]
    for value in values[:200] if isinstance(values,list) else ():
        value=fit(value)
        if value and value.casefold() not in {k.casefold() for k in kept}:kept.append(value)
    return kept[:limit]


def words(values):
    """Names speech recognition should know, as the player wrote them."""
    return _unique(values,MAX_WORDS,lambda v:' '.join(v.split()) if isinstance(v,str) and valid_term(' '.join(v.split())) else '')


def phrases(values):
    """The player's own ways to say "stop talking"."""
    from .stop_talking import words as heard
    def fit(value):
        text=heard(value);return text if PHRASE.fullmatch(text) else ''
    return _unique(values,MAX_PHRASES,fit)


def stats(metrics):
    """"84 tokens at 41 a second, 2.4 s in all" from Ollama's own numbers, or '' when it sent none."""
    if not isinstance(metrics,dict):return ''
    def number(key):
        value=metrics.get(key);return value if type(value) in (int,float) and math.isfinite(value) and value>=0 else None
    asked,wrote,rate,total=(number(k) for k in ('prompt_eval_count','eval_count','generated_tokens_per_second','total_duration_ms'))
    parts=[f'read {asked:,.0f} tokens' if asked is not None else '',
           f'wrote {wrote:,.0f}'+(f' at {rate:.0f} a second' if rate else '') if wrote is not None else '',f'{total/1000:.1f} s in all' if total else '']
    parts=[p for p in parts if p];return 'Answer size: '+', '.join(parts)+'.' if parts else ''


def cover(text,secrets):
    """The text with each secret (callsign, home, user folder) replaced. Whole words only, any case."""
    for secret in sorted({s.strip() for s in secrets if isinstance(s,str) and len(s.strip())>=2},key=len,reverse=True):
        text=re.sub(r'(?<!\w)'+re.escape(secret)+r'(?!\w)',HIDDEN,text,flags=re.I)
    return text


def level(metrics):
    """Plain words for a short microphone recording (voice_training.audio_metrics)."""
    peak=metrics['peak_dbfs']
    if peak is None or peak<-60:return 'Nothing came in. Check that the right microphone is picked and not muted.'
    if metrics['clipped_pct']>0.1:return 'Too loud: the sound is cut off. Turn the microphone down a little.'
    if peak<-30:return 'Very quiet. Move closer or turn the microphone up.'
    return 'I can hear you well.'
