"""Crew members the player makes: each with a name, a voice and a job (owner request 2026-12-22, Wingman AI's crew as the example;
ideas only, none of its code). The crew-role planners in crew*.py are something else.

The microphone is always open, so a member answers only when they are called: by name or job ("Mira, ...", "Engineer, ...",
"... , Mira?"), or in a short follow-up right after they spoke. Everything else stays with the ship computer.

Being called changes who says the answer, never what may be done: the words after the name take the same way as any other request,
through the same action gate, limits and confirmations. The player can switch skills off for a member
(crew_skills.py); that only takes things away. Marlow, the traffic controller, is the row with job 'control'; what they may
claim is in controller.py. Pure apart from the local database: nothing here speaks or sends.
"""
import re
from dataclasses import dataclass,replace

from . import controller,crew_skills
from .own_character import called,clean as clean_sheet,pack as own_pack

CONTROL='control'
OTHER='other'
MAX_MEMBERS=200        # a bound on reads, far above any crew
MAX_TITLE=24
RECENT=30              # seconds after a member spoke in which a short follow-up is still for them
# key -> title, other words that call them, what they look after, an example to start from. Only words for a person: "Weapons, shields
# and engines are down" is not a call.
JOBS={
 'engineer':('Engineer',('chief engineer',),'power, shields, coolers, components, damage and repairs',
             {'name':'Mira','manner':'gruff','attitude':'Practical and blunt. Talks about the ship like a patient. Secretly proud when a repair holds.',
              'backstory':'You kept a rusting Caterpillar flying for nine years with parts from three other ships. You can hear a bad cooler through a bulkhead.'}),
 'gunner':('Gunner',(),'weapons, targets, missiles, countermeasures and staying alive in a fight',
           {'name':'Dax','manner':'crisp','attitude':'Short sentences, steady nerves. Explains fighting to beginners without showing off.',
            'backstory':'You flew turret on a militia Redeemer over Pyro. You count your shots out loud and have never forgotten a missed one.'}),
 'navigator':('Navigator',(),'routes, quantum travel, fuel stops, places and how to get there',
              {'name':'Isolde','manner':'serene','attitude':'Calm and curious. Enjoys the long way round, but always knows the short one.',
               'backstory':'You mapped jump lanes for a survey company until it went bankrupt. You still correct its old charts in your free time.'}),
 'quartermaster':('Quartermaster',(),'cargo, trading, prices, stock and what a job really earns',
                  {'name':'Bram','manner':'dry','attitude':'Dry and careful with money. Suspicious of every bargain, generous with friends.',
                   'backstory':'You ran a trading post at Levski and were cheated exactly once. You know the price of everything twice over.'}),
 'medic':('Medic',('doctor',),'injuries, medical gear, food, water, air and staying alive on foot',
          {'name':'Sanna','manner':'warm','attitude':'Kind and direct. Teases patients who should have come sooner.',
           'backstory':'You patched up miners on Daymar with too few supplies. You learned to stay calm because somebody had to.'}),
 'first officer':('First officer',('number one',),'plans, priorities, missions and what to do next',
                  {'name':'Teague','manner':'crisp','attitude':'Organized and loyal. Says plainly when a plan is bad, then helps with it anyway.',
                   'backstory':'You left the UEE Navy after a disagreement about orders. You have run every ship since as if the admiral might visit.'}),
 'science officer':('Science officer',(),'history, alien species, star systems, creatures and curious places',
                    {'name':'Lumen','manner':'tech','attitude':'Endlessly curious. Says clearly what is known and what is only a rumor.',
                     'backstory':'You were banned from two university archives for borrowing without asking. You have a theory about every ruin.'}),
 OTHER:('Something else',(),'',{})}
RESERVED=frozenset(('nexus','copilot','co-pilot','computer','control','controller','tower','atc','traffic control','stop','cancel','confirm','yes','no','okay','ok','hey','hello','thanks'))
LOOSE=(r"(?=(?:what|which|where|when|why|how|who|whose|can|could|should|would|do|does|am|are|tell|give|show|turn|switch|set|open|close|raise|lower|lock|unlock|start|stop|check|plan|find|"
       r"compare|recommend|explain|describe|remind|request|put|retract|extend|deploy|fire|target|scan|spool|report|power|thanks|thank|say|repeat|introduce)(?:'?s|'?re)?\b)")
STILL=re.compile(r"(?:and|but|also|what about|how about|why|how so|how come|which one|are you sure|is that|yes|yeah|yep|no|nope|confirm action|cancel action)\b",re.I)
ROSTER=re.compile(r"(?:nexus[, ]+)?(?:who(?:'s| is| are|'re) (?:on|in|part of) (?:the|my|our) crew|(?:list|name) (?:the|my|our) crew(?: members)?|crew roll ?call|who do i have on (?:board|(?:the|my) crew)|who(?:'s| is) (?:on (?:duty|board)|aboard)|who are my crew(?: members)?|introduce (?:the|my|our|your) crew)")
MARK='\x1f'


@dataclass(frozen=True)
class Member:
    name:str
    job:str
    voice:str
    title:str=''
    backstory:str=''
    attitude:str=''
    manner:str='warm'
    enabled:bool=True
    id:int=0
    off:tuple=()          # the skills the player switched off (crew_skills.SKILLS)
    loose:bool=False      # the name is not also a ship's, so "Mira how ..." without a pause is a call too

    @property
    def control(self):return self.job==CONTROL

    @property
    def role(self):return 'traffic controller' if self.control else (self.title if self.job==OTHER else JOBS[self.job][0]).lower()

    @property
    def words(self):
        """What they are called by, the name first."""
        return (self.name,)+(('Control','Tower','ATC') if self.control else (self.title,) if self.job==OTHER else (JOBS[self.job][0],)+JOBS[self.job][1])

    def sheet(self):
        """What core.answer needs to answer as them."""
        return {'name':self.name,'manner':self.manner,'backstory':self.backstory,'attitude':self.attitude,'job':self.job,'title':self.role,
                **({'skills':crew_skills.left(self.off)} if self.off else {})}


def marlow(voice=controller.VOICE,enabled=True):
    sheet=controller.CHARACTER
    return Member(sheet['name'],CONTROL,voice,backstory=sheet['backstory'],attitude=sheet['attitude'],manner=sheet['manner'],enabled=enabled)


def clean(raw):
    """A validated Member. Raises ValueError with a message for the player."""
    from .kokoro_voice import VOICES,current
    sheet=clean_sheet(raw);job=raw.get('job');voice=current(raw.get('voice'));title=raw.get('title','')
    if not isinstance(job,str) or job!=CONTROL and job not in JOBS:raise ValueError('Pick a job.')
    if not isinstance(voice,str) or voice not in VOICES:raise ValueError('Pick a voice.')
    title=' '.join(title.replace('\u2019',"'").split()) if isinstance(title,str) and job==OTHER else ''
    if job==OTHER:
        from .own_character import NAME
        if not NAME.fullmatch(title) or len(title)>MAX_TITLE:raise ValueError(f'Write the job in 1 to {MAX_TITLE} letters, digits, spaces, apostrophes or hyphens, for example Bounty hunter.')
    return Member(job=job,voice=voice,title=title,enabled=raw.get('enabled') is not False,off=crew_skills.clean(raw.get('off')),**sheet)


def folded(word):return ' '.join(re.split(r'[ \-]+',word.casefold()))


def check(member,others,computer=''):
    """Raise ValueError when a call could mean two of the crew. others: the other members; computer: the ship computer's own name."""
    taken={folded(w):'the ship computer or a command' for w in RESERVED}
    if computer:taken[folded(computer)]='your ship computer'
    for key,(title,words,_,_) in JOBS.items():
        if key!=OTHER:taken.update((folded(w),f'the job {title.lower()}') for w in (title,)+words)
    names={folded(o.name):o.name for o in others if o.id!=member.id or o.control!=member.control}
    for word in (member.name,)+((member.title,) if member.job==OTHER else ()):
        key=folded(word)
        if key in names:raise ValueError(f'{names[key]} is already on your crew. Pick another name, so it is clear who you mean.')
        if word==member.name and any(o.job==OTHER and folded(o.title)==key for o in others if o.id!=member.id):raise ValueError(f'"{word}" is already a job on your crew. Pick another name, so it is clear who you mean.')
        if key in taken:raise ValueError(f'"{word}" already means {taken[key]}. Pick another, so it is clear who you mean.')
    if member.job==OTHER and folded(member.name)==folded(member.title):raise ValueError('The name and the job are the same. Change one of them.')
    if member.control:return
    if folded(member.name)==folded(controller.CHARACTER['name']):raise ValueError('Marlow is the traffic controller. Pick another name, so it is clear who you mean.')


COLUMNS=('id','name','job','title','voice','enabled','backstory','attitude','manner','off')


def _row(row):
    raw=dict(zip(COLUMNS,row));raw['enabled']=bool(raw['enabled'])
    try:return replace(clean(raw),id=raw['id'])
    except (ValueError,TypeError):return None       # a damaged row is left out, not guessed at


def _columns(db):
    """What to select. A crew saved before 2026-12-22 has no column for switched-off skills; then nothing is off."""
    return ','.join(COLUMNS if any(row[1]=='off' for row in db.execute('PRAGMA table_info(crew_members)')) else COLUMNS[:-1])


def _exists(db):return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='crew_members'").fetchone() is not None


def load(kb):
    """Everyone the player made or changed, oldest first. The row with job 'control' is their version of the traffic controller."""
    with kb.connect() as db:
        rows=db.execute(f"SELECT {_columns(db)} FROM crew_members ORDER BY id LIMIT ?",(MAX_MEMBERS+1,)).fetchall() if _exists(db) else []
    return [m for m in map(_row,rows) if m is not None]


def save(kb,member,computer=''):
    """Add a member (id 0) or replace one, after checking that nobody else answers to the same name. Returns what was saved."""
    with kb.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS crew_members (id INTEGER PRIMARY KEY, name TEXT NOT NULL, job TEXT NOT NULL, title TEXT NOT NULL, voice TEXT NOT NULL, '
                   'enabled INTEGER NOT NULL, backstory TEXT NOT NULL, attitude TEXT NOT NULL, manner TEXT NOT NULL, off TEXT NOT NULL DEFAULT \'\')')
        if 'off' not in _columns(db).split(','):db.execute("ALTER TABLE crew_members ADD COLUMN off TEXT NOT NULL DEFAULT ''")
        others=[m for m in map(_row,db.execute(f"SELECT {','.join(COLUMNS)} FROM crew_members ORDER BY id LIMIT ?",(MAX_MEMBERS+1,))) if m is not None]
        check(member,others,computer)
        if member.control:member=replace(member,id=next((m.id for m in others if m.control),0))
        if not member.id and len(others)>=MAX_MEMBERS:raise ValueError(f'The crew is full at {MAX_MEMBERS}.')
        values=(member.name,member.job,member.title,member.voice,int(member.enabled),member.backstory,member.attitude,member.manner,','.join(member.off))
        ident=db.execute(f"INSERT OR REPLACE INTO crew_members ({','.join(COLUMNS)}) VALUES (?,?,?,?,?,?,?,?,?,?)",(member.id or None,)+values).lastrowid
    return replace(member,id=ident)


def delete(kb,ident):
    with kb.connect() as db:
        if _exists(db):db.execute('DELETE FROM crew_members WHERE id=?',(ident,))


# Who is meant -------------------------------------------------------------------------------------------------------
def address(text,crew):
    """(the words for them, the member) when one of the crew is called, else (text, None). Names go before jobs; with two in one job, the first on duty answers."""
    if not isinstance(text,str) or len(text)>33000 or text.lstrip().startswith('/') or any(ord(c)<32 for c in text):return text,None
    on=[m for m in crew if m.enabled and not m.control]
    for member,word,name in [(m,m.name,True) for m in on]+[(m,w,False) for m in on for w in m.words[1:]]:
        said=called(text,word,MARK+', ')
        if said!=text:return said.lstrip(MARK+', '),member
        if name and member.loose:
            loose=re.match(r"\s*"+r'[ \-]+'.join(map(re.escape,re.split(r'[ \-]+',word)))+r"\s+"+LOOSE,text,re.I)
            if loose:return text[loose.end():],member
    return text,None


def still(text):
    """A short follow-up that belongs to whoever just answered: "and the shields?", "why?"."""
    return isinstance(text,str) and len(text)<=120 and STILL.match(text.strip()) is not None


def roster_asked(text):
    return isinstance(text,str) and len(text)<=120 and ROSTER.fullmatch(' '.join(text.casefold().replace('\u2019',"'").rstrip('?.! ').split())) is not None


def roster(crew):
    on=[m for m in crew if m.enabled]
    if not on:return 'Just me for now. Add someone in Settings, Crew.'
    people=[f'{m.name}, {m.role}' for m in on]
    return 'On duty: '+'; '.join(people)+'. Call them by name or job.'


# What they say ------------------------------------------------------------------------------------------------------
def small_talk(member,text,recent=False):
    """'hello', 'who', 'thanks' or 'again' when the words need no model, else None."""
    phrase=controller.FILLER.sub('',' '.join(text.casefold().replace('\u2019',"'").rstrip('?.! ').split()),count=1)
    for kind,pattern in (('hello',controller.HELLO),('who',controller.WHO),('thanks',controller.THANKS),('again',controller.AGAIN)):
        if pattern.fullmatch(phrase):
            if kind=='who' and member.backstory and 'yourself' in phrase:return None       # their story: left to the model
            return kind
    return None


def small_answer(member,kind,turn,last='',callsign=''):
    end=', '+callsign if callsign else ''
    if kind=='again':return last or 'Nothing to repeat yet. Go ahead.'
    if kind=='who':return f'{member.name}, your {member.role}.'
    lines={'hello':(f'{member.name} here. Go ahead{end}.',f'Listening{end}.',f'Right here{end}. What do you need?'),'thanks':(f'Any time{end}.',f'Glad to help{end}.')}[kind]
    return lines[turn%len(lines)]


def pack(sheet,brief=False):
    """One of the crew as a personality pack, for core.answer and the instant lines."""
    if sheet.get('job',CONTROL)==CONTROL:return controller.pack(sheet,brief)
    made=own_pack(sheet,brief);focus=JOBS.get(sheet['job'],('',(),''))[2]
    rule=(f" You are the {sheet['title']} on the player's ship, one of the crew; the ship computer is someone else."
          +(f' You look after {focus}; answer from that side, and still answer briefly when asked about something else.' if focus else ' Answer from the side of your job when it fits.')
          +' Never say that you did, requested or arranged something.')
    return replace(made,tone=made.tone+rule,eggs={**made.eggs,'name':f"{sheet['name']}. Your {sheet['title']}."})


def spare_voice(member,crew,computer):
    """Their voice, or the first free one when the ship computer already speaks with it: the two must be told apart."""
    if member.voice!=computer:return member.voice
    if member.control:return controller.SPARE if member.voice==controller.VOICE else controller.VOICE
    from .kokoro_voice import VOICES
    used={m.voice for m in crew}|{computer}
    return next((v for v in VOICES if v not in used),next(v for v in VOICES if v!=computer))
