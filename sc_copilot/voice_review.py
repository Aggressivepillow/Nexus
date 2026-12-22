"""Conservative submission decisions for local voice transcripts."""
def segment_warnings(segment):
    """Conservative heuristic diagnostics, not calibrated recognition probability."""
    import math
    reasons=[]
    for field,lo,hi,limit,warning in (
        ('avg_logprob',-100.0,0.0,-0.8,'low token likelihood'),
        ('no_speech_prob',0.0,1.0,0.5,'possible non-speech'),
        ('compression_ratio',0.0,100.0,2.4,'possible repetitive output'),
    ):
        v=getattr(segment,field,None)
        if type(v) not in (int,float) or not math.isfinite(v) or not lo<=v<=hi:
            reasons.append('missing or invalid recognition diagnostics')
        elif (v<limit if field=='avg_logprob' else v>=limit):
            reasons.append(warning)
    return tuple(dict.fromkeys(reasons))


def decode_review(raw):
    """Only a complete known-quality envelope can authorize automatic submission."""
    import json
    if not isinstance(raw,str) or len(raw)>12000:raise ValueError('Invalid recognition result.')
    data=json.loads(raw)
    if not isinstance(data,dict) or set(data)!= {'text','warnings'}:raise ValueError('Invalid recognition result.')
    text,warnings=data['text'],data['warnings']
    if not isinstance(text,str) or len(text)>4000 or not isinstance(warnings,list) or len(warnings)>12 or any(not isinstance(w,str) or not 1<=len(w)<=100 for w in warnings):
        raise ValueError('Invalid recognition result.')
    return text,tuple(warnings)


def auto_allowed(text,existing,*,armed,visible,busy):
    if not armed or not visible or busy or existing.strip():return False
    if not isinstance(text,str) or not 1<=len(text.strip())<=2000:return False
    if any(ord(c)<32 for c in text) or text.lstrip().startswith('/'):return False
    if text.strip().casefold() in ('explore on','explore off'):return False
    return True


class TranscriptGate:
    """Invalidate an in-flight local transcription without interrupting its worker."""
    def __init__(self):
        self.generation=0

    def cancel(self):
        self.generation+=1

    def current(self,token):
        return token is not None and token==self.generation


def reply_for_speech(text,verbosity='medium'):
    """Bound automatic reply audio, preserving the full response in the text UI."""
    import re
    if verbosity not in ('low','medium','high'):raise ValueError('Choose low, medium or high speech verbosity.')
    limit={'low':400,'medium':1200,'high':2000}[verbosity]
    from .reply_polish import for_ears
    text=for_ears(str(text)).strip()
    if len(text)<=limit:return text
    suffix=' Full response is available in the text output.'
    prefix=text[:limit-len(suffix)-1]
    # Prefer a complete sentence or paragraph near the end of the excerpt.
    boundaries=[m.end() for m in re.finditer(r'[.!?](?=\s)|\n',prefix)]
    if boundaries and boundaries[-1]>=len(prefix)//2:
        prefix=prefix[:boundaries[-1]]
    elif len(prefix)<len(text) and not text[len(prefix)].isspace() and not prefix[-1].isspace():
        cut=prefix.rfind(' ')
        if cut>=len(prefix)//2:prefix=prefix[:cut]
    return prefix.rstrip()+'…'+suffix
