"""Other ways of saying a question Nexus already answers: "how much for a MOLE" is "how much is a MOLE".

Found by asking the long voice check's questions in new words (2026-12-26). Each pattern is a whole sentence and each
result a read-only question; game actions are never reworded here. Run by misheard.repaired. Pure.
"""
import re

_LEAD=r"^(?P<lead>(?:(?:hey |ok |okay )?(?:nexus|co-?pilot)[, ]+)?)"
_END=r"(?P<end>[ ?.!]*)$"
_ORG=r"(?:org|organi[sz]ation)"
FORMS=tuple((re.compile(_LEAD+pattern+_END,re.I),to) for pattern,to in (
    (r"how much is (?P<x>.+?) going to (?:run|cost) me",r"how much is \g<x>"),
    (r"how much for (?P<x>(?:a|an|the) .+?)",r"how much is \g<x>"),
    (r"what would (?P<x>.+?) set me back",r"how much is \g<x>"),
    (r"where (?:can|do) i purchase (?P<x>.+?)",r"where can I buy \g<x>"),
    (r"where (?:do|can) i get (?P<x>(?:a|an) .+?)",r"where can I buy \g<x>"),
    (r"where do they sell (?P<x>.+?)",r"where can I buy \g<x>"),
    (r"who has (?P<x>.+?) for sale",r"who sells \g<x>"),
    (r"how (?:expensive|much money) is (?P<x>.+?)",r"how much is \g<x>"),
    (r"what is (?P<x>[\w' -]{3,40}?) selling for",r"what is the price of \g<x>"),
    (r"how much do they pay for (?P<x>.+?)",r"how much does \g<x> sell for"),
    (r"what should i buy as my first ship",r"what is a good first ship"),
    (r"what is the toughest fighter",r"what is the best fighter"),
    (r"how much is it to (?:make|create|start) (?:a|an) "+_ORG,r"how much does it cost to make an org"),
    (r"what is on (?P<x>[\w' -]{3,30}?) to mine",r"what can you mine on \g<x>"),
    (r"(?:the )?closest fuel to (?P<x>.+?)",r"where is the closest refuel to \g<x>"),
    (r"how do i stay hidden on foot",r"how do I sneak past people"),
    (r"what does a tier (?P<n>[123]) bed do",r"what does a tier \g<n> med bed do"),
    (r"what is a med bed for",r"what is a med bed"),
    (r"what does logging out in (?:a )?bed do",r"what does bed logging do"),
    (r"what is my next drop[- ]?off",r"where is my next hauling stop"),
    (r"how tough is (?P<x>(?:a|an|the) .+?)",r"how much hull does \g<x> have"),
    (r"what are the guns on (?P<x>.+?)",r"what guns does \g<x> have"),
    (r"which ship is the priciest(?: one)?",r"what is the most expensive ship"),
    (r"what is the lowest[- ]priced ship",r"what is the cheapest ship"),
    (r"which ship flies the fastest",r"what is the fastest ship"),
    (r"where is the (?:nearest|closest) guild ?hall",r"where are the guild halls"),
    (r"what should i call you",r"who are you"),
    (r"what can you help(?: me)? with",r"what can you do"),
    (r"what is the safest way to log out",r"how do I log out safely"),
    (r"am i (?:badly|seriously) hurt",r"am I hurt"),
    (r"am i still bleeding",r"am I bleeding"),
    (r"how much oxygen (?:is|do i have) left",r"how is my oxygen"),
    (r"which ship costs the least",r"what is the cheapest ship"),
    (r"which ship costs the most",r"what is the most expensive ship"),
    (r"what is the strongest fighter",r"what is the best fighter"),
    (r"which ship carries the most(?: cargo)?",r"what ship has the most cargo"),
    (r"where can i unload (?P<x>.+?)",r"where can I sell \g<x>"),
    (r"what cargo should i run with (?P<n>[\d,]+ ?scu)",r"what should I haul with \g<n>"),
    (r"where does (?P<x>[\w' -]{3,30}?) spawn",r"where can I find \g<x>"),
    (r"how does (?:someone|a player|anyone) join (?:a|an) "+_ORG,r"how do I join an org"),
    (r"what does it cost to (?:make|create|start) (?:a|an) "+_ORG,r"how much does it cost to make an org"),
    (r"how many "+_ORG+r"s can (?:one|a) player be in",r"how many orgs can I be in"),
    (r"which gangs (?:run|are in|control) (?P<x>pyro|stanton|nyx)",r"what gangs are in \g<x>"),
    (r"what is your name",r"who are you"),
    (r"what are you able to do",r"what can you do"),
    (r"what can a tier (?P<n>[123]) (?:med )?bed (?:treat|heal)",r"what does a tier \g<n> med bed do"),
    (r"what are med beds for",r"what is a med bed"),
    (r"what is the safe way to log out",r"how do I log out safely"),
    (r"what happens when i bed ?log",r"what does bed logging do"),
    (r"has (?:the |my )?quantum drive spooled",r"is quantum drive ready"),
    (r"am i losing blood",r"am I bleeding"),
    (r"how healthy am i",r"how is my health"),
    (r"(?:will|can) my laser break this one",r"can my laser break this rock"),
    (r"what hauling stops do i have",r"what are my hauling stops"),
    (r"set an? (?P<n>\d{1,3})[- ](?P<unit>minute|second|hour) timer",r"set a timer for \g<n> \g<unit>s")))


def reworded(text):
    """text said the way the parsers know it, or text itself."""
    for pattern,to in FORMS:
        if m:=pattern.match(text):
            said=m.expand(to)
            if text[len(m['lead']):len(m['lead'])+1].isupper():said=said[0].upper()+said[1:]
            return m['lead']+said+m['end']
    return text
