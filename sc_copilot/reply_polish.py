"""Tidy a model reply before it is shown or read aloud: no stock sign-offs, no citation marks in speech, no notices in speech.

Only whole sentences that match a known stock phrase and hold no number are dropped, and never the only sentence. Facts,
warnings and the player's own jokes on request are left alone: this runs on model text, not on replies Nexus writes herself.
"""
import re

# Everything after this is about how the reply was made, for reading only.
FOOTER=re.compile(r'\n\n(?:Left out to fit the model: |Answered by ChatGPT \(|ChatGPT did not answer: |Knowledge freshness: |Retrieved sources:|Advisor results |Offline advisor \()')
MARK=re.compile(r'\s*\[\d{1,4}\](?!\()')
_TO=r"(?:,? (?:captain|commander|pilot|friend|citizen))?"
STOCK=re.compile(r"(?:(?:so |and |now )?(?:enjoy (?:your|the) (?:voyage|flight|trip|ride|journey|haul|view)|(?:smooth|safe|happy) (?:sailing|travels?|trips?|flying|flights?|hauling|mining|trading|hunting|landings?)"
                 r"|fly safe|safe skies|clear skies|good luck(?: out there)?|godspeed|bon voyage|see you (?:out there|in the verse))(?: out there)?"+_TO+r"(?: and (?:fly safe|good luck))?"
                 r"|(?:(?:it|that)(?:'s| is|'ll be) |all )?(?:as )?smooth as (?:a |an |the )?[a-z].*"
                 r"|(?:no (?:more|other|further) (?:details|information)(?: (?:are |is )?(?:available|provided|given))?(?: on (?:this|that))?|that(?:'s| is) (?:the|its) full (?:range|cargo capacity)(?: according to the records)?|that(?:'s| is) all (?:i know|there is))"
                 r"|(?:so |and )?looks like you(?:'re| are) (?:all )?set\b.*|.*\b(?:workhorse|queen|king|beast) of the (?:skies|stars|verse)\b.*)\W*",re.I)
# The spoken text of a record or note is hers to know: "The records show it can carry 696 SCU" is said as "It can carry 696 SCU".
RECORDS=re.compile(r'(?:^|(?<=[.!?] ))(?:The|My|These|Our) records (?:show|say|indicate|state)(?: that)?,? ([A-Za-z])',re.M)
MEASURE=re.compile(r',? (?:by|according to) (?:your|this|that|the given) (?:measure|ranking|criteria)\b|,? according to (?:the|my|these) records\b',re.I)      # the player set none
_SENTENCE=re.compile(r'(?<=[.!?])\s+')


def stock(sentence):
    """A sentence that says nothing: "Smooth sailing, Captain." Pure."""
    s=sentence.replace('\u2019',"'").strip()
    return len(s)<=160 and not re.search(r'\d',s) and STOCK.fullmatch(s) is not None


def direct(text):
    """The fact itself instead of "The records show that ..." or "by your measure"."""
    return RECORDS.sub(lambda m:m[1].upper(),MEASURE.sub('',text))


def tidy(text,spoken=False):
    """The model's reply without stock phrases; for speech also without [1] marks, which only mean something beside a source list."""
    if spoken:text=MARK.sub('',text)
    text=direct(text)
    lines=[]
    for line in text.split('\n'):
        kept=[s for s in _SENTENCE.split(line) if not stock(s)]
        if kept or not line.strip():lines.append(' '.join(kept) if len(kept)<len(_SENTENCE.split(line)) else line)
    out=re.sub(r'\n{3,}','\n\n','\n'.join(lines)).strip()
    return out if re.search(r'\w',out) else text


def for_ears(text):
    """A finished reply without the notes under it (what was left out, freshness, sources)."""
    return re.sub(r'\s*\[w\d\]','',FOOTER.split(text,maxsplit=1)[0]).rstrip() or text
