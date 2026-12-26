"""Does something the player said aloud ask Nexus for an answer? (Owner reports 2026-12-21: "What's the lore on Stanton?"
was heard and then dropped, because only "what is" counted as a question.)

Pure text rules, used by the spoken-question filter (game_input_policy.background_allowed) and the follow-up filter. Without
a wake word Nexus hears everything in the room, so ordinary talk still has to fail here; saying her name lets any request in.
Nothing here can start a game action: those have their own matcher and rules.
"""
import re

NAME=re.compile(r"^(?:(?:hey|ok|okay|hi|yo) )?(?:nexus|co-?pilot)\b[,.!: ]*")
LEAD=re.compile(r"^(?:(?:so|well|um+|uh+|hmm+|okay|ok|hey|now|and|but|right|alright|please)\b[, ]+)+")
QUESTION=re.compile(r"^(?:(?:what|which|where|when|why|how|is|are|does|do|can|could|should|would|who|whose)\s"
                    r"|(?:what|where|when|why|how|who)(?:'?s|'?re|'?d|'?ll)\s|will (?:there|i|my|we|the)\s|(?:i have|i've got|i got|with) [^?!]{2,60}[, ](?:which|what|where|how) \w+|(?:isn|aren|doesn|don|can|couldn|shouldn|wouldn)'t\s(?!worry|bother|do|tell|forget))")
TELL=re.compile(r"^(?:tell (?:me|us) (?:about|the|more|what|which|where|when|why|how|who|if|something)\b|explain |describe |talk to me about "
                r"|(?:i want|i'd like|i would like|i wanna|i need) to know\b|(?:the |any |some )?(?:lore|history|backstory|background|info|information) (?:on|of|about|behind|for) "
                r"|teach me |(?:give me |any |got any |i need |i want )?(?:some |more )?(?:combat|dog ?fight(?:ing)?|fighting) (?:tips|advice|help|basics|lessons?|coaching)\b"
                r"|(?:give me|read me) (?:all )?(?:the )?(?:full )?(?:stats|specs) (?:for|on|of)\b"
                r"|(?:give me|read me|got any) (?:the |some |any )?(?:lore|history|backstory|background|info|information|details)\b)")

# Said without a question word: "best solo mining ship", "compare the Gladius and the Arrow", "I'm new, what should I buy?"
PICK=re.compile(r"^(?:the )?(?:best|fastest|slowest|smallest|toughest|safest|longest|heaviest|cheapest|biggest|largest|strongest|nearest|closest) (?!of (?:luck|all|both|the)\b|part\b|friend|day\b|bet\b|thing\b|regards|wishes|case\b|way\b|man\b|i\b|we\b|if\b)[\w'-]+(?: [\w'-]+)*$"
                r"|^(?:a )?good (?:solo |cheap )?(?:starter|starting|beginner|first|cargo|mining|salvage|medical|solo|hauling|exploration) (?:ship|fighter|hauler|miner)\b"
                r"|^(?:(?:all (?:the )?|full )?(?:stats|specs) (?:for|on|of)|(?:the )?(?:pitch|yaw|roll) rate (?:of|for)) [\w'-]+"
                r"|^[\w' -]{3,40} (?:vs\.?|versus) [\w' -]{3,40}$|^list (?:all |the |every )?[\w'-]+"
                r"|^(?:compare|recommend|suggest) (?:me )?(?:(?:the|a|an|some|my) )?[\w'-]+")
NEWCOMER=re.compile(r"^(?:i'?m|i am|we'?re) (?:new|a beginner|just starting|starting out|a new player)[\w ]*[,.]? (?=(?:what|which|where|how|should|can)\b)")

IDLE=re.compile(r"^(?:who (?:cares|knows|asked)|so what|can't (?:believe|wait|complain)|how about (?:that|no))\b")


def folded(text):
    """(words without her name and filler, whether she was addressed by name)."""
    if not isinstance(text,str) or len(text)>2000 or any(ord(c)<32 for c in text):return '',False
    phrase=' '.join(text.casefold().replace('\u2019',"'").strip().rstrip('.?!').split())
    phrase=LEAD.sub('',phrase,count=1);match=NAME.match(phrase)
    if match:phrase=phrase[match.end():]
    return LEAD.sub('',phrase,count=1),match is not None


def wanted(text):
    """True for a spoken question or request for information. Slash commands and command separators never pass."""
    phrase,named=folded(text)
    if not phrase or any(c in phrase for c in '/;|') or IDLE.match(phrase):return False
    from .combat_coach import trouble   # "someone's on my tail, what do I do?"
    if trouble(phrase):return True
    phrase=NEWCOMER.sub('',phrase,count=1)
    return bool(PICK.match(phrase) or QUESTION.match(phrase+' ') and ' ' in phrase or TELL.match(phrase+' ') or named and len(phrase.split())>1)
