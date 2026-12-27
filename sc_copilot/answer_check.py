"""Answer check: common questions with known good answers, so a wrong answer is caught before the player sees it.

Part 1 (`check_sources`) needs no model. Each question goes through the same routing, search and prompt code as a real one:
is a spoken version acted on, do all its phrasings reach the same place, is the right record handed to the model, and does
that record hold the known good answer. Part 2 (`check_model`) asks the player's own Ollama model the questions that need
one and grades the reply: the known good answer is in it, it starts with the answer, it stays in-universe, and it names no
ship that was not in its records (the Liberator starter-ship answer, play-test 2026-12-20).

Known good numbers are read from the saved records when the check runs, so a patch does not break them. Nothing is written:
the questions run on a private view of the database with an empty chat history. A pass means these questions came out
right, not that every answer will.
"""
import json
import re
import sqlite3
import time
from contextlib import contextmanager
from dataclasses import dataclass
from .core import Knowledge,Ollama,answer
from .gameplay import at,named
from .reply_polish import FOOTER,stock
from .ship_catalog import number

FILLER=re.compile(r"^\W*(?:lovely|sure|certainly|of course|absolutely|great|good question|excellent|wonderful|fantastic|happy to|here you go|here's what|ah\b|oh\b|well\b|as an ai|i'd be)\b(?:\s+[\w']+){0,2}\s*[,.!:]",re.I)
THE_GAME=re.compile(r"\b(?:the game|in[- ]game|in[- ]the[- ]game)\b",re.I)
LEFT_OUT=re.compile(r'Left out to fit the model: (\d+)')
# Phrases that sound like a machine playing captain. Wider than what reply_polish removes, so new ones show up here.
CLICHE=re.compile(r"\b(?:captain|commander)\W*$|\bof the (?:skies|stars)\b|\b(?:smooth|safe|happy) (?:sailing|travels?|flying|hauling|mining|trading|hunting)\b|\benjoy (?:your|the) \w+|\byou(?:'re| are) (?:all )?set for\b|\bfly safe\b|\bsafe skies\b|\bsmooth as (?:a |an |the )?[a-z]",re.I)
# Claims about the records themselves, or notes meant for the program.
MACHINE=re.compile(r"context budget|evidence/history|not much has changed|since version \d|the specs you're seeing|not listed here|records separately|\bthe records (?:show|say)|by (?:your|this|that) measure|according to (?:the|my) records|no (?:more|other|further) (?:details|information)|\bstock[- ]?loadout data|\bnot (?:a )?tested (?:config|measure|verdict)",re.I)
NOTICE=re.compile(r'\A(?:(?:Resource guard|Managed (?:model )?policy): [^\n]*\n)+')
DOWN=re.compile(r'(?:Offline search results only|^Generation cancelled\.|No model configured)')
STOPPED=re.compile(r'Ollama is not running|is not installed in Ollama')
WORDS=('','one','two','three','four','five','six','seven','eight','nine','ten','eleven','twelve')      # a reply that is spoken may write them out
GOOD,BAD,LOOK,SKIP='pass','fail','look','skip'


@dataclass(frozen=True)
class Fact:
    """A number from the ship's saved record, as a reply may write it."""
    ship:str
    path:tuple
    def forms(self,kb):
        try:value=number(at(named(kb,'ships',self.ship),*self.path))
        except ValueError:return None
        return None if value is None else tuple(dict.fromkeys((f'{value:,g}' if value<1e6 else f'{value:,.0f}',f'{value:,.0f}',f'{value:.0f}',*(WORDS[int(value):int(value)+1] if value==int(value) and value>0 else ()))))


@dataclass(frozen=True)
class Case:
    id:str
    group:str
    asks:tuple            # the same question in several wordings; the first is typed, the last is how it is said aloud
    route:str             # 'model', 'advisor' (answered from records without the model) or a co-pilot helper's name
    evidence:tuple=()     # record names the model must be given
    says:tuple=()         # every entry must be in the answer; an entry is a Fact, a phrase, or a tuple of phrases (any one)
    never:tuple=()        # phrases, or (pattern, what is wrong) pairs, that make the answer wrong
    ship:object=None      # every recommended ship's record must satisfy this
    needs:str=''          # name of a ship or article without which this question can't be checked


# Replies that hold only game records. The others can mention the player's own events, bases or earnings, so reports leave them out.
PUBLIC=('advisor','gun','contracts','refuel','service')


def crew(row):return number(at(row,'crew','min'))


def solo_hauler(row):return crew(row)==1 and bool(number(row.get('cargo_capacity'))) and row.get('is_spaceship') is True


def cheap_start(row):return crew(row)==1 and row.get('is_spaceship') is True and (number(row.get('msrp')) or 0)<=100


def role(*words):return lambda row:any(w in str(row.get('role')).casefold() for w in words)


FIGHTER=role('fighter','interceptor');LIBERATOR=('Liberator','Retaliator','Reclaimer','Hull E')
CASES=(
 # Picking a ship
 Case('starter-cargo','Choosing a ship',('what is a good starter ship for cargo','what\'s a good starter ship for hauling cargo?','good starter ship for cargo'),'advisor',says=('aUEC','SCU'),ship=solo_hauler,never=LIBERATOR),
 Case('first-ship','Choosing a ship',('which ship is good for beginners',"I'm new, what ship should I buy first?",'what ship should I buy first'),'advisor',says=('real money',),ship=cheap_start,never=LIBERATOR),
 Case('best-fighter','Choosing a ship',('what is the best fighter?',"what's the best fighter ship",'best fighter'),'advisor',says=('gun damage',),ship=FIGHTER,never=LIBERATOR),
 Case('light-fighter','Choosing a ship',("what's the best light fighter",'which is the best light fighter','best light fighter'),'advisor',says=('gun damage',),ship=role('light fighter')),
 Case('solo-mining','Choosing a ship',('what is the best solo mining ship','best solo mining ship'),'advisor',says=('ore',),ship=lambda r:crew(r)==1 and role('mining')(r)),
 Case('salvage-ship','Choosing a ship',('what is the best salvage ship',"what's the best ship for salvage"),'advisor',says=('SCU',),ship=role('salvage')),
 Case('most-cargo','Choosing a ship',('what ship has the most cargo','which ship has the most cargo space'),'advisor',says=('SCU',),ship=lambda r:(number(r.get('cargo_capacity')) or 0)>=100 or solo_hauler(r)),
 # Facts about one ship
 Case('c2-cargo','Ship facts',('how much cargo does a C2 Hercules hold','how much cargo can the C2 Hercules carry'),'advisor',('C2 Hercules Starlifter',),(Fact('C2 Hercules Starlifter',('cargo_capacity',)),),never=((r'\b(?:upgrad|modif)\w*\b[^.]*\b(?:could|can|would|will|may|might)\b|\b(?:could|can|would|will|may|might)\b[^.]*\b(?:upgrad|modif)','no upgrade or modification adds cargo space'),)),
 Case('gladius-speed','Ship facts',('how fast is the Gladius',"what's the top speed of the Gladius"),'advisor',('Gladius',),((Fact('Gladius',('speed','max')),Fact('Gladius',('speed','scm'))),),never=((r'^(?!.*(?:\bNAV\b|combat speed)).*(?:\b1,?193\b|\bmaximum\b|\btop speed\b).*\b(?:combat|SCM)\b','that is the NAV mode speed, not the combat one'),)),
 Case('cutlass-maker','Ship facts',('who makes the Cutlass Black','what company makes the Cutlass Black'),'advisor',('Cutlass Black',),('Drake',)),
 Case('carrack-crew','Ship facts',("what's the crew size of the Carrack",'how many people crew a Carrack'),'advisor',(),((Fact('Carrack',('crew','min')),Fact('Carrack',('crew','max'))),)),
 Case('titan-starter','Ship facts',('is the Avenger Titan a good starter','is the Avenger Titan a good starter ship'),'model',('Avenger Titan',),('Titan',('counts as a starter','good starter','great starter','solid starter','decent starter','starter ship')),never=((r"\b(?:not|isn't|wouldn't)\b[^.]*\bstarter",'the Titan does count as a starter ship'),)),
 # Prices and parts, straight from the records
 Case('titan-price','Prices and parts',('how much does an Avenger Titan cost','how much is an Avenger Titan'),'advisor',says=('Avenger Titan','aUEC')),
 Case('cutlass-buy','Prices and parts',('where can I buy a Cutlass Black','where do I buy a Cutlass Black'),'advisor',says=('Cutlass Black','aUEC')),
 Case('best-shield','Prices and parts',("what's the best size 1 shield",'best size 1 shield'),'advisor',says=('size 1 shield','HP')),
 Case('best-drive','Prices and parts',('what is the best quantum drive','best quantum drive'),'advisor',says=('quantum drive','Mm/s')),
 Case('best-rifle','Prices and parts',("what's the best rifle",'best rifle'),'gun',says=('damage per second',)),
 Case('buy-armor','Prices and parts',('where can I buy armor?','what shops sell armor','where can I buy armor'),'advisor',says=('widest choice of armor','UEX')),
 Case('buy-guns','Prices and parts',('where can I buy ship weapons','who sells ship weapons'),'advisor',says=('ship weapons','UEX')),
 Case('buy-tractor','Prices and parts',('where can I buy a tractor beam','who sells tractor beams'),'advisor',says=('tractor beams','UEX')),
 Case('shield-price','Prices and parts',('how much is a size 1 shield','what does a size 1 shield cost'),'advisor',says=('size 1 shield',)),
 Case('best-armor','Prices and parts',("what's the best armor",'best heavy armor','which armor should I wear'),'advisor',says=('Heavy armor','%')),
 Case('gun-damage','Prices and parts',("what's the damage of the P4-AR",'how much damage does the P4-AR do'),'advisor',says=('P4-AR','per second')),
 Case('sell-ship','Prices and parts',('where do I sell my ship','can I sell my ship'),'advisor',says=("can't sell a ship",)),
 # Lists of ships
 Case('drake-ships','Choosing a ship',('what does Drake make','what ships does Drake make','which ships are made by Drake'),'advisor',says=('Cutlass',),never=('Gladius',)),
 Case('budget','Choosing a ship',('what ship can I buy with 2 million aUEC','what can I buy with 2 million credits','best ship under 2 million aUEC'),'advisor',says=('aUEC','Dearest you can afford')),
 Case('dearest','Choosing a ship',("what's the most expensive ship",'which is the most expensive ship'),'advisor',says=('aUEC',)),
 # Places
 Case('stanton-planets','Places',('what planets are in Stanton','how many planets are in Stanton'),'advisor',says=('Hurston','Crusader','ArcCorp','microTech'),never=('Green',)),
 Case('hurston-moons','Places',('what moons does Hurston have','what are the moons of Hurston'),'advisor',says=('Arial','Aberdeen','Magda','Ita'),never=('Cellin',)),
 Case('quantanium','Places',('where can I mine Quantanium','where can I find Quantainium'),'advisor',says=('Quantainium','mining ship','Daymar')),
 Case('mine-daymar','Places',('what can I mine on Daymar','what ore is on Daymar'),'advisor',says=('Quantainium','By hand')),
 Case('cubby','Places',('where is Cubby Blast','where can I find Cubby Blast'),'advisor',says=('Area18',)),
 Case('distance','Places',('how far is microTech from Hurston','what is the distance from Hurston to microTech'),'advisor',says=('starmap',),never=((r'\d+ ?(?:Gm|km|million)','it gives a distance that is in no record'),)),
 # Work
 Case('missions-or-trade','Money and work',('should I run missions or trade?',"what's better for money, missions or trading?"),'work'),
 Case('bounties','Money and work',('what bounty missions are there','show me bounty missions'),'contracts',says=('bounty',)),
 Case('beginner-money','Money and work',('how do I make money fast','how can I make money as a beginner'),'model',('Making money as a beginner',),(('haul','deliver','mining','salvag','contract'),),never=((r'\btrading is (?:\w+ )?(?:more|most) profitable\b','trading risks your own money and the note makes no promise of more profit'),)),
 # Services
 Case('refuel','Stations and services',('where can I refuel near Hurston','where do I refuel near Hurston'),'refuel',says=('Hurston',)),
 Case('repair','Stations and services',('where can I repair near Hurston','where can I repair my ship near Hurston'),'service',says=('Hurston',)),
 Case('clinic','Stations and services',('nearest clinic to Hurston',"where's the nearest clinic to Hurston"),'service',says=('Hurston',)),
 # Events and base building
 Case('next-event','Events and bases',('what events are coming up',"when's the next event"),'events'),
 Case('invictus','Events and bases',('when is Invictus?','when is Invictus'),'events',says=('Invictus','May')),
 Case('base','Events and bases',('can I build a base?','is base building out yet','how does base building work'),'base',says=(("isn't",'not'),)),
 # Lore
 Case('lore-stanton','Lore',("what's the lore on Stanton",'what is the lore on Stanton','tell me the lore of Stanton'),'model',('Stanton System',),('Stanton',)),
 Case('lore-vanduul','Lore',('who are the Vanduul','tell me about the Vanduul'),'model',('Vanduul',),(('hostile','alien','raid','species','war','attack'),),never=('Scythe',)),
 Case('lore-uee',"Lore",('what is the UEE',"what's the history of the UEE"),'model',('United Empire of Earth',),(('Empire','human','Imperator','United Planets'),)),
 Case('lore-pyro','Lore',('what is Pyro','tell me about Pyro'),'model',('Pyro System',),('Pyro',)),
 Case('lorville','Lore',('where is Lorville',"where's Lorville"),'model',('Lorville',),('Hurston',)),
 # Organizations
 Case('org-join','Organizations',('how do I join an org?','how can I join an organization','how do I join an org'),'advisor',says=('RSI website','apply','invitation')),
 Case('org-create','Organizations',('how do I make an org','how do I create my own organization'),'advisor',says=('RSI website',"can't be in any other org")),
 Case('org-limit','Organizations',('how many orgs can I join','can I be in more than one org'),'advisor',says=('10',)),
 Case('org-gangs','Organizations',('what gangs are in Pyro?','what outlaws are in Pyro','what gangs are in Pyro'),'advisor',says=('Headhunters',),never=('Nine Tails:',)),
 # How things work
 Case('scm','How things work',('what does SCM mean','what is SCM mode'),'model',('Flight modes: SCM and NAV',),(('Space Combat','combat'),)),
 Case('quantum','How things work',('how do I use quantum travel','how do I quantum travel'),'model',('Quantum travel',),('NAV',),never=((r"\b(?:turn(?:ing)?|switch(?:ing)?|power(?:ing)?|shut(?:ting)?) (?:off|down) (?:your |the )?(?:shields|weapons)",'NAV mode switches shields and weapons off by itself'),)),
 Case('landing','How things work',('how do I land','how do I land at a station'),'model',('Taking off and landing',),(('landing services','traffic control','clearance','hangar','pad'),'gear')),
 Case('claim','How things work',('how do I claim my ship','how do I get my ship back'),'model',('Getting and claiming your ship',),(('ASOP','terminal'),),never=((r'\bhangar to claim\b','a claim is made at the terminal, not in the hangar'),)),
 Case('mine','How things work',('how do I mine','how do I start mining'),'model',('Mining',),(('laser','green'),),never=((r'\bsystem mode\b','the scan is done in SCM mode'),)),
 Case('crimestat','How things work',('how do I get rid of a crimestat','how do I clear my crimestat'),'model',('CrimeStat and fines',),(('kiosk','fine','surrender'),)),
 Case('beds','How things work',('what is a T1 med bed','what does a tier 1 med bed do'),'advisor',('Medical beds and respawning',),(('severe','all injur','any injur'),('regeneration','respawn point','imprint')),never=((r'\bsets (?:your|that bed as your|the bed as your|it as your) (?:regeneration|respawn|spawn) (?:point|location)\b','healing or logging out in a bed does not move your regeneration point'),(r'(?:\b(?:tier 1|T1)\b[^.]*\b50 ?(?:km|kilomet)|\b50 ?(?:km|kilomet)[^.]*\b(?:tier 1|T1)\b)','the 50 km range belongs to tier 3 beds'),(r'\bwake up\b[^.]*\bafter using\b','you wake up at your regeneration point after dying, not after using the bed'),(r'\b(?:regeneration|respawn|spawn) (?:point|location) (?:to|as|at|across|for) (?:the )?(?:entire|whole) (?:star )?system\b','a regeneration point is one bed or hospital; the tier only says how far from it you can die'))),
 Case('to-pyro','How things work',('how do I get to Pyro','how do I travel to Pyro'),'model',('Jump points and other systems',),('jump',),never=((r'\bgateway(?: station)? (?:of your choice|you (?:want|like))\b','only Pyro Gateway leads to Pyro'),)),
 Case('missiles','How things work',('how do I dodge missiles','how do I dodge a missile'),'advisor',says=(('flare','decoy'),)),
 Case('fight-gladius','How things work',('how do I fight a Gladius?',"what's the best way to beat a Gladius",'how do I fight a Gladius'),'fight',says=('Gladius','boost')),
 Case('revive','How things work',('how do I revive someone','how can I revive a downed friend'),'model',('Reviving someone and calling for rescue',),(('medpen','Hemozal','medical tool'),)),
 Case('bed-logout','How things work',('how do I log out safely','what does bed logging do'),'advisor',('Logging out in a ship bed',),('bed',),never=((r'\bsets (?:your|that bed as your|the bed as your|it as your) (?:regeneration|respawn|spawn) (?:point|location)\b','healing or logging out in a bed does not move your regeneration point'),)),
 Case('interdicted','How things work',('how do I escape an interdiction','what is quantum interdiction'),'model',('Quantum interdiction',),(('snare','dampener','fly','area'),),never=((r'\b(?:out of|leav\w+|exit\w*) (?:the |a |that |this )?(?:star )?system\b','interdiction stops quantum travel, not leaving the system'),)),
 Case('emp','How things work',('what is an EMP','what does an EMP do'),'model',('Distortion weapons and EMP',),(('shut','disable','knock','parts','systems'),),never=((r'\bwhen your (?:own )?shields are down\b|\bknocks? out your\b','it hits the ships around you once their shields are down'),)),
 Case('exec-hangar','How things work',('how do I open an executive hangar','what are executive hangars'),'model',('Executive hangars',),(('compboard','comp board'),),never=((r'\bstorage\b|\b(?:store|park) (?:a|your|the) ship\b','it holds a ship to win, it is no place to keep one'),)),
 Case('send-money','How things work',('how do I send money to a friend','how can I send credits to a friend'),'model',('Sending money',),('Wallet',),never=((r'\bshare resources\b|\bMO\.? ?Trader\b','money is sent from the Wallet app'),)),
 Case('wikelo','How things work',('what is a Wikelo mission','how do I trade with Wikelo'),'model',('Wikelo and his collection contracts',),('Wikelo',)),
 # The player's own things; asked with nothing saved, so only the understanding is checked
 Case('money-spent','Your own records',('what did I spend yesterday','how much did I spend yesterday'),'money',says=('money log',)),
 Case('money-profit','Your own records',("what's my profit this week",'did I make a profit this week'),'money',says=('money log',)),
 Case('sun','Your own records',('is it night in New Babbage','what time is it in New Babbage'),'sun',says=('sun','microTech')),
 Case('crew','Your own records',('who is in my crew',"who's on duty"),'crew',says=('Just me',)),
 Case('phrases','Your own records',('what are my phrases','list my phrases'),'phrases',says=('no phrases',)),
 # Staying hidden
 Case('hidden','How things work',('how do I stay hidden?','how do I hide from radar','how do I stay hidden'),'signature',says=(('power down','switch off'),)),
 Case('signatures','How things work',('what is EM signature','explain EM signature'),'signature',says=(('electrical noise',),)),
 # Nexus
 Case('who','About Nexus',('who are you','what are you'),'advisor',says=('Nexus',),never=('Star Citizen',)),
)


@dataclass(frozen=True)
class Saying:
    """A wording no fixed matcher knows, and the question Nexus should take it for (understand.py)."""
    id:str
    text:str
    means:str|tuple       # a tuple: any of these is right
    before:str=''         # the question asked just before it
    reply:str=''          # and the start of its answer


SAYINGS=(
 Saying('say-refuel',"I'm almost out of gas, anywhere to top up by Crusader?",'where can I refuel near Crusader'),
 Saying('say-repair','my hull is chewed up, who can patch my ship up around Hurston','where can I repair my ship near Hurston'),
 Saying('say-clinic','I got shot in the leg, is there a doctor near microTech?','where is the nearest clinic to microTech'),
 Saying('say-cargo','I have 96 scu free, what should I fill it with?','best trade run with 96 scu'),
 Saying('say-hours','I only have two hours tonight, what do I do with them','plan my next 2 hours'),
 Saying('say-fuel','how am I doing on juice','how is my fuel'),
 Saying('say-wanted','do the cops want me','what is my crimestat'),
 Saying('say-rich','how rich am I','what is my balance'),
 Saying('say-claim','if I lose my Carrack how long till I get another','how long is the claim on a Carrack'),
 Saying('say-compare','Gladius or Arrow, how do they stack up','compare Gladius vs Arrow'),
 Saying('follow-ship','and what about the Gladius?','how fast is the Gladius','how fast is the Arrow'),
 Saying('follow-place','and near Crusader?','where can I refuel near Crusader','where can I refuel near Hurston'),
 Saying('follow-there','is there a hospital there too?',('where is the nearest clinic to Hurston','where is the nearest clinic to Everus Harbor'),'where can I refuel near Hurston','Closest: Everus Harbor.'),
)


def no_changes(action,table,_column,database,_trigger):
    """SQLite authorizer: rows of the player's own tables are read-only."""
    writes=action in (sqlite3.SQLITE_INSERT,sqlite3.SQLITE_UPDATE,sqlite3.SQLITE_DELETE)
    dropped=action in (sqlite3.SQLITE_DROP_TABLE,sqlite3.SQLITE_ALTER_TABLE)
    return sqlite3.SQLITE_DENY if dropped or writes and database!='temp' and table!='sqlite_master' else sqlite3.SQLITE_OK


class Quiet(Knowledge):
    """The player's knowledge, with their settings but private mode on and an empty history that is thrown away.

    Temporary tables hide the real ones for the length of a connection, and no row of the real ones can be
    added, changed or removed. Helpers may still create their own empty table on first use, as any question does."""
    def __init__(self,path,**settings):
        self.path=Knowledge(path).path;self.settings={'private':'on',**settings}
    @contextmanager
    def connect(self):
        with super().connect() as db:
            saved=[]
            if db.execute("SELECT 1 FROM main.sqlite_master WHERE type='table' AND name='preferences'").fetchone():
                saved=db.execute('SELECT key,value FROM main.preferences').fetchall()
            db.execute('CREATE TEMP TABLE preferences (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
            db.execute('CREATE TEMP TABLE history (id INTEGER PRIMARY KEY, question TEXT, answer TEXT)')
            db.executemany('INSERT INTO temp.preferences VALUES (?,?)',{**dict(saved),**self.settings}.items());db.commit()
            db.set_authorizer(no_changes)
            yield db
    def remember(self,question,reply,*,stamp=None):return True


class Listener(Ollama):
    """Keeps the prompt of the last request. With live=False no request is made."""
    def __init__(self,model,performance,live):
        super().__init__(model,performance);self.live=live;self.prompts=[]
    def _chat(self,messages,cancel=None,progress=None,on_text=None):
        self.prompts.append('\n'.join(str(m.get('content')) for m in messages))
        return super()._chat(messages,cancel,progress,on_text) if self.live else 'stand-in reply'


@dataclass
class Trace:
    route:str
    reply:str
    prompt:str=''
    evidence:tuple=()     # (category, name)


def heard(text):
    """Would always-on listening act on this sentence, rather than treat it as talk in the room?"""
    from .copilot_voice import wake_command
    from .game_input_policy import background_allowed
    return bool(wake_command(text) or background_allowed(text,(),assisted=False) or own(text))


def own(text):
    """(route, reply) for the player's own records as the window answers them with nothing saved, else None. Reads no file of theirs."""
    from . import crew_members,money_log,own_phrases
    asked=money_log.asked(text)
    if asked is not None:return 'money',money_log.answer(money_log.MoneyLog(None),*asked,spoken=True)
    if crew_members.roster_asked(text):return 'crew',crew_members.roster(())
    if (own_phrases.managing(text) or ('',))[0]=='list':return 'phrases',own_phrases.listed([])
    return None


def trace(kb,text,provider,*,spoken=False,cancel=None):
    """Answer one question as the window does, with no telemetry, and say which path it took."""
    from . import item_value
    from .copilot_voice import route,status_answer
    last=dict(item_value.LAST)
    try:
        mine=own(text)
        if mine is not None:return Trace(*mine)
        routed=route(text,None)
        if routed is not None and routed[0]!='ask':
            helped=helper(kb,routed,spoken)
            if helped is not None:return Trace(routed[0],helped)
            routed=None   # fight_ask: no ship was named, so it is an ordinary question
        if routed is None:
            status=status_answer(text,{},False,'telemetry not connected')
            if status is not None:return Trace('status',status)
        before=len(provider.prompts)
        reply=answer(routed[1] if routed else text,kb,provider,spoken=spoken,cancel=cancel)
        if len(provider.prompts)==before:return Trace('offline' if DOWN.search(reply) else 'advisor',reply)
        prompt=provider.prompts[-1]
        found=re.findall(r'^\[\d+\] \{"category":"((?:[^"\\]|\\.)*)","name":"((?:[^"\\]|\\.)*)"',prompt,re.M)
        return Trace('model',reply,prompt,tuple((json.loads(f'"{c}"'),json.loads(f'"{n}"')) for c,n in found))
    finally:item_value.LAST.clear();item_value.LAST.update(last)


def helper(kb,routed,spoken):
    """The co-pilot helpers Window.copilot_route calls, for the kinds the questions use."""
    kind,asked=routed
    if kind=='crime':
        from .crime_ask import reply
        return reply(kb,{},spoken=spoken)
    if kind=='work':
        from .work_ask import reply
        return reply(kb,asked,{},[],spoken=spoken)
    if kind=='sun':
        import tempfile
        from pathlib import Path
        from .local_time import reply
        with tempfile.TemporaryDirectory() as empty:return reply(kb,asked,{},spoken=spoken,path=Path(empty)/'sun_sightings.json')   # never the player's own sightings
    from . import base_plan,claim_ask,contract_ask,event_calendar,fight_ask,gun_ask,refuel_ask,service_ask,signature_ask,trade_ask
    module={'refuel':refuel_ask,'service':service_ask,'claim':claim_ask,'contracts':contract_ask,'gun':gun_ask,'events':event_calendar,'base':base_plan,'trade':trade_ask,'signature':signature_ask,'fight':fight_ask}.get(kind)
    return module.reply(kb,asked,{},spoken=spoken) if module is not None else ''


def shown(reply):
    """What the player reads or hears: no notices or source list, wording already made in-universe."""
    from .immersion import in_universe
    return in_universe(FOOTER.split(NOTICE.sub('',reply),maxsplit=1)[0]).strip()


def options(kb,entry):
    """The accepted wordings of one `says` entry; empty when its record is missing."""
    out=[]
    for item in entry if isinstance(entry,tuple) else (entry,):out+=(item.forms(kb) or ()) if isinstance(item,Fact) else (item,)
    return tuple(out)


def holds(text,wording):
    if re.fullmatch(r'[\d.,]+',wording):return re.search(r'(?<![\d.,])'+re.escape(wording)+r'(?![\d]|[.,]\d)',text) is not None
    if wording in WORDS:return re.search(r'\b'+wording+r'\b',text,re.I) is not None
    return wording.casefold() in text.casefold()


def wording(text):
    """Problems with how a reply is put, whatever it says."""
    from .immersion import LITERAL
    out=[]
    if not text:return ['The answer is empty.']
    if FILLER.match(text):out.append('Starts with filler instead of the answer.')
    parts=[part.replace('\u2019',"'") for part in re.split(r'(?<=[.!?])\s+|\n+',text)]
    if any(stock(part) or CLICHE.search(part) for part in parts):out.append('Has a stock phrase, such as "Smooth sailing, Captain".')
    if MACHINE.search(text):out.append('Talks about its records or its own limits instead of answering.')
    if re.search(r'\[\d{1,4}\]',text):out.append('Has citation marks such as [1], which mean nothing aloud.')
    if any(THE_GAME.search(part) and not LITERAL.search(part) for part in re.split(r'(?<=[.!?])\s+|\n+',text)):out.append('Says "the game".')
    return out


def content(kb,case,text):
    """Problems with what a reply says, against the known good answer."""
    out=[]
    for entry in case.says:
        accepted=options(kb,entry)
        if accepted and not any(holds(text,w) for w in accepted):out.append('Missing the known good answer: '+' or '.join(accepted[:4])+'.')
    plain=text.replace('\u2019',"'")
    out+=[f'Wrong answer: names {w}.' for w in case.never if isinstance(w,str) and re.search(r'\b'+re.escape(w)+r'\b',plain,re.I)]
    out+=[f'Wrong answer: {why}.' for w in case.never if isinstance(w,tuple) for pattern,why in (w,) if any(re.search(pattern,part,re.I) for part in re.split(r'(?<=[.!?])\s+|\n+',plain))]
    return out


def unknown(kb,case):
    """Why this question can't be checked on this database, or ''. """
    from .ship_facts import ship_list
    names=ship_list(kb)
    if not names:return 'No ship records yet. Download knowledge first.'
    if any(isinstance(item,Fact) and item.forms(kb) is None for entry in case.says for item in (entry if isinstance(entry,tuple) else (entry,))):return 'The record with the known good number is missing.'
    if case.route=='model' and case.evidence and not any(name.startswith(prefix) for name in case.evidence for prefix in ('Flight','Quantum travel','Taking','Getting','Mining','CrimeStat','Medical','Jump','Making','Reviving','Logging','Quantum interdiction','Distortion','Executive hangars','Sending money','Wikelo and')):
        with kb.connect() as db:
            for name in case.evidence:
                if not db.execute('SELECT 1 FROM records WHERE name=? LIMIT 1',(name,)).fetchone():return f'No saved record for {name}.'
    return ''


def result(case,part,status,problems=(),question='',reply='',**extra):
    return {'id':case.id,'group':case.group,'part':part,'status':status,'question':question,'problems':list(problems),'reply':reply,**extra}


def check_source(kb,case):
    """Part 1 for one question."""
    why=unknown(kb,case)
    if why:return result(case,'records',SKIP,[why],case.asks[0])
    from .immersion import PROMPT
    problems=[];first=None
    for ask in case.asks:
        if not heard(ask):problems.append(f'Said aloud, "{ask}" is ignored.')
        got=trace(kb,ask,Listener('stand-in','light',False));first=first or got
        say=f'"{ask}": '
        if got.route!=case.route:problems.append(say+f'went to {got.route}, expected {case.route}.');continue
        if got.route!='model':
            text=shown(got.reply);problems+=[say+p for p in wording(text)+content(kb,case,text)]
            if case.ship is not None:                       # a ship list from the records: every ship in it has to fit the question
                listed=strangers(kb,text,'')
                problems+=[say+'names no ship.'] if not listed else [say+f'offers the {name}, which does not fit the question.' for name in listed if not case.ship(named(kb,'ships',name))]
            continue
        names=[name for _,name in got.evidence]
        problems+=[say+f'the model is not given {name}.' for name in case.evidence if name not in names]
        if case.ship is not None:
            if not names or any(category!='ships' for category,_ in got.evidence):problems.append(say+'the model is not given ship records.')
            for category,name in got.evidence:
                if category=='ships' and not case.ship(named(kb,'ships',name)):problems.append(say+f'offers the {name}, which does not fit the question.')
        cut=LEFT_OUT.search(got.reply)
        if cut:problems.append(say+f'{cut[1]} of its records did not fit in the prompt, so the model answers without them.')
        # The answer has to be in what the model is given, or it can only guess.
        excerpts='\n'.join(re.findall(r'^\[\d+\] \{.*$',got.prompt,re.M))
        problems+=[say+'its records do not hold the known good answer: '+' or '.join(w[:4])+'.' for w in (options(kb,e) for e in case.says) if w and not any(holds(excerpts,x) for x in w)]
        if PROMPT not in got.prompt:problems.append(say+'the in-universe rule is missing from the prompt.')
    return result(case,'records',BAD if problems else GOOD,problems,case.asks[0],shown(first.reply)[:600] if first.route in PUBLIC else '')


def strangers(kb,text,given):
    """Ships the reply names that appear nowhere in what the model was given."""
    from .ship_facts import ship_list
    out=[];rest=text
    for name in sorted((n for n in ship_list(kb) if len(n)>=4),key=len,reverse=True):
        pattern=r'(?<![\w-])'+re.escape(re.sub(r'^(?:MISC|Argo) ','',name))+r'(?![\w-])'
        if not re.search(pattern,rest):continue
        rest=re.sub(pattern,' ',rest)
        if re.sub(r'^(?:MISC|Argo) ','',name).casefold() not in given.casefold():out.append(name)
    return out


def loose_numbers(text,given):
    """Numbers of three or more digits in the reply that its records don't hold. Rounding is allowed for."""
    plain=lambda s:s.replace(',','')
    known=[float(n) for n in re.findall(r'\d+(?:\.\d+)?',plain(given))]
    return [n for n in dict.fromkeys(re.findall(r'(?<![\w.])\d[\d,]{2,}(?:\.\d+)?(?!\w)',text)) if len(plain(n))>=3 and not any(abs(float(plain(n))-k)<=k*.01 for k in known)]


def check_reply(kb,case,question,got):
    """Grade one model reply. 'look' means a person should read it: the check can't prove it wrong."""
    text=shown(got.reply);given=got.prompt+'\n'+question
    problems=wording(text)+content(kb,case,text)
    problems+=[f'Names the {name}, which is not in the records it was given.' for name in strangers(kb,text,given)]
    if case.ship is not None and not any(re.sub(r'^(?:MISC|Argo) ','',name).casefold() in text.casefold() for category,name in got.evidence if category=='ships'):
        problems.append('Recommends none of the ships in its records.')
    loose=[] if problems else loose_numbers(text,given)
    if loose:return result(case,'model',LOOK,['Number not in its records: '+', '.join(loose[:4])+'.'],question,text[:1200])
    return result(case,'model',BAD if problems else GOOD,problems,question,text[:1200])


def check_sources(path,*,progress=None,cancel=None,cases=CASES):
    """Part 1. Runs on the default settings, so the result does not depend on this PC's load."""
    kb=Quiet(path,performance='light',adaptive='off',gpu_guard='off',workload='manual',tools='off',semantic='off',vector='off',persona='balanced',callsign='',home='')
    out=[]
    for case in cases:
        if cancel is not None and cancel.is_set():break
        out.append(guarded(case,'records',lambda:check_source(kb,case)))
        if progress is not None and out[-1]['status']==BAD:progress(line(out[-1]))
    return out


def check_model(path,model,*,progress=None,cancel=None,cases=CASES,provider=None):
    """Part 2: ask the player's own model, worded as it would be spoken."""
    from .intelligence import preferences
    from .understand import resolve
    kb=Quiet(path);out=[];profile=preferences(kb)
    provider=provider or Listener(model,profile.get('performance') if profile.get('performance') not in (None,'','offline') else 'light',True)
    asked=[case for case in cases if case.route=='model']
    for i,case in enumerate(asked,1):
        if cancel is not None and cancel.is_set():break
        question=case.asks[-1]
        def ask():
            why=unknown(kb,case)
            if why:return result(case,'model',SKIP,[why],question)
            meant=resolve(provider,kb,question,profile)   # as the window does it (understand.py): none of these is a new wording
            if meant is not None:return result(case,'model',BAD,[f'Was understood as "{meant[0]}".'],question)
            started=time.monotonic();got=trace(kb,question,provider,spoken=True,cancel=cancel)
            if DOWN.search(got.reply) or got.route!='model':
                return result(case,'model',SKIP,[got.reply.split('Offline search results')[0].strip()[:200] or 'The model gave no answer.'],question)
            return {**check_reply(kb,case,question,got),'seconds':round(time.monotonic()-started,1)}
        entry=guarded(case,'model',ask)
        if cancel is not None and cancel.is_set():break
        out.append(entry)
        if progress is not None:progress(f'{i} of {len(asked)}  '+line(entry))
        if STOPPED.search(' '.join(entry['problems'])) and entry['status']==SKIP:break   # the rest would say the same
    return out


def check_sayings(path,model,*,progress=None,cancel=None,sayings=SAYINGS,provider=None):
    """Part 3: does Nexus take a new wording for the right question? Only the understanding is graded, not the answer."""
    from .intelligence import preferences
    from .understand import follow_up,pick,settled,taken
    kb=Quiet(path);out=[];profile=preferences(kb)
    provider=provider or Listener(model,profile.get('performance') if profile.get('performance') not in (None,'','offline') else 'light',True)
    provider=provider.configured(profile) if hasattr(provider,'configured') else provider
    for i,saying in enumerate(sayings,1):
        if cancel is not None and cancel.is_set():break
        case=Case(saying.id,'New wordings',(saying.text,),'model')
        shown_as=saying.text+(f' (after "{saying.before}")' if saying.before else '')
        def ask():
            started=time.monotonic();got=follow_up(kb,saying.text,saying.before) if saying.before else None
            if got is None and (taken(saying.text) or settled(kb,saying.text,profile)):got=saying.text   # a fixed wording has it first
            if got is None:got=pick(provider,kb,saying.text,saying.before,saying.reply)
            means=saying.means if isinstance(saying.means,tuple) else (saying.means,);right=got is not None and got.casefold() in [m.casefold() for m in means];means='" or "'.join(means)
            return {**result(case,'sayings',GOOD if right else BAD,[] if right else [f'Taken for "{got}", expected "{means}".' if got else f'Not understood, expected "{means}".'],shown_as),'seconds':round(time.monotonic()-started,1)}
        entry=guarded(case,'sayings',ask);out.append(entry)
        if progress is not None:progress(f'{i} of {len(sayings)}  '+line(entry))
    return out


def guarded(case,part,run):
    """One broken question must not end the check."""
    try:return run()
    except Exception as exc:return result(case,part,BAD,[f'The check itself failed ({type(exc).__name__}).'],case.asks[0])


def line(entry):
    text=f'{entry["status"].upper()}  {entry["question"]}'
    return text+''.join('\n      '+p for p in entry['problems'][:6])


def summary(results):
    """The result for the Diagnostics pane."""
    out=[]
    for part,title in (('records','Records and routing (no AI model)'),('model','Your AI model\'s answers'),('sayings','New wordings your AI model understood')):
        rows=[r for r in results if r['part']==part]
        if not rows:continue
        count={s:sum(r['status']==s for r in rows) for s in (GOOD,BAD,LOOK,SKIP)}
        out.append(f'{title}: {count[GOOD]} right, {count[BAD]} wrong'+(f', {count[LOOK]} worth a look' if count[LOOK] else '')+(f', {count[SKIP]} not checked' if count[SKIP] else '')+'.')
        out+=['  '+line(r)+(f'\n      Answer: {r["reply"][:300]}' if part=='model' and r['reply'] else '') for r in rows if r['status']!=GOOD]
    return '\n'.join(out) or 'No questions were checked.'


def report(results,*,model='',secrets=()):
    """The file to share: the fixed questions, the grades and the replies, scrubbed like a bug report."""
    from .bug_report import scrub
    from .release import VERSION
    clean=lambda text,limit:scrub(text,secrets,limit)
    return {'kind':'nexus-answer-check','version':VERSION,'model':clean(model,80),'made':time.strftime('%Y-%m-%d %H:%M',time.localtime()),
            'results':[{**r,'question':clean(r['question'],200),'problems':[clean(p,300) for p in r['problems'][:12]],'reply':clean(r['reply'],1200)} for r in results]}


def render(value,secrets=()):
    body=json.dumps(value,indent=2,ensure_ascii=False)
    if any(s and (s in body or json.dumps(s)[1:-1] in body) for s in secrets):raise ValueError('The report still held private text; nothing was saved.')
    return body


def default_name():
    return time.strftime('Nexus-answer-check-%Y%m%d-%H%M%S.json',time.localtime())
