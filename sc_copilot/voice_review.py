"""Conservative submission decisions for local voice transcripts."""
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


def reply_for_speech(text):
    """Bound automatic reply audio, preserving the full response in the text UI."""
    import re
    limit=1200
    text=str(text).strip()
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
