"""The player's own phrases: "when I say going dark, turn off the lights" (owner request 2026-12-22, Wingman AI's own commands as the
example; ideas only, none of its code).

A phrase stands for one thing: either one sentence Nexus already understands, or a fixed line Nexus says back. The sentence is put in
the place of the phrase before anything else looks at it, so it takes the same filters, limits and confirmations as when the player
says it in full. Phrases for several game actions stay out until CIG says they are allowed (owner decision 2026-12-22), and so do the
actions that can't be undone.

The microphone hears all talk in the room, so only the whole phrase counts, it has at least two words, and it may not mean something
to Nexus already. Pure apart from the file; the card and the window glue are in own_phrases_qt.py.
"""
import json
import re
from pathlib import Path

from . import safe_store

FILE='own_phrases.json'
FORMAT='nexus-own-phrases-v1'
MAX_PHRASES=60
MAX_PHRASE=60
MAX_TEXT=200
DO='do'
SAY='say'
LEAD=re.compile(r'^(?:(?:hey|ok|okay) )?(?:nexus )?(?:please )?')
# People say these to each other all the time, so they would go off by accident.
EVERYDAY=frozenset(("let's go",'lets go','here we go','get ready','good job','well done','thank you','thanks a lot','oh no','oh my god','come on','all right','of course','no way','hold on',
                    'wait a minute','one second','one moment','good night','good morning','i know',"i don't know",'nice one','nice shot','watch out','look out',"let's do it",'lets do it','good luck',
                    'see you','excuse me','not yet','right now','i see','i think so','you know',"that's right",'be right back','oh yeah','oh well','never mind'))
TEACH=re.compile(r"^(?:(?:hey |ok |okay )?nexus[, ]+)?(?:please )?(?:when|whenever|if|every time) i say[:,]? (?:[\x22\u201c](?P<quoted>[^\x22\u201c\u201d]{1,100})[\x22\u201d][,:]? (?:then )?|(?P<phrase>.{1,100}?)(?:, ?(?:then |and )?| then |: ?))(?P<text>.+)$",re.I)
LINE=re.compile(r"^(?:(?:you |just |please |i want you to )*)(?:say|answer|reply|respond)(?: (?:with|by saying))?[:,]? (?P<line>.+)$",re.I)
MEANS=re.compile(r"^(?:(?:that|it) means|i mean|i want you to|you should|you|please)[:,]? ",re.I)
LIST=re.compile(r"(?:(?:what are|list|show|tell me|show me) (?:all )?my (?:own |saved )?phrases|(?:what|which) phrases (?:did i teach you|do you know|have i taught you))")
FORGET=re.compile(r"(?:forget|delete|remove) (?:the|my) phrase (?P<phrase>.+)")
QUOTES='"\u201c\u201d\u2018\u2019\''


def folded(text):
    """Lower-case words without punctuation or a leading "Nexus, please"; '' when unusable."""
    if not isinstance(text,str) or len(text)>300 or text.lstrip().startswith('/') or any(ord(c)<32 for c in text):return ''
    words=' '.join(re.sub(r"[^\w' ]+|_",' ',text.casefold().replace('\u2019',"'")).split())
    return LEAD.sub('',words,count=1)


def tidy(text):return ' '.join(text.split()).strip().strip(QUOTES+' ').strip() if isinstance(text,str) and not any(ord(c)<32 and c!='\t' for c in text) else ''


def meaning(text,catalog=(),bindings=None):
    """What kind of request text is when the player says it, or None when Nexus would leave it alone. Nothing is run."""
    from .banter import JOKE,egg_key,phrase as banter_phrase
    from .conversation import kind as talk_kind
    from .copilot_voice import wake_command
    from .game_input_policy import background_allowed
    from .session_memory import SessionMemory
    kind=wake_command(text,(),catalog=catalog or (),bindings=bindings or {})
    if kind is None and background_allowed(text,(),assisted=False):kind='question'
    if kind is None and (JOKE.fullmatch(banter_phrase(text)) or egg_key(text)):kind='banter'
    return kind or talk_kind(SessionMemory(),text,catalog or ())


def refusal(text,catalog=(),bindings=None):
    """'' when text is one request a phrase may stand for, else why not."""
    from .action_intent import explicit
    from .conversation import parts
    from .game_actions import destructive,parse as action_parse
    from .power_plans import request as power_request
    if text.startswith('/'):return 'Write it as you would say it, not as a slash command.'
    if explicit(text):return 'That can\'t be undone, so it always has to be said in full.'
    if parts(text) is not None or power_request(text):return 'A phrase can stand for one ship action only. Several at once are on hold until CIG says they are allowed.'
    asked=action_parse(text,catalog or (),bindings or {})
    if asked and asked[0]=='propose' and destructive(asked[1][0].name):return 'That can\'t be undone, so it always has to be said in full.'
    kind=meaning(text,catalog,bindings)
    if kind in ('confirm','quiet','undo','reply','multi','power'):return 'That only works right after something else, so a phrase can\'t stand for it.' if kind!='quiet' else 'For that there are your own stop phrases, under Settings, Listening.'
    if kind is None:return f'I don\'t understand "{text[:80]}" when you say it, so the phrase would do nothing. Try it on its own first.'
    return ''


def unusable(phrase,catalog=(),bindings=None):
    """'' when these (folded) words can be a phrase, else why not."""
    from .conversation import YES,NO
    if not phrase or len(phrase)>MAX_PHRASE:return f'Use a phrase of 2 or more words, {MAX_PHRASE} letters at most.'
    if len(phrase.split())<2 or len(phrase)<6:return 'Use at least two words, so ordinary talk can\'t set it off.'
    if phrase in EVERYDAY or phrase in YES or phrase in NO:return 'People say that all the time, so it could go off by accident. Pick something more unusual.'
    if meaning(phrase,catalog,bindings) is not None:return f'"{phrase}" already means something to me. Pick other words.'
    return ''


def clean(raw):
    """A stored entry, or None when it is not one."""
    if not isinstance(raw,dict):return None
    phrase=folded(raw.get('phrase'));text=tidy(raw.get('text'));does=raw.get('does')
    return {'phrase':phrase,'does':does,'text':text} if does in (DO,SAY) and 0<len(phrase)<=MAX_PHRASE and 0<len(text)<=MAX_TEXT else None


class Phrases:
    def __init__(self,data_dir):
        self.path=Path(data_dir)/FILE
        try:self.items=self._read()
        except OSError:self.items=[]

    def _read(self):
        rows=safe_store.read(self.path).get('phrases');kept={}
        for item in map(clean,rows[:MAX_PHRASES*2] if isinstance(rows,list) else ()):
            if item is not None:kept.setdefault(item['phrase'],item)
        return list(kept.values())[:MAX_PHRASES]

    def _change(self,change):
        """Read again, change, write: a list that can't be read right now is never replaced."""
        items=change(self._read())
        safe_store.write(self.path,json.dumps({'format':FORMAT,'phrases':items},ensure_ascii=False,indent=1),format=FORMAT);self.items=items

    def find(self,text):
        phrase=folded(text)
        return next((i for i in self.items if i['phrase']==phrase),None) if phrase else None

    def add(self,phrase,does,text,*,catalog=(),bindings=None,taken=lambda phrase:False):
        """Save a phrase, or change what it stands for. Raises ValueError with a message for the player, or OSError."""
        phrase=folded(phrase);text=tidy(text)
        problem=unusable(phrase,catalog,bindings) or (f'"{phrase}" calls someone on your crew. Pick other words.' if taken(phrase) else '')
        if problem:raise ValueError(problem)
        if does not in (DO,SAY) or not text or len(text)>MAX_TEXT:raise ValueError(f'Write what the phrase stands for, in {MAX_TEXT} letters at most.')
        if does==DO and (problem:=refusal(text,catalog,bindings)):raise ValueError(problem)
        def change(items):
            left=[i for i in items if i['phrase']!=phrase]
            if len(left)>=MAX_PHRASES:raise ValueError(f'That would be more than {MAX_PHRASES} phrases. Remove one first.')
            return [*left,{'phrase':phrase,'does':does,'text':text}]
        self._change(change);return self.find(phrase)

    def remove(self,phrase):
        """True when there was one. Raises OSError when not saved."""
        phrase=folded(phrase)
        if not any(i['phrase']==phrase for i in self.items):return False
        self._change(lambda items:[i for i in items if i['phrase']!=phrase]);return True


def teaching(text):
    """(phrase, does, text) from "when I say going dark, turn off the lights" or "..., answer good luck out there", else None."""
    if not isinstance(text,str) or len(text)>400 or any(ord(c)<32 for c in text):return None
    match=TEACH.match(' '.join(text.split()))
    if match is None:return None
    phrase=tidy(match['quoted'] or match['phrase']);rest=match['text'].strip();line=LINE.match(rest)
    if line:return phrase,SAY,tidy(line['line'])
    return phrase,DO,tidy(MEANS.sub('',rest,count=1)).rstrip('.')


def managing(text):
    """('list', None), ('forget', phrase) or None."""
    phrase=folded(text).rstrip()
    if LIST.fullmatch(phrase):return 'list',None
    match=FORGET.fullmatch(phrase)
    return ('forget',match['phrase']) if match else None


def described(item):return f'"{item["phrase"]}": '+(f'I say "{item["text"]}"' if item['does']==SAY else item['text'])


def listed(items):
    if not items:return 'You have no phrases of your own yet. Say, for example: when I say going dark, turn off the lights.'
    head=f'You taught me {len(items)} phrase{"s" if len(items)!=1 else ""}. '
    return head+'; '.join(described(i) for i in items[:8])+('.' if len(items)<=8 else f'; and {len(items)-8} more in Settings, Commands.')
