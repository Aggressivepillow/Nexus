"""Propose one bounded literal correction; never persist or apply it automatically."""
import re
from .voice_profiles import corrected,validate
from .voice_vocabulary import valid_term

def spans(text):
    return list(re.finditer(r"[^\W_]+(?:['-][^\W_]+)*",text))

def propose(recognized,intended):
    if any(not isinstance(s,str) or not 1<=len(s)<=4000 or any(ord(c)<32 for c in s) for s in (recognized,intended)):
        return ()
    a,b=spans(recognized),spans(intended)
    if not a or not b or len(a)>120 or len(b)>120:return ()
    x=[m.group().casefold() for m in a];y=[m.group().casefold() for m in b]
    left=0
    while left<min(len(x),len(y)) and x[left]==y[left]:left+=1
    right=0
    while right<min(len(x)-left,len(y)-left) and x[-1-right]==y[-1-right]:right+=1
    nx,ny=len(x)-left-right,len(y)-left-right
    # Only small replacements with surrounding shared words; never learn entire requests or insert/delete rules.
    if left+right<2 or not 1<=nx<=3 or not 1<=ny<=3:return ()
    source=recognized[a[left].start():a[left+nx-1].end()]
    target=intended[b[left].start():b[left+ny-1].end()]
    if not valid_term(source) or not valid_term(target) or source.casefold()==target.casefold():return ()
    candidate=(source,target)
    validate((),[candidate])
    if [m.group().casefold() for m in spans(corrected(recognized,[candidate]))]!=y:return ()
    return (candidate,)
