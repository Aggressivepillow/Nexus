"""Ship insurance claims in plain words: "how long is the claim on my Cutlass?", "what does expediting a Carrack cost?".

Reads the claim time in the saved Wiki ship records. Their expedite fee and time are not used: Alpha 4.8 removed paying to
shorten a claim and added insured loadouts instead (4.8.0 patch notes). The game's own claim terminal can differ
(the timer grows with repeated claims), and the reply says so. Local records only; nothing is sent to the game.
"""
import re
from .ship_catalog import by_class,number,ships
from .session_log import duration

ASK=re.compile(r"\b(?:claim(?:s|ing)?|expedit(?:e|ed|ing)|insurance)\b",re.I)
HOW=re.compile(r"\b(?:how long|how much|how many (?:minutes|hours)|what(?:'s| is| are| does| do)|when|time|timers?|fee|cost|price)\b",re.I)
# Mining claims, claim jumpers, insurance levels in the store and claim terminals are other questions.
OTHER=re.compile(r"\b(?:jumpers?|mining claim|claim number|lti|lifetime|months?|terminal|where|warranty|rewards?|prizes?|payouts?|bount(?:y|ies)|beacon|insurance fraud|mission|contract)\b",re.I)
MINE=re.compile(r"\b(?:my|this|the|our) (?:current )?(?:ship|vehicle|fighter)\b",re.I)


def parse(text):
    """{'mine': bool, 'text': question} for a claim time or fee question, else None. Pure; the ship is found in reply()."""
    if not isinstance(text,str) or not 3<=len(text.strip())<=160 or text.strip().startswith('/'):return None
    t=text.replace('\u2019',"'")
    if not ASK.search(t) or not HOW.search(t) or OTHER.search(t):return None
    return {'mine':bool(MINE.search(t)),'text':t.strip()}


def patch(row):
    return [int(p) for p in re.findall(r'\d+',str(row.get('version') or ''))[:6]]


def reply(kb,ask,values=None,*,spoken=False):
    """Plain answer, or None when no ship is named and telemetry shows none (another handler may know better)."""
    from .ship_aliases import mentions
    with kb.connect() as db:named=mentions(db,ask['text'])
    row=None
    if len(named)==1:row=max((r for r in ships(kb) if r['name'].casefold()==named[0].casefold()),key=patch,default=None)
    elif len(named)>1:return 'Name one ship at a time: '+' or '.join(named[:4])+'?'
    elif (values or {}).get('ship_class'):row=by_class(kb,values['ship_class'])
    if row is None:return 'Which ship? Ask, for example: how long is the claim on a Cutlass Black?'
    insurance=row.get('insurance') if isinstance(row.get('insurance'),dict) else {}
    wait=number(insurance.get('claim_time'))
    if not wait:return f"My record for the {row['name']} has no claim time."
    text=f"Claiming the {row['name']} in its factory setup is free and takes about {duration(max(1,round(wait))*60,True)}. Since Alpha 4.8 you can't pay to speed that up; claiming a loadout you saved at the ASOP terminal costs aUEC and has a shorter wait"
    return text+('.' if spoken else f", and I have no fee for it because it depends on the loadout. Claim time from the Wiki ship record (game version {row.get('version') or 'unknown'}); repeated claims can take longer, so check the claim terminal.")
