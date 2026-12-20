"""Graceful handling of misheard speech: NATO spelling and "did you mean" suggestions from local names.

Pure and local. Suggestions come only from names Nexus already holds (ship and place records, the game's action
list), never from the model, and a suggestion is only applied after the player says yes.
"""
import difflib
import re
from .game_actions import normalized

NATO={'alfa':'A','alpha':'A','bravo':'B','charlie':'C','delta':'D','echo':'E','foxtrot':'F','fox':'F','golf':'G',
      'hotel':'H','india':'I','juliet':'J','juliett':'J','kilo':'K','lima':'L','mike':'M','november':'N','oscar':'O',
      'papa':'P','quebec':'Q','romeo':'R','sierra':'S','tango':'T','uniform':'U','victor':'V','whiskey':'W','whisky':'W',
      'xray':'X','x-ray':'X','yankee':'Y','zulu':'Z','zero':'0','one':'1','two':'2','three':'3','four':'4','five':'5',
      'six':'6','seven':'7','eight':'8','nine':'9','niner':'9','dash':'-','space':' '}
SPELL_PREFIX=re.compile(r"^(?:(?:it'?s |that'?s )?(?:spelled|spelling|spell(?:ed)? it|i spell(?:ed)? it|it is spelled)[, :]+)")
# Words too common to be a misheard name.
COMMON=frozenset('''about above after again against all also always and another any are around back been before being
below between both but call can cargo check come could did does doing done down during each fast first from front give
going good have having help here hold home into just keep know last left like long look make many more most much must
need next nothing now off once only open other over please power quick quickly ready really right same should ship
show some something start still stop take tell than that their them then there these they thing think this those
through time turn under until very want what when where which while will with would your yours ours mine sure okay
yeah nope thanks thank going gonna wanna let lets engine engines shields shield lights light gear doors door land
landing route plot mode switch'''.split())
MAX_VOCAB=6000


def spelled(text):
    """Letters from NATO spelling ("romeo alpha india lima" -> "RAIL"), or None when text is not spelling."""
    phrase=normalized(text)
    if not phrase or len(phrase)>240:return None
    phrase=SPELL_PREFIX.sub('',phrase,count=1)
    words=re.findall(r"[a-z]+(?:-[a-z]+)?",phrase)
    if len(words)<2 or len(words)>24:return None
    letters=[NATO.get(w) for w in words]
    known=sum(1 for c in letters if c is not None)
    if known<2 or known<len(words)*0.8:return None
    out=''.join(c for c in letters if c is not None).strip()
    return out if any(c.isalnum() for c in out) else None


def vocabulary(names):
    """Distinct words of 4+ letters from known names, keeping their display casing. names: iterable of strings."""
    words={}
    for name in names:
        if not isinstance(name,str) or len(name)>120:continue
        for word in re.findall(r"[A-Za-z][A-Za-z0-9'\-]{3,}",name):
            words.setdefault(word.casefold(),word)
            if len(words)>=MAX_VOCAB:return words
    return words


def suggestion(text,words):
    """(heard_word, suggested_word) for the first word that looks like a misheard known name, else None."""
    phrase=normalized(text)
    if not phrase or not words:return None
    keys=list(words)
    for word in re.findall(r"[a-z][a-z0-9'\-]{3,}",phrase):
        if word in words or word in COMMON:continue
        close=difflib.get_close_matches(word,keys,n=1,cutoff=0.75)
        if close:return word,words[close[0]]
    return None


def closest(spelling,words,limit=2):
    """Known names closest to a spelled word, best first."""
    if not spelling or not words:return []
    key=spelling.casefold()
    if key in words:return [words[key]]
    prefix=[words[k] for k in words if k.startswith(key)][:limit]
    return prefix or [words[k] for k in difflib.get_close_matches(key,list(words),n=limit,cutoff=0.6)]


def replace_word(text,heard,word):
    return re.sub(r'(?<![\w])'+re.escape(heard)+r'(?![\w])',word,normalized(text),count=1)


def ask(text,words,uncertain=False):
    """(spoken question, corrected text or None). corrected is what a "yes" would run."""
    found=suggestion(text,words)
    if found:
        heard,word=found
        return f'{heard.title()} doesn\'t ring a bell. Did you mean {word}? Say yes, or spell it in NATO letters.',replace_word(text,heard,word)
    shown=' '.join(str(text).split())[:80]
    if uncertain:return f'I\'m not sure I heard that right. Did you say "{shown}"? Say yes, or say it again.',' '.join(str(text).split())
    return 'I didn\'t catch a question or a command there. Say it again, or spell a name in NATO letters, like romeo alpha india lima.',None
