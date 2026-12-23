"""Split a reply that is still being generated into speakable sentences, so speech can start on the first one.

Model text is untrusted: it is only cleaned for the ear (citation numbers, Markdown, URLs dropped) and bounded by the
same speech verbosity budget as ``voice_review.reply_for_speech``. Nothing here can trigger an action.
"""
import re

BUDGET={'low':400,'medium':1200,'high':2000}
MIN_FIRST=12            # do not speak a tiny fragment such as "Sure." on its own if more is coming quickly
MAX_PENDING=360         # speak a long clause even without a full stop, so a run-on reply still starts promptly
_END=re.compile(r'[.!?]["\')\]]*(?=\s)|\n+')
_ABBREV=re.compile(r'(?:\b(?:Mr|Ms|Mrs|Dr|St|vs|approx|e\.g|i\.e|etc)|\b[A-Z])\.$',re.I)

def boundary(text,start=0):
    """End index of the first sentence ending at or after start, skipping abbreviations and initials."""
    for match in _END.finditer(text,start):
        if match.group().startswith('.') and _ABBREV.search(text[:match.start()+1]):continue
        return match.end()
    return None

def clean(text):
    text=re.sub(r'\[(?:w?\d{1,4}|unverified reference|model URL removed)\]','',text)
    text=re.sub(r'https?://\S+','',text)
    text=re.sub(r'`+|\*\*|__|^#{1,6}\s*|^\s*[-*•]\s+|^\s*\d+[.)]\s+','',text,flags=re.M)
    text=re.sub(r'\s+',' ',text)
    return re.sub(r'\s+([,.!?;:])',r'\1',text).strip()

class SentenceStream:
    def __init__(self,verbosity='medium',model=False):
        """model=True: this is the AI model's text, so its stock sign-offs are not said (reply_polish.stock)."""
        if verbosity not in BUDGET:raise ValueError('Choose low, medium or high speech verbosity.')
        self.budget=BUDGET[verbosity];self.buffer='';self.spoken=0;self.sent=[];self.truncated=False;self.closed=False;self.model=model

    def feed(self,delta):
        """Add newly generated text; returns the sentences that are now complete and fit the budget."""
        if self.closed or not isinstance(delta,str) or not delta:return []
        self.buffer+=delta
        out=[]
        while True:
            end=boundary(self.buffer)
            if end is not None and not self.sent and not out and len(clean(self.buffer[:end]))<MIN_FIRST:
                # Join a very short opener ("Sure.") to the sentence after it, or wait for it.
                end=boundary(self.buffer,end)
                if end is None and len(self.buffer)<MAX_PENDING:break
            if end is None:
                if len(self.buffer)<MAX_PENDING:break
                cut=self.buffer.rfind(' ',0,MAX_PENDING)
                end=cut if cut>MAX_PENDING//2 else MAX_PENDING
            piece,self.buffer=self.buffer[:end],self.buffer[end:]
            out.extend(self._accept(piece))
            if self.closed:break
        return out

    def finish(self):
        """The reply is complete; returns whatever is left to say."""
        if self.closed:return []
        out=self._accept(self.buffer);self.buffer='';self.closed=True
        return out

    def _accept(self,piece):
        from .immersion import in_universe
        text=in_universe(clean(piece))
        if self.model:
            from .reply_polish import direct,stock
            text=direct(text)
            if self.sent and stock(text):return []
        if not text or not re.search(r'[A-Za-z0-9]',text):return []
        if self.spoken+len(text)>self.budget:
            self.closed=True;self.truncated=True
            return ['Full response is in the text output.'] if self.sent else [text[:self.budget]]
        self.spoken+=len(text)+1;self.sent.append(text)
        return [text]
