"""Small things said to a voice companion: "say that again", "speak slower", and a to-do list ("add fuel to my list").
Plans said with a time ("later I need to sell my ore") go on the list by themselves, and "what am I working on?" reads the list with the
open contracts (owner request 2026-12-26, as in Wingman AI).

Other Star Citizen companions have these (owner request 2026-12-24 to compare them; ideas only, none of their code). Plain logic:
handy_qt.py is the window glue. Nothing here touches the game, a model or the network. The list is kept in DATA/checklist.json.
"""
import json
import re
from pathlib import Path

from . import eastern
from . import missions_log,safe_store

FILE='checklist.json'
FORMAT='nexus-checklist-v1'
MAX_ITEMS=40
MAX_ITEM=100
RATE_STEP=3          # of -10..10
VOLUME_STEP=15       # of 0..100

LEAD=re.compile(r"^(?:(?:hey|ok|okay),? )?(?:(?:nexus|co-?pilot),? )?(?:(?:can|could|would) you )?(?:please,? )?",re.I)
TAIL=re.compile(r"(?:,? (?:please|for me|nexus))+$",re.I)
LIST=r"(?:my|the) (?:(?:shopping|to[- ]?do) list|check ?list|list)"
NUMBERS=dict(zip('one two three four five six seven eight nine ten eleven twelve'.split(),range(1,13)))
PRONOUNS=frozenset(('it','that','this','them','those','these','something','one'))


def _any(*patterns):return re.compile('|'.join(patterns),re.I)


AGAIN=_any(r"(?:say (?:that|it) again|say again|repeat (?:that|yourself|the last (?:thing|one|message|warning))|what did you (?:just )?say|come again|i (?:did ?n[o']t|missed) (?:catch |hear )?(?:that|what you said))")
SPEECH=(
    ('slower',_any(r"(?:speak|talk) (?:a (?:bit|little) )?(?:more slowly|slower)",r"slow (?:down )?your (?:speech|talking|voice)(?: down)?")),
    ('faster',_any(r"(?:speak|talk) (?:a (?:bit|little) )?(?:faster|quicker|more quickly)",r"speed up your (?:speech|talking|voice)")),
    ('louder',_any(r"(?:speak|talk) (?:a (?:bit|little) )?(?:louder|up)",r"(?:raise|turn up) your (?:voice|volume)",r"turn your (?:voice|volume) up")),
    ('quieter',_any(r"(?:speak|talk) (?:a (?:bit|little) )?(?:quieter|softer|more quietly|more softly)",r"(?:lower|turn down) your (?:voice|volume)",r"turn your (?:voice|volume) down")),
)
ADD=re.compile(rf"(?:add|put|write) (?P<item>.+?) (?:to|on|onto) {LIST}",re.I)
SHOW=_any(rf"(?:what(?:'s| is) (?:on|in)|read(?: me)?(?: out)?|show(?: me)?|tell me(?: what(?:'s| is) on)?) {LIST}")
CLEAR=_any(rf"(?:clear|empty|wipe) {LIST}")
TICK=(re.compile(rf"(?:tick|cross|check|scratch) off (?P<item>.+?)(?: (?:from|on) {LIST})?",re.I),
      re.compile(rf"(?:tick|cross|check|scratch) (?P<item>.+?) off(?: (?:of )?{LIST})?",re.I),
      re.compile(rf"(?:remove|delete|take) (?P<item>.+?) (?:from|off) {LIST}",re.I))


_WHEN=r"(?:later(?: on)?|after (?:this|that)|tomorrow|next time|when i(?:'m| am) done(?: here)?|before i (?:log off|quit))"
_WILL=r"i(?: (?:need|have|want) to| should| will| must|'ll|'ve got to| gotta|(?:'m| am) (?:going to|gonna))"
PLAN=(re.compile(rf"{_WHEN},? {_WILL} (?P<item>[^?]{{4,90}})",re.I),
      re.compile(rf"{_WILL} (?P<item>[^?]{{4,90}}?) {_WHEN}",re.I))
WORK=_any(r"what(?:'s| is| do i have) on my plate",r"what am i (?:working on|doing|supposed to be doing)(?: (?:right now|again))?",
          r"(?:what are|read(?: me)?|show(?: me)?) my (?:missions|contracts|plans)(?: and (?:missions|contracts|plans))?",r"what (?:missions|contracts) do i have(?: open)?")


CLOCK=_any(r"what(?:'s| is)? (?:the )?(?:real[- ](?:life|world) )?(?:time|date)(?: is it)?(?: (?:today|right now|in real life))?",
           r"what (?:time|date|day) is it(?: (?:today|right now|in real life))?",r"what(?:'s| is) today(?:'s date)?",r"what day is (?:it|today)")
UNLEARN=_any(r"forget (?:the |your |my )?learned (?:commands|phrases|wordings)")


def clock(now):
    return f"It is {eastern.clock(now)} Eastern on {now:%A, %B} {now.day}, {now.year}, by this PC's clock."


def parse(text):
    """(kind, item) when the whole sentence is one of these, else None. kind: again, slower, faster, louder, quieter,
    add, show, tick, clear, plan, work, clock or unlearn."""
    if not isinstance(text,str) or len(text)>200 or any(ord(c)<32 for c in text):return None
    phrase=' '.join(text.replace('\u2019',"'").split()).rstrip('?.!, ')
    phrase=TAIL.sub('',LEAD.sub('',phrase,count=1))
    if AGAIN.fullmatch(phrase):return 'again',''
    for kind,pattern in SPEECH:
        if pattern.fullmatch(phrase):return kind,''
    if WORK.fullmatch(phrase):return 'work',''
    if CLOCK.fullmatch(phrase):return 'clock',''
    if UNLEARN.fullmatch(phrase):return 'unlearn',''
    if '?' not in text:
        for pattern in PLAN:
            if match:=pattern.fullmatch(phrase):return 'plan',match['item'].strip(' ,;:')
    if SHOW.fullmatch(phrase):return 'show',''
    if CLEAR.fullmatch(phrase):return 'clear',''
    for kind,pattern in (('add',ADD),*(('tick',p) for p in TICK)):
        match=pattern.fullmatch(phrase)
        if match:
            item=match['item'].strip(' "\'\u201c\u201d,:;')
            if not item or len(item)>MAX_ITEM or item.casefold() in PRONOUNS:return None
            return kind,item
    return None


def _path(data):return Path(data)/FILE


def load(data):
    """The saved items, oldest first. A missing or damaged file is an empty list; OSError when it can't be read."""
    saved=safe_store.read(_path(data),limit=64*1024)
    items=saved.get('items') if saved.get('format')==FORMAT else None
    if not isinstance(items,list):return []
    return [' '.join(i.split())[:MAX_ITEM] for i in items if isinstance(i,str) and i.strip()][:MAX_ITEMS]


def _save(data,items):
    safe_store.write(_path(data),json.dumps({'format':FORMAT,'items':items},ensure_ascii=False),format=FORMAT,limit=64*1024)


def listing(items):
    if not items:return 'Your list is empty.'
    return f'{len(items)} on your list: '+'; '.join(f'{n}, {item}' for n,item in enumerate(items,1))+'.'


def find(items,said):
    """Positions on the list that the player's words name: "number 2", the whole item, or part of one."""
    wanted=re.sub(r'^(?:the )','',said.casefold())
    number=re.fullmatch(r'(?:number |item )(\d{1,2}|'+'|'.join(NUMBERS)+')',wanted)
    if number:
        index=(int(number[1]) if number[1].isdigit() else NUMBERS[number[1]])-1
        return [index] if 0<=index<len(items) else []
    exact=[n for n,item in enumerate(items) if item.casefold()==wanted]
    return exact[:1] or [n for n,item in enumerate(items) if re.search(rf'\b{re.escape(wanted)}\b',item.casefold())]


def working(data):
    """Open contracts from the game log, then the list."""
    names=[r['name'] for r in missions_log.load(missions_log.path(data))]
    head=f"{len(names)} open contract{'s' if len(names)!=1 else ''}: "+'; '.join(names)+'.' if names else 'I have seen no open contracts.'
    items=load(data)
    return head+' '+(listing(items) if items else 'Nothing on your list.')


def apply(data,kind,item='',*,private=False):
    """The reply to a list request (add, show, tick, clear), saving what changed."""
    try:
        if kind=='work':return working(data)
        items=load(data)
        if kind=='show':return listing(items)
        if private:return 'Private mode is on, so I won\'t change your list.'
        if kind=='plan':
            if private:return 'Private mode is on, so I won\'t note that.'
            if any(i.casefold()==item.casefold() for i in items):return f'{item} is already on your list.'
            if len(items)>=MAX_ITEMS:return f'Your list is full at {MAX_ITEMS}, so I did not note that.'
            _save(data,items+[item]);return f'Noted on your list: {item}.'
        if kind=='add':
            if any(i.casefold()==item.casefold() for i in items):return f'{item} is already on your list.'
            if len(items)>=MAX_ITEMS:return f'Your list is full at {MAX_ITEMS}. Tick something off first.'
            _save(data,items+[item]);return f'Added {item}. {len(items)+1} on your list.'
        if kind=='clear':
            if not items:return 'Your list is already empty.'
            _save(data,[]);return 'Cleared your list. It had: '+'; '.join(items)+'.'
        found=find(items,item)
        if not found:return f'I don\'t see {item} on your list.'
        if len(found)>1:return 'Which one? '+'; '.join(f'number {n+1}, {items[n]}' for n in found)+'.'
        done=items.pop(found[0]);_save(data,items)
        return f'Ticked off {done}. '+(f'{len(items)} left.' if items else 'That was the last one.')
    except OSError:
        return 'I couldn\'t open your list just now, so nothing changed.'
