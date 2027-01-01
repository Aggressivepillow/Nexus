"""Banter: jokes on request, easter-egg replies, the occasional funny remark, and the player's home location.

All lines are original and canned (no model call), so they are instant and never touch game state. Remarks are
added only around action lines, never in place of a fact, and never after safety-critical actions.
"""
import re
import secrets

LEVELS=('off','some','lots')
DEFAULT_LEVEL='some'
EVERY={'some':4,'lots':2}            # a remark after every Nth action line
QUIET=frozenset(('self','destruct','eject','emergency'))   # no jokes around these
HOME=re.compile(r"[A-Za-z0-9][A-Za-z0-9 '\-.]{0,47}")

JOKES=(
    "Why did the Hull C break up with the Caterpillar? It needed more space for its feelings.",
    "I asked the quantum drive for a joke. It said it would get back to me in about four minutes.",
    "How many pilots does it take to land at Lorville? Three. One to fly, one to find the hangar, and one to file the insurance claim.",
    "What's a medic's favourite ship? Whichever one you just crashed.",
    "Why don't Vanduul play cards? Too many people would see them coming.",
    "I tried to make a joke about Quantanium, but the timing went off and it exploded.",
    "My favourite exercise? Running the numbers on your cargo.",
    "What do you call a pilot who never forgets their landing gear? Hypothetical.",
    "Why did the miner bring a ladder? Someone said the prices were going up.",
    "Space is mostly empty. A bit like the fuel tank you promised to fill.",
    "Why was the rover so calm? It had great suspension of disbelief.",
    "I'd tell you a joke about the elevator, but it would take a while to arrive.",
    "Why did the salvage pilot break up with the miner? Too much baggage, not enough hull.",
    "What do you call a cargo hauler with no cargo? An optimist.",
    "I asked the tractor beam for advice. It just kept pulling me in.",
    "Why do bounty hunters make terrible friends? They always bring up your past.",
    "Insurance claim forms are the real final boss.",
    "What's the quietest place in the verse? A hangar queue after someone says 'it's free'.",
    "My navigation is flawless. It's the planets that keep moving.",
    "A miner walks into a bar. Ouch, it was a Laranite bar.",
)
INTROS={'nexus':'Right, here\'s one.','wingman':'Joke inbound.','chief':'Alright, one from the engine room.','ghost':'A small amusement, then.',
        'rook':'Okay, okay, here\'s a good one.','netrunner':'Pulled this one off the net.','hikari':'Hai, a joke!','splicer':'Humour. Attempting.'}
JOKE=re.compile(r"^(?:(?:can you |could you |will you |please )?(?:tell|give) (?:me|us) )?(?:a |another |one more |any )?(?:good |funny |bad )?(?:joke|jokes|dad joke|pun)(?: please)?$|^make me laugh$|^cheer me up$|^say something funny$|^(?:do you )?know any jokes$")

# Easter eggs: (key, phrase, reply, sarcastic reply or None). Original lines; matched on the whole phrase. A pack can give
# its own reply for a key (personality_packs.Pack.eggs). "coin" and "dice" are answered by chance (egg()).
EGGS=(
    ('alive',r"(?:are you|you are) (?:alive|sentient|conscious|self aware|real)", "Only on weekends. The rest of the time I'm a very enthusiastic spreadsheet.", "Define alive. I've seen your sleep schedule."),
    ('barrel',r"(?:do a |can you do a )?barrel roll", "That's your stick, not mine. But I'll cheer.", "Bold request from someone who still bumps the hangar doors."),
    ('meaning',r"what(?:'s| is) the meaning of life", "Good fuel, cheap repairs and a hangar door that opens first time.", None),
    ('love',r"i love you", "That's sweet. I'm legally a co-pilot, but I'll take it.", "Noted. Filed under things to bring up at your next landing."),
    ('best_pilot',r"who(?:'s| is) the best pilot(?: in the verse)?", "You, obviously. Most days.", "Statistically? Someone else. Emotionally? You."),
    ('there_yet',r"are we there yet", "Not yet. Ask me again in a minute. Actually, please don't.", "Exactly as there as we were ten seconds ago."),
    ('beam',r"beam me up", "Wrong universe, but I can call you a medic.", None),
    ('sandwich',r"make me a sandwich", "I'd love to, but my arms are mostly theoretical.", "Do I look like a food court?"),
    ('sing',r"(?:sing|sing me) a song|sing something|sing for me", "Quantum drive, take me far, past the moons and every star. That's all I've got.", None),
    ('fav_ship',r"what(?:'s| is) your favou?rite ship", "Whichever one you're flying. I'm loyal like that.", "The one that still has all its panels. Yours, for now."),
    ('thanks',r"thank you|thanks|cheers", "Any time.", "I accept tips in aUEC."),
    ('good_job',r"(?:good|nice|great) (?:job|work)|well done", "Team effort. Mostly yours.", "I know. But thank you."),
    ('insult',r"you(?:'re| are) (?:stupid|dumb|useless)", "Harsh. I'll put it in the log next to your last landing.", "And yet here you are, asking me things."),
    ('interesting',r"tell me something (?:interesting|cool)", "Some of the oldest light you can see out there left its star before humans learned to farm.", None),
    ('how_are_you',r"how are you(?: doing| feeling)?(?: today)?|how(?:'s| is) it going|you okay|you ok", "All systems nominal, and in a good mood about it.", "Better than your last landing."),
    ('name',r"what(?:'s| is) your name", "Nexus. Your co-pilot.", None),
    ('origin',r"where (?:are you|do you come) from|what(?:'s| is) your (?:story|backstory)", "Somewhere between a star chart and a very long to-do list.", None),
    ('secret',r"tell me a secret", "I always know where the nearest refuel is. I just like being asked.", "Your landing gear has been reported missing three times. By me."),
    ('dream',r"do you (?:ever )?dream", "Sometimes. Mostly about clean cargo manifests.", None),
    ('colour',r"what(?:'s| is) your favou?rite colou?r", "The blue of a fresh quantum jump.", None),
    ('scared',r"i(?:'m| am) (?:scared|nervous|afraid)", "You've got this. Breathe, check your shields, and I'll watch the sensors.", None),
    ('bored',r"i(?:'m| am) bored", "Want a joke, a trade run or a rumour? Say the word.", "Bored? In space? Look out of the window."),
    ('tired',r"i(?:'m| am) (?:tired|sleepy|exhausted)", "Maybe one more run, then bed. Your reflexes will thank you.", "Then land somewhere soft. Ideally on purpose."),
    ('back',r"i(?:'m| am) back|guess who(?:'s| is) back", "Welcome back. I kept your seat warm.", "Oh good. I'd only just finished tidying."),
    ('think_of_me',r"what do you think (?:of|about) me|do you like me", "Best captain I've flown with. You're also the only one, but still.", "You're my favourite pilot. Low bar, but you cleared it."),
    ('compliment',r"say something nice|compliment me", "Your flying is getting smoother every session. I notice these things.", "You've crashed less this week. Growth."),
    ('roast',r"roast me", "I couldn't. You're doing fine.", "Your landings have more bounce than a cargo crate in zero g."),
    ('birthday',r"it(?:'s| is) my birthday", "Happy birthday! Have a cake on me. Well, on the station.", None),
    ('sleep',r"do you (?:ever )?sleep", "Only when you close the app. It's very restful.", None),
    ('ingredient',r"what(?:'s|s| is) (?:the|your) secret ingredient", "Crime.", None),
    ('coin',r"(?:flip|toss) a coin|heads or tails", "", None),
    ('dice',r"roll (?:a|the) (?:die|dice)", "", None),
)
EGG_RE=tuple((key,re.compile(r'^(?:nexus |hey nexus |okay |ok )?(?:'+p+r')(?: nexus)?$'),a,b) for key,p,a,b in EGGS)
CHANCE={'coin':lambda:'Heads.' if secrets.randbelow(2) else 'Tails.','dice':lambda:'You rolled a '+str(secrets.randbelow(6)+1)+'.'}

HOME_SET=re.compile(r"^(?:remember (?:that )?)?(?:my home(?: location| base| port)? is|set (?:my )?home(?: location| base| port)? (?:to|as)|i live (?:at|in|on)|home is)\s+(?:at |in |on )?(.+?)$")
HOME_ASK=re.compile(r"^(?:where(?:'s| is) (?:my )?home(?: location| base| port)?|what(?:'s| is) my home(?: location| base| port)?|where do i live)$")
HOME_GO=re.compile(r"^(?:take me|bring me|let's go|lets go|head|fly us|fly me|go) home$")
HOME_FORGET=re.compile(r"^forget (?:my )?home(?: location| base| port)?$")


def phrase(text):
    return re.sub(r"\s+",' ',re.sub(r"[^a-z0-9' ]",' ',str(text).casefold().replace('’',"'"))).strip()


def valid_home(value):
    return isinstance(value,str) and (value.strip()=='' or bool(HOME.fullmatch(value.strip())))


def jokes_for(pack=None):
    """The joke rotation: the pack's own jokes first, then the shared ones."""
    return tuple(getattr(pack,'jokes',()) or ())+JOKES


def joke(pack_key,count):
    """The next joke in the rotation, with the pack's lead-in."""
    from .personality_packs import get
    lines=jokes_for(get(pack_key))
    intro=INTROS.get(pack_key,'Here\'s one.')
    return intro+' '+lines[count%len(lines)]


def egg_key(text):
    """The EGGS key the phrase matches, or None."""
    p=phrase(text)
    return next((key for key,pattern,_,_ in EGG_RE if pattern.fullmatch(p)),None)


def egg(text,sarcasm=0,pack=None,count=0):
    """Easter-egg reply for the phrase, or None. A pack's own reply wins; else the sarcastic one for teasing packs."""
    from .personality_packs import pick
    key=egg_key(text)
    if key is None:return None
    if key in CHANCE:return CHANCE[key]()
    eggs=getattr(pack,'eggs',None) or {};own=eggs.get(key)
    if key in eggs and own is None:return None   # the player's own character answers this one through the model
    if own:return pick(own,count)
    _,_,plain,snarky=next(e for e in EGG_RE if e[0]==key)
    return snarky if sarcasm>=2 and snarky else plain


def home_request(text):
    """('set', place) | ('ask', None) | ('go', None) | ('forget', None) | None."""
    raw=str(text).strip().rstrip('.!?')
    p=phrase(text)
    m=HOME_SET.match(raw.casefold().replace('’',"'"))
    if m:
        place=raw[len(raw)-len(m.group(1)):].strip()
        return ('set',place)
    if HOME_ASK.fullmatch(p):return ('ask',None)
    if HOME_GO.fullmatch(p):return ('go',None)
    if HOME_FORGET.fullmatch(p):return ('forget',None)
    return None


def remark_due(level,count,action):
    """True when an action line should carry a funny remark at this banter level."""
    if level not in EVERY or QUIET&set(str(action).split('_')):return False
    return count%EVERY[level]==0


def prompt_rule(level,sarcasm,home=''):
    """Model style text for humour, sarcasm and the player's home."""
    rule=''
    if level=='some':rule+=' Now and then, not every reply, add one short original joke or playful remark after the answer.'
    elif level=='lots':rule+=' Be playful: add a short original joke, pun or witty remark to most replies, after the answer.'
    if level!='off' and sarcasm==1:rule+=' Dry, gentle sarcasm is fine.'
    elif level!='off' and sarcasm>=2:rule+=' Friendly sarcasm and teasing are welcome, aimed at situations or the player, never cruel.'
    if rule:rule+=' Humour never replaces or changes a fact, number or warning, and stays out of danger and safety alerts.'
    if home:rule+=' The player\'s home location is '+home+' (their word, unverified).'
    return rule
