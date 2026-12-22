"""Questions about organizations: player orgs ("how do I join an org?"), guild halls, and who is who in a system
("what gangs are in Pyro?").

Player org answers are short summaries in our own words of RSI's help page, the community Wiki and a community guide, read on CHECKED; nothing
about the player's own org is known or fetched. Sources: support.robertsspaceindustries.com article 115010675447, starcitizen.tools (Alpha 5.0.0,
Player organizations, Upcoming features, First Legion) and theimpound.com's organization guide. Factions come from the downloaded Galactapedia (tags, never guesses). A single
named faction ("who are the Nine Tails") stays with lore.picks, and a saved org roster with /orgs.
"""
import json
import re
import sqlite3

CHECKED='2026-12-22'
RSI=f"RSI's organization help page, read {CHECKED}"
GUIDE=f'{RSI}, and the community guide at theimpound.com'
WIKI=f'the Star Citizen Wiki, read {CHECKED}'
ORG=r"(?:(?:player )?org(?:ani[sz]ation)?s?|player guilds?|clans?)"
MY=r"(?:(?:a|an|the|my|our|your|some|any|new|own|good|player|this|that|current|another|star citizen) )*"
START=r"(?:(?:hey |ok |okay |so |and )*(?:nexus )?)?(?:(?:can|could) you )?(?:(?:tell me|explain|do you know) )?"
# First match wins; the whole question has to fit, so "who won the org war of 2950" is left alone.
PLAYER=tuple((key,re.compile(START+p+r"(?: (?:in|for|on) (?:star citizen|the game|game|rsi))?")) for key,p in (
    ('limit',r"(?:how many "+ORG+r" (?:can|could|may) (?:i|you|we|someone|a player) (?:join|be in|have|belong to)|(?:can|could) (?:i|you) (?:join|be in|be part of|belong to) (?:more than one|two|2|several|multiple|other|another) "+ORG+r"(?: at (?:once|the same time))?)"),
    ('leave',r"(?:how (?:do|can|to|would)(?: i| you| we)?|where (?:do|can) i) (?:leave|quit|get out of|exit) "+MY+ORG),
    ('create',r"(?:(?:how (?:do|can|to|would)(?: i| you| we)?|where (?:do|can) i|can i) (?:make|create|start|found|set up|form) "+MY+ORG+r"|how much does it cost to (?:make|create|start|found) "+MY+ORG+")"),
    ('join',r"(?:(?:how (?:do|can|to|would)(?: i| you| we)?|where (?:do|can) i|can i) (?:join|find|get into|get in|apply (?:to|for)|sign up (?:for|with)) "+MY+ORG+r"(?: to join)?|how (?:do|does) (?:i|you) get invited to "+MY+ORG+")"),
    ('pick',r"(?:(?:what|which) (?:is |are )?(?:the )?(?:(?:best|biggest|largest|top|most popular|good) )?"+ORG+r"(?: (?:should|can|could|do) i join| (?:is|are) (?:the )?(?:best|biggest|largest|good)(?: for (?:me|beginners|new players))?)?(?: to join)?(?: for (?:me|beginners|new players))?|(?:recommend|suggest)(?: me)? "+MY+ORG+r"|what are (?:some|the) good "+ORG+")"),
    ('worth',r"(?:(?:should i|do i (?:need|have) to|is it worth|why should i|why would i|what do i get (?:from|for|by)|do i need) (?:to )?(?:join(?:ing)?|be(?:ing)? in|have|having)?(?: )?"+MY+ORG+r"|what (?:are the )?(?:benefits|perks|advantages|point) (?:of|to) (?:(?:joining|being in|having) )?"+MY+ORG+")"),
    ('ingame',r"(?:(?:what (?:can|do|does)|how do) "+MY+ORG+r" (?:do|work|offer)|(?:do|does|are|is|can) "+MY+ORG+r" (?:do anything|work|exist|matter|in game|in the game|implemented|have (?:a )?(?:bank|bases?|chat|hangars?|perks|benefits))|(?:is|are) (?:there )?"+MY+ORG+r" (?:features?|tools?|banks?|bases?|hangars?)(?: (?:in game|yet|now))*)"),
    ('ranks',r"(?:what (?:are|do)|how do|explain) "+MY+r"(?:"+ORG+r" (?:ranks?|roles?)|(?:ranks?|roles?) (?:in|of) "+MY+ORG+r")(?: (?:do|work|mean))?"),
    ('ranks',r"what (?:does|can|is) "+MY+ORG+r" (?:officers?|recruiters?|owners?)(?: do)?"),
    ('what',r"(?:what (?:is|are)|what does) "+MY+ORG+r"(?: mean)?"),
))
SAY={
 'what':("An org, short for organization, is a team made by players, what others call a clan or guild. You make or join one on the RSI website, and it can be a trading company, a mercenary outfit, pirates or just a group of friends. "
         "You can fly solo without one.",RSI),
 'join':("Two ways, both on the RSI website, not in the ship. Open the org's page and apply with Join us now, or accept an invitation from the org. You need an account with a game package. Your applications are listed on the Applications page. "
         "To look for one, use Find on the site's Organizations page and narrow it by activity, language, size and commitment. Check the org's short code, the SID, so you apply to the right one.",GUIDE),
 'leave':("On the RSI website: open your profile settings, go to the Organization section and press Leave next to that org.",RSI),
 'create':("You make one on the RSI website, and you can't be in any other org at that moment, so leave those first. You choose a name, a short code called the SID, a type such as corporation, PMC or syndicate, two activities, a commitment level and a language. "
           "The SID can never be changed, so choose it with care.",RSI),
 'limit':("You can be in up to 10 orgs at once. To found a new org you must not be in any.",RSI),
 'pick':("I have no list of orgs, so I can't rank them. On the RSI website, Find on the Organizations page narrows them by size, activity, language, commitment and whether they are recruiting. As a new pilot, look for one that says casual, trains beginners and plays at your hours, "
         "and fly with them once or twice before you commit. You can be in up to 10, so you can try more than one.",GUIDE),
 'worth':("You don't need one to fly. An org is worth it for company: crew for bigger ships, people who teach you, and help when you are stranded. RSI says the org's type and activities are for role-play only and change nothing in play.",RSI),
 'ingame':("Not much in your ship yet. Orgs live on the RSI website; managing one from your mobiGlas is planned for release 1.0, with no firm date. For now members play together through parties and friends. "
           "I can keep your org nights here: type /ops to see them.",WIKI),
 'ranks':("Ranks are only titles that show standing; they give no powers. Roles do: an Owner runs everything, Recruitment invites and accepts members, an Officer manages members, and Marketing edits the org's page. One member can have several roles.",'the community guide at theimpound.com, read '+CHECKED),
 'legion':("The First Legion is a gang of the Nyx system. Little more is written about it so far.",WIKI),
 'halls':("Guild halls came with Alpha 5.0. They are rooms in safe zones at many hubs on the planet Nyx I, with a Career Contract Board: ranked work from the factions that belong to that guild. Each contract you finish raises your standing with the guild and with the faction behind it, "
          "and contracts above your rank stay locked. The mobiGlas reputation app has a section for each guild. These guilds are part of the universe, not player orgs.",WIKI),
}
HALLS=re.compile(START+r"(?:what (?:is|are)|where (?:is|are|can i find)|how do|how does|tell me about) "+MY+r"(?:(?:mercenary|science|hauling|industrial|bounty hunters?) )?guild(?:s| ?halls?)?(?: (?:work|do|for))?")
WHO=r"(?P<kind>organi[sz]ations?|orgs?|factions?|gangs?|outlaws?|pirates?|criminals?|criminal (?:groups?|organi[sz]ations?)|groups?)"
LISTS=tuple(re.compile(START+p) for p in (
    r"(?:what|which|who) (?:are )?(?:the )?(?:main |major |different |big |known )?"+WHO+r"(?: (?:are|is|live|operate|run|control|exist|fly|work))*(?: there)?(?: (?:in|of|from|around) (?P<at>[\w' ]{3,30}?))?(?: system)?",
    r"(?:list|show(?: me)?|name) (?:the |all |all the )?(?:main |major )?"+WHO+r"(?: (?:in|of|from|around) (?P<at>[\w' ]{3,30}?))?(?: system)?",
    r"(?:are there|is there) (?:any |a |an )?"+WHO+r"(?: (?:in|of|from|around) (?P<at>[\w' ]{3,30}?))(?: system)?",
    r"(?:who|what) (?:is|are) (?:the )?(?P<kind>bad guys|enemies|pirates|outlaws|gangs)(?: (?:in|of|from|around) (?P<at>[\w' ]{3,30}?))?(?: system)?"))
OUTLAWS=re.compile(r"gang|outlaw|pirate|criminal|bad guys|enemies")
SYSTEMS={'stanton':'Stanton','pyro':'Pyro','nyx':'Nyx','the verse':None,'the universe':None,'star citizen':None,'the game':None,'space':None}
# Named by the Wiki but not yet by the Galactapedia: (name, outlaw, systems, opening sentence)
EXTRA=(('First Legion',True,('Nyx',),f'a gang of the Nyx system. The Wiki has little more on it (read {CHECKED}).'),)
LEGION=re.compile(START+r"(?:who|what) (?:is|are) (?:the )?first legion|"+START+r"(?:tell me )?about (?:the )?first legion")
MORE='Ask "who are the Nine Tails" for the story behind any of them.'


def words(text):
    if not isinstance(text,str) or not 3<=len(text)<=200 or text.strip().startswith('/') or any(ord(c)<32 for c in text):return ''
    t=text.casefold().replace('\u2019',"'")
    t=re.sub(r"\b(what|who|where|how)'?s\b",r'\1 is',t)
    return ' '.join(re.sub(r"[^\w' ]+",' ',t).split())


def parse(text):
    """('player',key) | ('list',outlaws only,system or None,asked word) | None. Pure."""
    t=words(text)
    if not t:return None
    if LEGION.fullmatch(t):return 'player','legion'
    if HALLS.fullmatch(t):return 'player','halls'
    for pattern in LISTS:
        m=pattern.fullmatch(t)
        if not m:continue
        kind,at=m['kind'],(m['at'] or '').strip() or None
        if at and at not in SYSTEMS:return None
        if at is None and kind in ('org','orgs','organization','organisation','faction','gang','group'):continue
        if re.fullmatch('orgs?',kind):continue   # "orgs" are player orgs; "organizations in Pyro" are factions
        if at is None and kind=='groups':continue
        return 'list',bool(OUTLAWS.search(kind)),SYSTEMS.get(at) if at else None,kind
    for key,pattern in PLAYER:
        if pattern.fullmatch(t):return 'player',key
    return None


def _names(value):
    return [str(v['name']) for v in value if isinstance(v,dict) and isinstance(v.get('name'),str)] if isinstance(value,list) else []


def factions(db):
    """[(name, outlaw, systems, opening sentence)] of the Galactapedia's organization articles that still exist in the lore."""
    from .lore import CATEGORY,article_text
    out=[]
    for name,raw in db.execute("SELECT name,body FROM records WHERE category=? AND instr(body,'\"Organizations\"')>0 ORDER BY name LIMIT 500",(CATEGORY,)):
        try:row=json.loads(raw)
        except ValueError:continue
        detail=row.get('detail') if isinstance(row,dict) else None
        if not isinstance(detail,dict) or 'Organizations' not in _names(detail.get('categories')):continue
        story=' '.join(re.sub(r'\[([^\]]+)\]\([^)]*\)',r'\1',re.sub(r'(?m)^#.*$','',article_text(row))).replace('*','').split())
        first=re.split(r'(?<=[a-z\)]{2}[.]) (?=[A-Z])',story,maxsplit=1)[0]
        if not first or re.search(re.escape(name)+r"\b[^.]{0,20}\bw(?:as|ere)\b",first,re.I):continue   # "The NovaRiders were an outlaw group": history
        tags=' '.join(_names(detail.get('tags'))).casefold()
        here=tuple(s for s in ('Stanton','Pyro','Nyx') if re.search(rf'\b{s.casefold()}\b',tags) or re.search(rf'\b(?:based in|throughout|population of|in and around) (?:the )?{s}\b',first))
        out.append((name,'outlaw' in tags or 'Illegal Activity' in _names(detail.get('categories')),here,first))
    return out


def join(items):return items[0] if len(items)==1 else ', '.join(items[:-1])+' and '+items[-1]


def list_reply(db,outlaws,system,kind):
    rows=factions(db)
    if not rows:return 'I have no lore records on factions yet. Run Acquire initial knowledge in the Knowledge tab to download the Galactapedia.'
    rows=sorted(rows+[r for r in EXTRA if r[0] not in {n for n,*_ in rows}]);source='From the Galactapedia and the Star Citizen Wiki, which do not cover every group.'
    if system:
        here=[r for r in rows if system in r[2] and (r[1] or not outlaws)]
        if not here:return f'My lore records name no {"outlaw group" if outlaws else "organization"} for {system}. That does not mean there is none.'
        return '\n'.join([f'{"Outlaw groups" if outlaws else "Groups"} in {system}:',*(f'{n}: {short(first)}' for n,_,_,first in here[:7]),source])
    bad=[r for r in rows if r[1]];good=[r for r in rows if not r[1]]
    def named(rows):return join([n+(f' ({", ".join(s)})' if s else '') for n,_,s,_ in rows[:12]])
    lines=['Outlaw groups: '+named(bad)+'.'] if bad else []
    if good and not outlaws:lines.append('Others: '+named(good)+'.')
    if re.match('org',kind):lines.append('Teams of players are orgs too: ask "how do I join an org" for those.')
    return '\n'.join(lines+[MORE,source])


def short(sentence,limit=230):
    return sentence if len(sentence)<=limit else sentence[:limit].rsplit(' ',1)[0].rstrip(',;')+' …'


def reply(kb,text):
    asked=parse(text)
    if asked is None:return None
    if asked[0]=='player':
        said,source=SAY[asked[1]];return f'{said}\nFrom {source}.'
    try:
        with kb.connect() as db:return list_reply(db,*asked[1:])
    except (sqlite3.Error,ValueError,TypeError,KeyError,AttributeError) as exc:   # damaged local data must not break the conversation
        return f'I could not read the local lore records ({type(exc).__name__}). Try refreshing knowledge in Diagnostics.'
