"""Playful ways to ask for the shady stuff: "I would like to perform crime", "how about we turn evil" (owner request 2026-12-27).

The answer is the best saved trade run that carries illegal goods and the illegal contracts in the saved records.
A whole sentence has to be one of these, so ordinary talk about crime is left alone. Read only: no model, nothing
fetched, nothing sent to the game.
"""
import random
import re

_GO=r"(?:let's|let us|how about we|how about|what if we|can we|shall we|why don't we|we should|time to|i would like to|i'd like to|i want to|i wanna|i'm ready to|i am ready to|we're going to|i'm going to|i'm gonna)"
_DO=r"(?:do|perform|commit)(?: (?:a|an|some|a little|a bit of|a few|the))?(?: little)? crimes?"
_BE=r"(?:turn(?:ing)?|go(?:ing)?|be(?:come|ing)?|get(?:ting)?) (?:(?:a little|a bit|full|totally|a|an) )?(?:evil|bad|rogue|criminals?|outlaws?|(?:the )?bad guys?|villains?|shady|illegal)"
_ACT=(_DO+"|"+_BE+r"|break (?:the law|some laws?|bad)|(?:join|embrace|go to|turn to|cross over to) the dark side|choose crime"
      r"|smuggle (?:something|some stuff|some things|some contraband|some goods)|do something (?:illegal|shady|evil|bad)")
_SAID=(r"(?:"+_GO+r" )?(?:"+_ACT+r")"
       r"|(?:it's )?(?:crime|evil|villain) (?:time|o'clock|mode)|(?:time for|let's have) (?:a little |some )?crimes?"
       r"|(?:activate|engage|enable) (?:crime|evil|villain|outlaw|criminal) mode"
       r"|i(?:'m| am) (?:feeling )?(?:evil|criminal|villainous|like a criminal)(?: today| tonight)?"
       r"|i(?:'m| am) (?:entering|starting) my villain (?:arc|era)|(?:begin|start) (?:the|my) villain (?:arc|era)")
PHRASE=re.compile(r"(?:"+_SAID+r")")
OPENERS=('Crime it is.','Evil mode engaged.','I saw nothing.','Excellent. I never liked paperwork anyway.',
         'Very well, partner in crime.','Hiding my halo now.')
CAUGHT='Getting caught can cost you the cargo and raise your CrimeStat.'
ASK={'scu':None,'budget':None,'place':None,'illegal':'only'}
CONTRACTS={'activity':None,'system':None,'illegal':True}


def parse(text):
    """True when the whole sentence is one of the playful crime phrases, else None. Pure."""
    if not isinstance(text,str) or not 3<=len(text.strip())<=120:return None
    t=' '.join(re.sub(r"[^a-z' ]+",' ',text.casefold().replace('\u2019',"'")).split())
    t=re.sub(r"^(?:(?:hey|ok|okay|alright|all right|so|well|nexus|copilot|co pilot) )+",'',t)
    t=re.sub(r"(?: (?:nexus|copilot|co pilot|please|today|tonight|now))+$",'',t)
    return True if PHRASE.fullmatch(t) else None


def reply(kb,values=None,*,spoken=False,now=None,pick=random.choice):
    """The opener, the best run with illegal goods, the illegal contracts and what getting caught costs."""
    from . import contract_ask,trade_ask
    run=trade_ask.reply(kb,ASK,values,spoken=spoken,now=now)
    jobs=contract_ask.reply(kb,CONTRACTS,values,spoken=spoken)
    return (' ' if spoken else '\n\n').join((pick(OPENERS),run,jobs,CAUGHT))
