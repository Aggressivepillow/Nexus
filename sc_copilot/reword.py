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
    (r"where do i get (?P<x>(?:a|an) .+?)",r"where can I buy \g<x>"),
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
