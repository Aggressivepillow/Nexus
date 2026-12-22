"""Keep search hits that have nothing to do with the question away from the model.

Text search ranks by shared words, so "how do I land" returned a cargo contract and "what is an armistice zone" a paint job
(answer check 2026-12-21). A small model repeats what it is given. trim() drops hits of a kind the question did not ask
about unless they carry its topic in their name; with nothing left the model is told there is no record.
"""
import re

ABOUT=(('missions',re.compile(r"\b(?:missions?|contracts?|jobs?|quests?|bount(?:y|ies)|hrts?|vhrts?|rewards?|reputation|standing|(?:for|find|get|some|any) work|wikelo|xenothreat|tutorial|how much .* pay)\b",re.I)),
       ('items_Paints',re.compile(r"\b(?:paints?|liver(?:y|ies)|skins?|colou?rs?)\b",re.I)),
       ('items_Char_',re.compile(r"\b(?:armou?r|helmets?|clothes|clothing|jackets?|hats?|boots?|gloves?|undersuits?|backpacks?|suits?|wear|outfit|core|legs|arms|torso)\b",re.I)),
       ('items_Drink',re.compile(r"\b(?:drinks?|bottles?|thirst\w*|water|hydrat\w*)\b",re.I)),
       ('items_Flair',re.compile(r"\b(?:flair|decorations?|posters?|plush\w*|model|figurines?|trophy)\b",re.I)),
       ('blueprints',re.compile(r"\b(?:blueprints?|craft\w*|recipes?|materials?|ingredients?)\b",re.I)),
       ('npcs',re.compile(r"\b(?:who|character|npc|person|people|mission giver)\b",re.I)))
STOP=frozenset('what whats is are was the a an for of in on at to and or my me i you do does did how can could should would will it its this that there where when why which who with from '
               'tell about explain get use work works mean best good most new much many have has need find make go'.split())


HOW_TO=re.compile(r"^(?:(?:so|ok|okay|hey|nexus)[, ]+)*(?:how (?:do|does|can|should|to)|why|what(?:'s| is| are| does| do)|explain)\b",re.I)


def terms(question):
    return [w for w in dict.fromkeys(re.findall(r"[a-z0-9]+",question.casefold())) if w not in STOP and len(w)>1]


def only_keys(words,hit):
    """The excerpt matches a field name such as "em_shields" but no text, so it says nothing about shields."""
    text=str(hit[2]).casefold() if len(hit)>2 else '';values=re.sub(r'"\w+"\s*:','',text)
    return any(w in text for w in words) and not any(w in values or w.rstrip('s') in values for w in words)


def trim(question,hits,limit=4):
    """The hits worth showing the model, in their order. hits: rows as Knowledge.search returns them."""
    words=terms(question);proper={w.casefold() for w in re.findall(r"(?<=\s)(?!SCM|NAV|SCU|I'm)[A-Z][A-Za-z0-9'-]{2,}",question)};first=[];out=[];later=[]
    names={str(h[1]).casefold() for h in hits if h[0]=='galactapedia_details'}
    for hit in hits:
        category,name=hit[0],str(hit[1]).casefold()
        if category=='galactapedia_index' and name in names:continue   # the article itself is already there
        kind=next((pattern for prefix,pattern in ABOUT if category.startswith(prefix)),None)
        inside=re.findall(r"[a-z0-9]+",name)
        named=sum(w in inside or w.rstrip('s') in inside for w in words)
        if kind is not None and not kind.search(question) and not (words and named==len(words)) and not any(p in name for p in proper):continue
        # The rifle comes before its blueprint and magazine.
        if category.startswith('blueprints') and not kind.search(question):later.append(hit);continue
        # A place or part that merely mentions the topic of a how-to question explains nothing about it.
        if words and not named and not proper and HOW_TO.match(question) and (category.startswith(('locations','items_','creatures')) or category=='ships' and only_keys(words,hit)):continue
        # Lore about someone else that merely mentions a word of a how-to question.
        if category.startswith('galactapedia') and words and not named and not proper:continue
        # The plain item before its paint and event editions.
        if words and named==len(words) and '"' not in name:first.append(hit);continue
        out.append(hit)
    return (first+out+later)[:limit]
