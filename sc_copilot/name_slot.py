"""The name in a question whose shape is known: "where can I refuel near can't speak" is Kant's Peak.

misheard.py guesses where a name may sit after a single cue word, so it only knows the better known places. Here the whole
question says where the name is and what kind it is, so every saved outpost, ship, hand weapon and trade good can be
tried. From the sentences Whisper got wrong in the owner's hour-long voice check of 2026-12-24. Pure.
"""
import difflib
import re

from . import heard_names

_A=r"(?:(?:an?|the|my|it) )?"
SHAPES=tuple((tuple(kinds.split()),re.compile(form,re.I)) for kinds,form in (
    ('place',r"\bhow many moons does (?P<x>.+?) have"),
    ('place',r"\b(?:repair near|nearest hospital to|time is it at|minerals are on) (?P<x>.+)"),
    ('ship',r"\b(?:shield generator is on|cargo space on|cargo of|max speed of|scm speed of|health of|insurance time on|(?:(?:yaw|roll) )?rate of|specs on|how long to claim|who manufactures|what size is) "+_A+r"(?P<x>.+)"),
    ('ship',r"\b(?:how many seats|how much cargo|what shield) does "+_A+r"(?P<x>.+?) have"),
    ('ship gun good',r"\bwhat is the cost of "+_A+r"(?P<x>.+)"),
    ('place',r"\b(?:refuel|repair my ship|clinic|mine) (?:near|to|on) (?P<x>.+)"),
    ('place',r"\bis it (?:night|day) (?:at|on) (?P<x>.+)"),
    ('ship',r"\bwhat shield does "+_A+r"(?P<x>.+?) come with"),
    ('ship',r"\bhow (?:many guns|much health) does "+_A+r"(?P<x>.+?) (?:have|has)"),
    ('ship',r"\bhow much cargo (?:does|can) "+_A+r"(?P<x>.+?) (?:hold|carry)"),
    ('ship',r"\b(?:quantum drive on|role of|crew size of|pitch rate of|stats for|claim on|who makes|how big is|how fast is) "+_A+r"(?P<x>.+)"),
    ('ship gun',r"\b(?:how much is|where can i buy) "+_A+r"(?P<x>.+)"),
    ('gun',r"\bdamage of "+_A+r"(?P<x>.+)"),
    ('good',r"\bwhere can i sell (?P<x>.+)"),
    ('good',r"\bwhat is (?P<x>.+?) worth"),
    # The same questions in other words (the voice check's second set, 2026-12-26).
    ('place',r"\b(?:closest refuel to|need fuel near|repairs near|hospital near|closest clinic to) (?P<x>.+)"),
    ('place',r"\b(?:is it day or night at|is it dark at|ores are on|can you mine on) (?P<x>.+)"),
    ('ship',r"\bhow much can "+_A+r"(?P<x>.+?) carry"),
    ('ship',r"\bhow many (?:scu does "+_A+r"(?P<x>.+?) hold)"),
    ('ship',r"\bhow (?:many crew|much hull) does "+_A+r"(?P<x>.+?) (?:need|have)"),
    ('ship',r"\bwhat (?:guns|weapons|quantum drive) (?:does|are on) "+_A+r"(?P<x>.+?)(?: (?:have|come with))?$"),
    ('ship',r"\bwhat shields are on "+_A+r"(?P<x>.+)"),
    ('ship',r"\bwhich shield does "+_A+r"(?P<x>.+?) use"),
    ('ship',r"\bwhat is "+_A+r"(?P<x>.+?) (?:used|good) for"),
    ('ship',r"\b(?:cargo capacity of|top speed of|how quick is|who buil(?:ds|t)|what company makes|take to fly|how long is|dimensions of|which quantum drive is on|hull health of|claim time on|take to claim|pitch of|stats on|all the stats for) "+_A+r"(?P<x>.+)"),
    ('ship gun good',r"\b(?:who sells|where do i get|what is the price of) "+_A+r"(?P<x>.+)"),
    ('ship gun',r"\b(?:how much|what) does "+_A+r"(?P<x>.+?) cost"),
    ('gun',r"\bhow much damage does "+_A+r"(?P<x>.+?) do"),
    ('good',r"\bwho buys (?P<x>.+)"),
    ('good',r"\bhow much does (?P<x>.+?) sell for")))
# Not a name: the player is talking about their own things, a kind of thing or a size.
PLAIN=re.compile(r"\b(?:my|this|that|these|those|here|there|size|ship|ships|cargo|ore|loot|gear|one|it|me)\b",re.I)
ROMAN={'i':'1','ii':'2','iii':'3','iv':'4','v':'5','vi':'6','vii':'7','viii':'8','ix':'9','x':'10'}


def key(text):
    """Letters only, with a roman number and the same number in digits alike ("Pyro IV", "Pyro 4")."""
    words=re.findall(r'[a-z0-9]+',str(text).casefold().replace("'",''))
    return ''.join(ROMAN.get(w,w) if i else w for i,w in enumerate(words)).replace('grey','gray')


def _table(names):return {key(said):name for name,all_said in names.items() for said in all_said.split('|')}


# Listed mishearings by the kind of name a shape takes; "buy" is "how much is" and "where can I buy".
HEARD={kind:_table(names) for kind,names in (('place',heard_names.PLACE),('ship',heard_names.SHIP),('buy',heard_names.BUY),
                                             ('gun',heard_names.GUN),('good',heard_names.GOOD))}


def best(said,choices,sound):
    """The one name in choices ({key: name}) these words are closest to, or None when none is clearly closest."""
    want=key(said)
    if want in choices:return choices[want]
    if len(want)<4:return None
    heard=sound(said);matcher=difflib.SequenceMatcher(None,autojunk=False);matcher.set_seq2(want);found=[]
    for spelled,name in choices.items():
        if abs(len(spelled)-len(want))>5:continue
        matcher.set_seq1(spelled)
        if matcher.real_quick_ratio()<.5 or matcher.quick_ratio()<.5:continue
        alike=matcher.ratio();same=len(heard)>=3 and heard==sound(spelled)
        if re.findall(r'\d+',spelled)!=re.findall(r'\d+',want):alike-=.1      # "Center 5" is not "Center 8"
        score=alike+(.2 if same else 0)
        if score>=.76 and alike>=.55:found.append((score,name))
    found.sort(key=lambda f:(-f[0],f[1]))
    return found[0][1] if found and (len(found)==1 or found[0][0]-found[1][0]>=.05) else None


def repaired(text,known,sound,ordinary=frozenset()):
    """text with the name of a known shape of question put right, or text itself."""
    bare=text.rstrip(' ?.!')
    for kinds,shape in SHAPES:
        m=shape.search(bare)
        if not m or m.end()!=len(bare):continue
        said=m['x'].strip(' ,')
        if not 2<=len(said)<=60:return text
        choices={}
        for kind in kinds:choices.update(known.get('all '+kind,{}))
        tables=('buy',*kinds) if len(kinds)>1 else kinds                 # a price question may name anything that is sold
        listed=next((HEARD[t][key(said)] for t in tables if key(said) in HEARD[t]),None)
        if listed is not None and key(listed) in choices and (key(said) not in choices or choices[key(said)].islower()):   # a lower-case entry is only an alias
            return text[:m.start('x')]+listed+text[m.end('x'):]
        if len(said)<3 or PLAIN.search(said):return text
        words=re.findall(r'[a-z0-9]+',said.casefold().replace("'",''))
        # The same letters spaced or hyphenated another way ("hover quad", "S38 pistol", "300 I") are that name.
        name=choices.get(key(said)) or choices.get(''.join(words))
        # "Nyx I" heard as one word, "NYXI": not the whole Nyx system.
        glued=re.fullmatch(r'([a-z]{3,}?)(iii|ii|iv|i)',''.join(words)) if name is None and len(words)==1 else None
        if glued and glued[1] in choices:name=choices.get(key(glued[1]+' '+glued[2]))
        if name is not None:
            if re.findall(r'[a-z0-9]+',name.casefold().replace("'",''))==words:return text
            return text[:m.start('x')]+name+text[m.end('x'):]
        # Words the records already use ("Morozov helmet") are meant as they are.
        if all(w in known.get('words',()) or w in ordinary for w in re.findall(r'[a-z0-9]+',said.casefold())):return text
        words=re.findall(r'[a-z0-9]+',said.casefold())
        if any(' '+' '.join(words)+' ' in ' '+' '.join(re.findall(r'[a-z0-9]+',n.casefold()))+' ' for n in choices.values()):return text   # "C2 Hercules" is short for one
        name=best(said,choices,sound)
        # Never drop what was said after a name: "Guardian she" is some Guardian, not the plain one.
        if name is None or len(name.split())<len(words) and key(said).startswith(key(name)):return text
        return text[:m.start('x')]+name+text[m.end('x'):]
    return text
