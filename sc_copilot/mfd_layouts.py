"""Voice help for ship MFDs (multi-function displays) and saved MFD layouts per ship or vehicle.

What the game allows (checked 2026-12-21): CIG's official telemetry action list (ListTriggerableActions, 5.0) has
no MFD, screen or display actions; a published 5.0 PTU dump lists 191 actions and none of them touch MFDs. Nexus never
sends keystrokes (CLAUDE.md), so it cannot change an MFD page itself. The game's own MFD keybinds only cycle pages
and move the cursor, so even a key could not jump straight to a named page. What Nexus does instead:
- "switch the left MFD to shields" gets an honest answer plus the player's own MFD keybinds.
- "save MFD layout left shields right power" stores a layout for the current ship (or "... for the Cutlass Black").
- "what's my MFD layout" reads it back, and boarding a ship with a saved layout shows it once (a reminder, no action).
If a future game build lists MFD action ids, request() steps aside so the normal game action path handles them.
Pure module: Window does the speaking, the telemetry and the keybind lookup.
"""
import json
import re
from pathlib import Path

FORMAT='nexus-mfd-layouts-v1'
MAX_SHIPS=200
MAX_SLOTS=9
MAX_FILE=64*1024
SLOTS=('upper left','upper right','lower left','lower right','left','right','centre','top','bottom')
SLOT_WORDS={'center':'centre','middle':'centre','central':'centre','upper':'top','lower':'bottom'}
SLOT_RE=r'upper left|upper right|lower left|lower right|top left|top right|bottom left|bottom right|left|right|centre|center|middle|central|top|bottom'
# Player words -> page label. Page names differ by ship and patch, so unknown words are kept as the player said them.
PAGES={'power':'Power','power management':'Power','shields':'Shields','shield':'Shields','weapons':'Weapons','weapon':'Weapons',
       'guns':'Weapons','missiles':'Missiles','missile':'Missiles','ordnance':'Missiles','countermeasures':'Countermeasures',
       'countermeasure':'Countermeasures','cm':'Countermeasures','self status':'Self status','status':'Self status',
       'damage':'Self status','damage report':'Self status','radar':'Radar','scan':'Scanning','scanning':'Scanning',
       'scanner':'Scanning','comms':'Comms','communications':'Comms','coms':'Comms','quantum':'Quantum','quantum drive':'Quantum',
       'nav':'Navigation','navigation':'Navigation','map':'Navigation','mining':'Mining','salvage':'Salvage','cargo':'Cargo',
       'tractor':'Tractor beam','tractor beam':'Tractor beam','coolers':'Coolers','cooling':'Coolers','engineering':'Engineering',
       'resources':'Resources','fuel':'Fuel','target':'Target','targets':'Target','target status':'Target',
       'diagnostics':'Diagnostics','turrets':'Turrets','turret':'Turrets'}
SCREEN=r'(?:mfds?|m f ds?|m\.f\.d\.?s?|screens?|displays?|monitors?)'
FILL=r'(?:the |my |this |our )?'
SHIP=r'(?:\s+(?:for|on|in)\s+(?:the |my |this )?(?P<ship>[a-z0-9][a-z0-9 \-\']{1,40}?))?'
CHANGE=(re.compile(r'^(?:switch|set|change|put|turn|flip|cycle|move|swap|make)\s+'+FILL+r'(?:(?P<slot>'+SLOT_RE+r')\s+)?'+SCREEN
                   +r'\s+(?:to|onto|over to|into|on)\s+(?:the |my )?(?P<page>[a-z][a-z \-]{0,30}?)(?:\s+(?:page|screen|tab|view|display))?$'),
        re.compile(r'^(?:show|display|bring up|open|put up|put|pull up|give me)\s+(?:the |my )?(?P<page>[a-z][a-z \-]{0,30}?)(?:\s+(?:page|screen|tab|view))?'
                   r'\s+on\s+'+FILL+r'(?:(?P<slot>'+SLOT_RE+r')\s+)?'+SCREEN+r'$'),
        re.compile(r'^(?:change|switch|set|cycle|control|set up|setup)\s+'+FILL+r'(?:(?P<slot>'+SLOT_RE+r')\s+)?'+SCREEN+r'$'))
LAYOUT=r'(?:default\s+)?(?:mfds?|m f ds?|screens?|displays?)\s+(?:layout|setup|set up|defaults?|screens|pages|config)'
SAVE=re.compile(r'^(?:save|set|remember|store|make)\s+(?:my |the |this |a )?'+LAYOUT+SHIP+r'\s*(?:as|to|is|:|,)?\s+(?P<spec>(?:(?:the|with) )?(?:'+SLOT_RE+r')\b.+)$')
SAVE_LOOSE=re.compile(r'^(?:save|set|remember|store|make)\s+(?:my |the |this |a )?'+LAYOUT+r'\b.*$')
QUERY=re.compile(r'^(?:(?:what(?:\'s| is| are)|show|read|tell me|say|list)\s+)?(?:me\s+)?(?:my |the )?'+LAYOUT+SHIP+r'$')
CLEAR=re.compile(r'^(?:clear|delete|forget|remove|reset)\s+(?:my |the |this )?'+LAYOUT+SHIP+r'$')
LIST=re.compile(r'^(?:/mfd|/mfds|list (?:my |all )?mfd layouts|(?:which|what) ships have (?:an )?mfd layouts?)$')
HELP_TEXT=('Say or type: "save MFD layout left shields right power" (for the ship you are in, or add "for the Cutlass Black"), '
           '"what\'s my MFD layout", "clear MFD layout", or /mfd to list every saved layout.')


def phrase_of(text):
    if not isinstance(text,str) or len(text)>240 or any(ord(c)<32 for c in text):return ''
    phrase=' '.join(text.strip().casefold().replace('’',"'").rstrip('.?!').split())
    return re.sub(r'^(?:(?:hey |ok |okay )?(?:nexus|copilot|co-pilot)[, ]+)?(?:please |can you |could you |would you |go ahead and )*','',phrase,count=1)


def slot_of(word):
    word=' '.join((word or '').split())
    word={'top left':'upper left','top right':'upper right','bottom left':'lower left','bottom right':'lower right'}.get(word,word)
    return SLOT_WORDS.get(word,word) if word else ''


def page_of(words):
    """Player words -> page label, or '' when they are not a usable page name."""
    words=' '.join(re.sub(r'[^a-z \-]',' ',(words or '').casefold()).split())
    words=re.sub(r'\b(?:page|screen|tab|view|display|mfd|the|my)\b','',words).strip(' -')
    words=' '.join(words.split())
    if not words or len(words)>24:return ''
    return PAGES.get(words) or words[:1].upper()+words[1:]


def parse_spec(spec):
    """"left shields, right power and centre radar" -> {'left':'Shields','right':'Power','centre':'Radar'}. {} if unusable."""
    spec=phrase_of(spec)
    parts=re.split(r'\b('+SLOT_RE+r')\b',spec)
    if len(parts)<3 or parts[0].strip(' ,:;-') not in ('','the','with'):return {}
    layout={}
    for i in range(1,len(parts)-1,2):
        slot=slot_of(parts[i])
        chunk=re.sub(r'^\s*(?:'+SCREEN+r'|side)?\s*(?:on|to|is|shows?|=|:|-)?\s*','',parts[i+1])
        chunk=re.sub(r'(?:,|;|\band\b|\bthen\b|\bwith\b|\bthe\b)+\s*$','',chunk.strip()).strip(' ,;')
        page=page_of(chunk)
        if not page or slot in layout:return {}
        layout[slot]=page
    return layout if 0<len(layout)<=MAX_SLOTS else {}


def ship_key(name):
    """'DRAK_Cutlass_Black' / 'Cutlass Black' -> 'drak cutlass black' / 'cutlass black'."""
    if not isinstance(name,str):return ''
    return ' '.join(re.sub(r'[^a-z0-9]+',' ',name.casefold()).split())[:60]


def friendly(name):
    """Telemetry class names start with a four-letter maker code ('AEGS_Gladius' -> 'Gladius')."""
    if not isinstance(name,str) or not name.strip():return ''
    words=re.split(r'[_\s]+',name.strip())
    if len(words)>1 and re.fullmatch(r'[A-Z]{3,5}',words[0]):words=words[1:]
    return ' '.join(words)[:60]


def find(layouts,ship):
    """(key, entry) of the saved layout for ship, or (None, None). Saved 'cutlass black' matches 'DRAK_Cutlass_Black'."""
    key=ship_key(ship)
    if not key or not layouts:return None,None
    if key in layouts:return key,layouts[key]
    words=set(key.split())
    best=[k for k in layouts if set(k.split())<=words or (len(key)>=4 and words<=set(k.split()))]
    if not best:return None,None
    best.sort(key=lambda k:(-len(set(k.split())&words),len(k)))
    return best[0],layouts[best[0]]


def describe(layout):
    order={s:i for i,s in enumerate(SLOTS)}
    return ', '.join(f'{slot} {page}' for slot,page in sorted(layout.items(),key=lambda kv:order.get(kv[0],99)))


# ---- storage -----------------------------------------------------------------------------------------------------

def layouts_path():
    from .core import DATA
    return Path(DATA)/'mfd-layouts.json'


def clean(raw):
    if not isinstance(raw,dict):return {}
    out={}
    for key,entry in list(raw.items())[:MAX_SHIPS]:
        key=ship_key(key)
        if not key or not isinstance(entry,dict):continue
        label=entry.get('label') if isinstance(entry.get('label'),str) else key
        screens=entry.get('screens')
        if not isinstance(screens,dict):continue
        screens={slot_of(s):page_of(p) for s,p in list(screens.items())[:MAX_SLOTS] if isinstance(s,str) and isinstance(p,str)}
        screens={s:p for s,p in screens.items() if s in SLOTS and p}
        if screens:out[key]={'label':' '.join(label.split())[:60] or key,'screens':screens}
    return out


def load(path=None,*,strict=False):
    """strict: raise OSError when the file exists but can't be read, so a change never saves over the other ships."""
    path=Path(path or layouts_path())
    try:
        with path.open('rb') as stream:raw=stream.read(MAX_FILE+1)
    except FileNotFoundError:return {}
    except OSError:
        if strict:raise
        return {}
    if len(raw)>MAX_FILE:return {}
    try:
        from .core import strict_small_json
        data=strict_small_json(raw.decode('utf-8'))
    except (ValueError,UnicodeDecodeError):return {}
    return clean(data.get('ships') if isinstance(data,dict) and data.get('format')==FORMAT else None)


def save(layouts,path=None):
    from .safe_store import write
    write(path or layouts_path(),json.dumps({'format':FORMAT,'ships':clean(layouts)},indent=1,sort_keys=True),format=FORMAT,limit=MAX_FILE)


# ---- requests ----------------------------------------------------------------------------------------------------

def kind(text):
    """'save' | 'clear' | 'query' | 'list' | 'change' | None. No side effects (lets wake-word phrases through)."""
    phrase=phrase_of(text)
    if not phrase:return None
    if LIST.match(phrase):return 'list'
    if SAVE.match(phrase) or SAVE_LOOSE.match(phrase) and not QUERY.match(phrase):return 'save'
    if CLEAR.match(phrase):return 'clear'
    if QUERY.match(phrase):return 'query'
    match=next((m for p in CHANGE if (m:=p.match(phrase))),None)
    # "switch the display to dark mode" is not about the ship: a bare screen/display needs a side or the word MFD.
    if match and (re.search(r'\bmfds?\b|m f d|m\.f\.d',phrase) or match.groupdict().get('slot')):return 'change'
    return None


def game_has_mfd_actions(catalog):
    return any('mfd' in getattr(a,'name','') or 'screen' in getattr(a,'name','') for a in catalog or ())


def keybind_hint(groups):
    """Short spoken list of the player's MFD keybinds from keybinds.Sheet.groups, or ''."""
    rows=[r for title,section in groups or () if 'mfd' in title.casefold() for r in section]
    rows.sort(key=lambda r:(0 if 'cycle' in r[0].casefold() else 1 if 'select' in r[0].casefold() else 2,r[0]))
    picked=[f'{label}: {inputs[0]}' for label,inputs in rows[:4] if inputs]
    return ('Your MFD keys: '+'; '.join(picked)+'.') if picked else ''


NO_API=('I can\'t switch MFD pages for you: the game doesn\'t offer MFD controls to apps yet, and I never press keys for you.')
NO_KEYS=('In game, look at the screen and click its page tab, or bind the MFD cycle and select actions in Options > Keybindings > MFD.')


def request(text,*,ship='',catalog=(),layouts=None,groups=None,path=None,private=False):
    """Handle an MFD request. Returns (reply, changed_layouts or None) or None when text is not about MFDs.

    ship is the telemetry class name of the ship the player sits in ('' when unknown); groups are keybinds.Sheet.groups.
    Nothing is ever sent to the game from here."""
    what=kind(text)
    if what is None:return None
    phrase=phrase_of(text)
    try:layouts=dict(layouts if layouts is not None else load(path,strict=True))
    except OSError:return 'Your saved MFD layouts are in use by another program. Try again in a moment.',None
    if what=='change':
        if game_has_mfd_actions(catalog):return None
        match=next(m for p in CHANGE if (m:=p.match(phrase)))
        slot=slot_of(match.groupdict().get('slot') or '');page=page_of(match.groupdict().get('page') or '')
        reply=NO_API+' '+(keybind_hint(groups) or NO_KEYS)
        _,entry=find(layouts,ship)
        if entry and page:
            where=[s for s,p in entry['screens'].items() if p==page]
            if where:reply+=f' Your saved layout for the {entry["label"]} has {page} on the {where[0]} MFD.'
        if not entry and ship and page and slot:
            reply+=f' Say "save MFD layout {slot} {page.casefold()}" and I\'ll remind you each time you board the {friendly(ship)}.'
        return reply,None
    if what=='list':
        if not layouts:return 'No MFD layouts saved yet. '+HELP_TEXT,None
        return 'Saved MFD layouts:\n'+'\n'.join(f'{e["label"]}: {describe(e["screens"])}' for _,e in sorted(layouts.items())),None
    match=(SAVE if what=='save' else CLEAR if what=='clear' else QUERY).match(phrase)
    if match is None:return 'I didn\'t catch the screens. Say it like: save MFD layout left shields, right power, centre radar.',None
    named=(match['ship'] or '').strip()
    target=named or ship
    if what=='query':
        _,entry=find(layouts,target)
        if entry:return f'MFD layout for the {entry["label"]}: {describe(entry["screens"])}.',None
        if not target:return ('Which ship? I don\'t see you in one. ' if not layouts else 'Name the ship, for example "MFD layout for the Gladius". ')+HELP_TEXT,None
        return f'No MFD layout saved for the {friendly(target) if not named else named}. '+HELP_TEXT,None
    if not target:return 'Which ship is that for? Board it with telemetry on, or add "for the" and the ship name. '+HELP_TEXT,None
    if what=='clear':
        key,entry=find(layouts,target)
        if not entry:return f'No MFD layout saved for the {named or friendly(target)}.',None
        del layouts[key];return f'MFD layout for the {entry["label"]} cleared.',layouts
    layout=parse_spec(match['spec'])
    if not layout:return 'I didn\'t catch the screens. Say it like: save MFD layout left shields, right power, centre radar.',None
    key,entry=find(layouts,target)
    if key is None:key=ship_key(target)
    if key not in layouts and len(layouts)>=MAX_SHIPS:return f'You already have {MAX_SHIPS} MFD layouts saved. Clear one first.',None
    label=entry['label'] if entry else (named.title() if named else friendly(target))
    layouts[key]={'label':label,'screens':layout}
    return f'Saved. MFD layout for the {label}: {describe(layout)}. I\'ll remind you when you board it.',layouts


def boarding(previous,current,layouts):
    """Reminder text when the player boards a ship with a saved layout, else ''. Advice only: nothing is sent."""
    if not current or ship_key(current)==ship_key(previous):return ''
    _,entry=find(layouts,current)
    return f'Your MFD layout for the {entry["label"]}: {describe(entry["screens"])}.' if entry else ''
