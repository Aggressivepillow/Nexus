"""Keep Nexus in-universe: her answers don't say "the game" (owner request 2026-12-21).

Applied where a reply is shown or spoken, not where it is stored, so saved history and exports keep the original words.
Sentences about setting up Star Citizen, Windows or Nexus itself stay literal, because "the verse options menu" would be
confusing. Text in double quotes and structured data (JSON) are left alone. Only wording changes: no number, name or
"not available yet" is ever added or removed.
"""
import re

# Sentences that explain the program rather than the world.
LITERAL=re.compile(r"\b(?:telemetry|passphrase|options|settings?|key ?bind(?:s|ings?)?|console|log|logs|install\w*|launcher|client|sdk|api|gpu|cpu|vram|ram|fps|frame rate"
                   r"|self-test|diagnostic\w*|microphone|ollama|windows|website|user\.cfg|cig|cloud imperium|play-?test|exported?|unofficial|real money|video game)\b",re.I)
SEGMENT=re.compile(r'\[w\d\] [^\n]*://[^\n]*|[^\n]+?(?:[.!?]+(?=\s)|$)|\n+',re.M)
CHECK=re.compile(r'\b(?:verify|check|confirm|consult|compare|review|look|recheck|reconcile)\b',re.I)
ART=re.compile(r"\b(an?) in-(?:the-)?game (\w)",re.I)
ADJECTIVE=re.compile(r"\bin-(?:the-)?game (?=\w)(?!(?:and|or|to|before|after|for|at|when|with|yet|now)\b)",re.I)
NOT_YET=re.compile(r"\b(isn't|is not|aren't|are not|not) (?:currently )?in(?: the |[ -])game\b",re.I)
IN_GAME=re.compile(r"\bin(?: the | |-)(?:live )?game\b",re.I)
SUBJECT=re.compile(r"\bthe game (?=(?:is|isn't|does|doesn't|did|didn't|can|can't|could|has|hasn't|listed|lists|allows|sends|sent|reports|reported|rate-limited|rejected|returned|blocks|blocked)\b)",re.I)
VERSION=re.compile(r"\bthe game (?=(?:patch|version|build|update)\b)",re.I)
TO_GAME=re.compile(r" (?:back )?to the game\b(?!')",re.I)
OWNER=re.compile(r"\bthe game(?:'|\u2019)s (?:own )?",re.I)
GAME=re.compile(r"\bthe (?:live )?game\b(?! (?:glass|master))",re.I)


PATCH=re.compile(r'\bgame version\b')


def _like(new):
    """Replacement that keeps a leading capital."""
    return lambda m:new[:1].upper()+new[1:] if m[0][:1].isupper() else new


def _article(m):
    word='an' if m[2].casefold() in 'aeiou' else 'a'
    return (word.capitalize() if m[1][0].isupper() else word)+' '+m[2]


def _segment(s):
    if 'game' not in s.casefold() or s.startswith('[w') and '://' in s or LITERAL.search(s):return s
    out=[]
    for i,part in enumerate(re.split(r'("[^"\n]*")',s)):
        if i%2==0:
            part=ART.sub(_article,part);part=NOT_YET.sub(r'\1 available',part)
            cut=ADJECTIVE.sub('',part)
            if ADJECTIVE.match(part):cut=cut[:1].upper()+cut[1:]
            part=IN_GAME.sub(_like('yourself' if CHECK.search(s) else 'in the verse'),cut)
            part=re.sub(r"\b(verify|check|confirm) yourself\b",r'\1 it yourself',part,flags=re.I)
            part=PATCH.sub('patch',part);part=VERSION.sub(_like('the '),part);part=re.sub(r"\b([Ss]ent) to the game\b",r'\1',part);part=TO_GAME.sub(' to the ship',part)
            part=SUBJECT.sub(_like("the ship's computer "),part);part=OWNER.sub(_like('the '),part);part=GAME.sub(_like('the verse'),part)
        out.append(part)
    return ''.join(out)


def in_universe(text):
    """The reply without "the game", for showing or speaking. Non-text and JSON come back unchanged."""
    if not isinstance(text,str) or 'game' not in text.casefold() or text.lstrip()[:1] in ('{','['):return text
    return SEGMENT.sub(lambda m:_segment(m[0]),text)


PROMPT=(' Stay in-universe: speak as crew aboard the ship and never say "the game", "in game" or "in-game"; say "the verse" or name the place instead. '
        'Facts stay exact: if a feature is not available yet, say plainly that it is not available yet. '
        'Never open with filler or praise such as "Lovely", "Sure", "Great question" or "Here you go"; the first words are the answer. '
        'Answer only what was asked, then stop: no sign-off such as "Smooth sailing", no "Captain" unless that is the callsign, no remark on how current the records are.')
