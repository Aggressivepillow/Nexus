"""Keep spoken numbers honest: answer cargo questions from records, and flag model numbers no record supports.

cargo_answer() reads the ship record directly, so "how much cargo does the Railen hold" never goes through the
model. unverified() lists SCU, aUEC, XP and reputation numbers in a model reply that appear nowhere in the evidence,
context or question it was given; core.answer appends them as unverified instead of letting them stand.
"""
import re

CARGO=re.compile(r"^(?:how much|what(?:'s| is)(?: the)?) (?:cargo|scu|cargo space|cargo capacity)(?: capacity)? (?:does|can|is on|on|of|for|in) (?:an? |the |my )?(?P<ship>[a-z0-9][a-z0-9 .'\-]{1,40}?)(?: (?:hold|carry|have|take|fit))?(?: in scu)?$")
NUMBER=re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s*(k\b)?\s*(scu|auec|uec|xp|rep(?:utation)?)\b",re.I)
MAX_FLAGS=4


def digits(raw,thousand=False):
    try:value=float(raw.replace(',',''))
    except ValueError:return None
    if thousand:value*=1000
    return str(int(value)) if value==int(value) else str(value)


def unverified(reply,*sources):
    """Distinct 'number unit' strings in reply not backed by any source text. Pure."""
    if not isinstance(reply,str):return []
    known=set()
    for text in sources:
        if not isinstance(text,str):continue
        for raw in re.findall(r'\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?',text):
            value=digits(raw)
            if value:known.add(value)
    flagged=[]
    for match in NUMBER.finditer(reply):
        value=digits(match[1],bool(match[2]))
        if value is None or value in known or (not match[2] and value in ('0','1')):continue
        label=f'{match[1]}{match[2] or ""} {match[3].upper() if match[3].lower() in ("scu","xp") else match[3]}'
        if label not in flagged:flagged.append(label)
        if len(flagged)>=MAX_FLAGS:break
    return flagged


def note(flags):
    return ('Unverified: '+', '.join(flags)+(' is' if len(flags)==1 else ' are')+' not in the records I was given; check in game.') if flags else ''


def cargo_answer(kb,text,ship=None):
    """Spoken cargo capacity from the ship record, or None when text is not a cargo question. ship: session ship for 'my ship'."""
    from .game_actions import normalized
    phrase=normalized(text)
    match=CARGO.match(phrase) if phrase else None
    if not match:return None
    name=match['ship']
    if name in ('ship','it','my ship'):
        if not ship:return 'Which ship? Tell me what you\'re flying, for example "I\'m flying the Railen".'
        name=ship
    from .gameplay import named,numeric
    try:row=named(kb,'ships',name)
    except ValueError:return f'I don\'t have exactly one ship called {name} in my records, so I won\'t guess its cargo.'
    capacity=row.get('cargo_capacity')
    version=row.get('version') or row.get('patch')
    if not numeric(capacity):return f'My records for the {row.get("name",name)} don\'t list a cargo capacity.'
    tag=f' (records version {version})' if isinstance(version,str) and len(version)<=40 else ''
    shown=f'{capacity:,.0f}' if float(capacity)==int(capacity) else f'{capacity:,}'
    return f'The {row.get("name",name)} holds {shown} SCU in my records{tag}.'
