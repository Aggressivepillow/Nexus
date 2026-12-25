"""Conservative ship shorthand resolution: exact names first, never fuzzy variants."""
import re

# In-game manufacturer name prefixes, not arbitrary leading words.
PREFIXES=('MISC','RSI','AEGIS','ANVIL','DRAKE','ARGO','ORIGIN','CRUSADER','AEGIS DYNAMICS',
          'ANVIL AEROSPACE','DRAKE INTERPLANETARY','CRUSADER INDUSTRIES','ORIGIN JUMPWORKS',
          'CNOU','ESPERIA','BANU','AOPOA','GATAC','TUMBRIL','GREYCAT','MIRAI','KRUGER')

MARK=re.compile(r'\s+Mk\s+[IVX]+\b',re.I)      # "Constellation Taurus" for the Constellation Mk IV Taurus: nobody says the mark
EDITION=re.compile(r'\b(?:wikelo|pyam|bis|best in show|alliance|executive|exec|color|orange line|special|edition|module)\b',re.I)


def stem(name):
    """The name as it is said: without the maker in front or the mark."""
    for prefix in sorted(PREFIXES,key=len,reverse=True):
        if name.casefold().startswith(prefix.casefold()+' '):name=name[len(prefix)+1:];break
    return MARK.sub('',name).strip().casefold()


def family(names,said):
    """The ships, special editions left out, whose name starts with the words said, when that is more than one:
    "Cutlass", "Aurora", "F7C Hornet". Pure."""
    words=' '.join(said.casefold().split())
    if len(words)<3:return []
    found=sorted({n for n in names if isinstance(n,str) and not EDITION.search(n) and (stem(n)+' ').startswith(words+' ')},key=str.casefold)
    return found if len(found)>1 else []


def aliases(names):
    full={}
    short={}
    for name in names:
        if not isinstance(name,str) or not name.strip() or len(name)>200 or any(ord(c)<32 for c in name):continue
        full.setdefault(name.casefold(),set()).add(name)
        for prefix in sorted(PREFIXES,key=len,reverse=True):
            if name.casefold().startswith(prefix.casefold()+' '):
                alias=name[len(prefix)+1:].strip().casefold()
                if alias:short.setdefault(alias,set()).add(name)
                break
    stems={}
    for name in full.values():
        for one in name:
            if MARK.search(one):stems.setdefault(stem(one),set()).add(one)
    every={stem(one) for name in full.values() for one in name}
    # A mark-less name that also opens other ships ("Aurora" beside "Aurora CL") names the family, not one of them.
    unmarked={k:v for k,v in stems.items() if k and not any(other.startswith(k+' ') and not EDITION.search(other) for other in every)}
    # Exact names are authoritative, even if another record strips to that name.
    return {**unmarked,**short,**full}

def catalog(db):
    rows=db.execute('SELECT DISTINCT name FROM records WHERE records MATCH ? AND category=? LIMIT 10001',('category : "ships"','ships')).fetchall()
    if len(rows)>10000:raise ValueError('Ship name catalog exceeds review limit.')
    return aliases([n for n, in rows])

def resolve(db,name):
    matches=catalog(db).get(name.strip().casefold(),set())
    if len(matches)>1:
        raise ValueError('Ambiguous ship name; choose: '+', '.join(sorted(matches)[:10]))
    return next(iter(matches),None)

def mentions(db,question):
    hits=[];low=question.lower() if question.isascii() else None
    for phrase,choices in sorted(catalog(db).items(),key=lambda pair:len(pair[0]),reverse=True):
        if low is not None and phrase.lower() not in low:continue      # building a pattern per ship name is slow
        for match in re.finditer(r'(?<!\w)'+re.escape(phrase)+r'(?!\w)',question,re.I):
            if any(match.start()<end and match.end()>start for start,end,_ in hits):continue
            # Ambiguous longer phrases also occupy their span; never fall back to a shorter name.
            hits.append((match.start(),match.end(),next(iter(choices)) if len(choices)==1 else None))
    if any(name is None for _,_,name in hits):return []
    return list(dict.fromkeys(name for _,_,name in sorted(hits)))
