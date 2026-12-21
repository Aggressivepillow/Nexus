"""Banter: jokes on request, easter-egg replies, the occasional funny remark, and the player's home location.

All lines are original and canned (no model call), so they are instant and never touch game state. Remarks are
added only around action lines, never in place of a fact, and never after safety-critical actions.
"""
import re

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
)
INTROS={'wingman':'Joke inbound.','chief':'Alright, one from the engine room.','ghost':'A small amusement, then.',
        'rook':'Okay, okay, here\'s a good one.','netrunner':'Pulled this one off the net.','hikari':'Hai, a joke!'}
JOKE=re.compile(r"^(?:(?:can you |could you |will you |please )?(?:tell|give) (?:me|us) )?(?:a |another |one more |any )?(?:good |funny |bad )?(?:joke|jokes|dad joke|pun)(?: please)?$|^make me laugh$|^cheer me up$|^say something funny$|^(?:do you )?know any jokes$")

# Easter eggs: phrase -> (reply, sarcastic reply or None). Original lines; matched on the whole phrase.
EGGS=(
    (r"(?:are you|you are) (?:alive|sentient|conscious|self aware)", "Only on weekends. The rest of the time I'm a very enthusiastic spreadsheet.", "Define alive. I've seen your sleep schedule."),
    (r"(?:do a |can you do a )?barrel roll", "That's your stick, not mine. But I'll cheer.", "Bold request from someone who still bumps the hangar doors."),
    (r"what(?:'s| is) the meaning of life", "Forty-two. Of something. Probably SCU.", None),
    (r"i love you", "That's sweet. I'm legally a co-pilot, but I'll take it.", "Noted. Filed under things to bring up at your next landing."),
    (r"who(?:'s| is) the best pilot(?: in the verse)?", "You, obviously. Most days.", "Statistically? Someone else. Emotionally? You."),
    (r"are we there yet", "Not yet. Ask me again in a minute. Actually, please don't.", "Exactly as there as we were ten seconds ago."),
    (r"beam me up", "Wrong universe, but I can call you a medic.", None),
    (r"make me a sandwich", "I'd love to, but my arms are mostly theoretical.", "Do I look like a food court?"),
    (r"(?:sing|sing me) a song|sing something", "Quantum drive, take me far, past the moons and every star. That's all I've got.", None),
    (r"what(?:'s| is) your favou?rite ship", "Whichever one you're flying. I'm loyal like that.", "The one that still has all its panels. Yours, for now."),
    (r"thank you|thanks|cheers", "Any time.", "I accept tips in aUEC."),
    (r"(?:good|nice|great) (?:job|work)|well done", "Team effort. Mostly yours.", "I know. But thank you."),
    (r"you(?:'re| are) (?:stupid|dumb|useless)", "Harsh. I'll put it in the log next to your last landing.", "And yet here you are, asking me things."),
    (r"tell me something (?:interesting|cool)", "Some of the oldest light you can see out there left its star before humans learned to farm.", None),
)
EGG_RE=tuple((re.compile(r'^(?:nexus |hey nexus |okay |ok )?(?:'+p+r')(?: nexus)?$'),a,b) for p,a,b in EGGS)

HOME_SET=re.compile(r"^(?:remember (?:that )?)?(?:my home(?: location| base| port)? is|set (?:my )?home(?: location| base| port)? (?:to|as)|i live (?:at|in|on)|home is)\s+(?:at |in |on )?(.+?)$")
HOME_ASK=re.compile(r"^(?:where(?:'s| is) (?:my )?home(?: location| base| port)?|what(?:'s| is) my home(?: location| base| port)?|where do i live)$")
HOME_GO=re.compile(r"^(?:take me|bring me|let's go|lets go|head|fly us|fly me|go) home$")
HOME_FORGET=re.compile(r"^forget (?:my )?home(?: location| base| port)?$")


def phrase(text):
    return re.sub(r"\s+",' ',re.sub(r"[^a-z0-9' ]",' ',str(text).casefold().replace('’',"'"))).strip()


def valid_home(value):
    return isinstance(value,str) and (value.strip()=='' or bool(HOME.fullmatch(value.strip())))


def joke(pack_key,count):
    """The next joke in the rotation, with the pack's lead-in."""
    line=JOKES[count%len(JOKES)]
    intro=INTROS.get(pack_key,'Here\'s one.')
    return intro+' '+line


def egg(text,sarcasm=0):
    """Easter-egg reply for the phrase, or None."""
    p=phrase(text)
    for pattern,plain,snarky in EGG_RE:
        if pattern.fullmatch(p):return snarky if sarcasm>=2 and snarky else plain
    return None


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
