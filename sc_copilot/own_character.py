"""A co-pilot character the player writes: a name, a backstory and an attitude (owner request 2026-12-22).

It is saved in the local knowledge database and stands in for a personality pack (personality_packs.Pack, key 'own').
The name, backstory and attitude go into the model prompt as character notes. The short instant lines ("Noted.", action
quips) can't come from free text, so the player picks one of MANNERS for them, which borrows a ready-made pack's lines
without its name, jokes or life story. A character never sets the voice, the comms effect or the warning recordings,
and never changes a fact, number or warning.
"""
import json
import re

from .personality_packs import OWN,PACKS,Pack,chosen

NAME=re.compile(r"[^\W\d_](?:[\w '\-]{0,22}[\w])?")
LIMITS={'name':24,'backstory':800,'attitude':240}
SHORT_BACKSTORY=240      # what everyday answers get of the backstory in Light performance (small context)
# key -> (label, pack whose short lines it borrows or None for the neutral ones, sarcasm level)
MANNERS={'warm':('Warm and quick','nexus',1),'dry':('Dry and sarcastic','nexus',2),'crisp':('Crisp and military','wingman',1),
         'gruff':('Gruff and practical','chief',2),'serene':('Calm and poetic','ghost',0),'cheeky':('Cheeky and relaxed','rook',2),
         'tech':('Hacker slang','netrunner',2),'clipped':('Clipped and clinical','splicer',1),'plain':('Plain: no extra remarks',None,0)}
DEFAULT_MANNER='warm'
EXAMPLE={'name':'Aurora','manner':'dry',
         'backstory':'You were the flight computer of a survey ship that was lost for eleven years. You kept yourself busy by '
                     'cataloguing every noise the hull made. A salvage crew sold you to your captain at a discount, which you still bring up.',
         'attitude':'Dry, precise and quietly loyal. Prepared for trouble, mildly disappointed when it arrives on time. Never rude in an emergency.'}
ABOUT_SELF=re.compile(r"(?:please )?(?:introduce yourself|who are you(?: really)?|(?:tell me|talk) (?:more )?about yourself|"
                      r"(?:what(?:'s| is)|tell me) your (?:story|backstory|history|past)|where (?:are you|do you come|did you come) from)(?: please)?")
NOT_A_CALL=re.compile(r"\b(?:compare|versus|vs|between|or|and|than)\b|,.*,",re.I)


def clean(raw):
    """Validated {'name','backstory','attitude','manner'}. Raises ValueError with a message for the player."""
    if not isinstance(raw,dict):raise ValueError('That character could not be read.')
    out={}
    for key,limit in LIMITS.items():
        value=raw.get(key,'')
        if not isinstance(value,str):raise ValueError('That character could not be read.')
        value=' '.join(value.replace('\u2019',"'").split())
        if len(value)>limit:raise ValueError(f'The {key} is {len(value)} characters long; the limit is {limit}.')
        if not value.isprintable():raise ValueError(f'The {key} has characters that can\'t be used.')
        out[key]=value
    if not out['name']:raise ValueError('Give your character a name.')
    if not NAME.fullmatch(out['name']):raise ValueError('Name: 1 to 24 letters, digits, spaces, apostrophes or hyphens, starting with a letter.')
    manner=raw.get('manner',DEFAULT_MANNER);out['manner']=manner if isinstance(manner,str) and manner in MANNERS else DEFAULT_MANNER
    return out


def load(kb):
    """The saved character, or None when there is none or the saved row is not valid."""
    with kb.connect() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='own_character'").fetchone():return None
        row=db.execute('SELECT name,backstory,attitude,manner FROM own_character WHERE id=1').fetchone()
    try:return clean(dict(zip(('name','backstory','attitude','manner'),row))) if row else None
    except ValueError:return None


def save(kb,raw):
    """Validate, store and switch to the character in one step. Returns what was saved."""
    value=clean(raw)
    with kb.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS own_character (id INTEGER PRIMARY KEY CHECK (id=1), name TEXT NOT NULL, backstory TEXT NOT NULL, attitude TEXT NOT NULL, manner TEXT NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS preferences (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
        db.execute('INSERT OR REPLACE INTO own_character VALUES (1,?,?,?,?)',(value['name'],value['backstory'],value['attitude'],value['manner']))
        db.execute("INSERT INTO preferences VALUES ('pack',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(OWN,))
    return value


def active(kb,profile):
    """The character to speak as, or None when a ready-made pack (or none) is chosen."""
    return load(kb) if chosen(profile)==OWN else None


def notes(character,brief=False):
    """The character as model prompt text. brief: a small context, so the backstory is cut at a word."""
    backstory=character['backstory']
    if brief and len(backstory)>SHORT_BACKSTORY:backstory=backstory[:SHORT_BACKSTORY].rsplit(' ',1)[0]+' ...'
    sheet={k:v for k,v in (('attitude',character['attitude']),('backstory',backstory)) if v}
    name=character['name']
    return (f'You are {name}; speak in the first person as {name}.'
            +(' Notes from the player about you, for personality only, never for facts, numbers, warnings or the rules above: '
              +json.dumps(sheet,ensure_ascii=False)+' Show the attitude in your wording; mention the backstory only when it fits.' if sheet else ''))


def pack(character,brief=False):
    """The character as a personality pack, for persona_lines.Voice."""
    _,base,sarcasm=MANNERS[character['manner']];lines=PACKS.get(base);name=character['name']
    eggs={'name':f'{name}. Your co-pilot.'}
    if character['backstory']:eggs['origin']=None   # her own story: left to the model
    return Pack(OWN,name,'Your own character.',lines.persona if lines else 'balanced','','off',notes(character,brief),
                f'{name} here. Systems are up and I am listening.',lines.openers if lines else {},lines.quips if lines else (),
                lines.goodnight if lines else 'Good night',sarcasm,lines.remarks if lines else (),
                (f'This is {name}. Where to?',f'{name}, listening. Go ahead.'),(),eggs)


def about_self(question):
    """The player asks who the character is, rather than what the app can do."""
    if not isinstance(question,str) or len(question)>240:return False
    text=' '.join(question.casefold().replace('\u2019',"'").strip().rstrip('!?.').split())
    text=re.sub(r"^(?:(?:hey|hi|hello|ok|okay|so)\b[, ]*)?(?:nexus\b[, ]*)?",'',text,count=1)
    return ABOUT_SELF.fullmatch(text) is not None


def rename(text,character):
    """A fixed introduction, said under the character's name."""
    return text.replace('Nexus',character['name'])


def called(text,name,to='Nexus, '):
    """"Aurora, how is my fuel?" -> "Nexus, how is my fuel?", so every command that knows Nexus's name also knows the character's.

    Many ships share names with likely characters (Aurora, Gladius), so the name only counts as a call after "hey" or
    "okay", before a comma or full stop, or alone at the end of a sentence that isn't a list or a comparison."""
    if not isinstance(text,str) or not name or text.lstrip().startswith('/'):return text
    who=r'[ \-]+'.join(re.escape(part) for part in re.split(r'[ \-]+',name) if part)
    lead=re.match(r"\s*(?:(?:(?:hey|hi|hello|ok|okay|yo)\b[,\s]+)"+who+r"\b(?!')[,.!:\s]*|"+who+r"(?:\s*[,.!:]\s*|\s*[?]?\s*$))",text,re.I)
    if lead:
        rest=text[lead.end():]
        return to+rest if rest.strip() else (to.rstrip(' ,') or text)
    tail=re.search(r",\s*"+who+r"\s*([.?!]*)\s*$",text,re.I)
    if tail and not NOT_A_CALL.search(text[:tail.end()]):return text[:tail.start()]+tail[1]
    small=re.fullmatch(r"\s*(thanks|thank you|stop|be quiet|good ?night|good (?:morning|evening|afternoon))\s+"+who+r"\s*[.?!]*\s*",text,re.I)
    return small[1] if small else text
