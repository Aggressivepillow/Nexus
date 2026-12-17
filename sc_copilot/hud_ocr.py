"""Strict English HUD suggestions from local Tesseract word records."""
import math
import re
from collections import defaultdict

LIMIT=2*1024*1024
FIELDS={'shield':'shield_pct','shields':'shield_pct','hull':'hull_pct',
        'hydrogen fuel':'hydrogen_fuel_pct','quantum fuel':'quantum_fuel_pct'}
PATTERN=re.compile(r'(shields?|hull|hydrogen fuel|quantum fuel)\s*:?\s*(100|[0-9]{1,2})\s*%',re.ASCII)


def collect(raw, candidates):
    if len(raw)>LIMIT:raise ValueError('OCR output too large')
    lines=defaultdict(list)
    for row in raw.decode('utf-8').splitlines():
        cols=row.split('\t',11)
        if len(cols)!=12 or cols[0]!='5':continue
        key=tuple(cols[1:5])
        try:score=float(cols[10])
        except ValueError:score=-1
        if not math.isfinite(score) or not 0<=score<=100:score=-1
        lines[key].append((cols[11].strip().lower(),score))
    for words in lines.values():
        text=' '.join(w for w,_ in words)
        if len(text)>100:continue
        match=PATTERN.fullmatch(text)
        if not match:continue
        key=FIELDS[match[1]]
        value=int(match[2])
        score=int(min(s for _,s in words))
        candidates[key][value]=max(score,candidates[key].get(value,-1))


def resolve(candidates):
    result={}
    conflicts=[]
    for key,options in candidates.items():
        if len(options)!=1:
            conflicts.append(key)
            continue
        value,score=next(iter(options.items()))
        if score>=70:result[key]=(value,score)
    return result, conflicts


def suggestions(raw):
    candidates=defaultdict(dict)
    collect(raw, candidates)
    return resolve(candidates)[0]
