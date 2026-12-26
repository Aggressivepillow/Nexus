"""Learn the player's repeated wordings (owner request 2026-12-26, Wingman AI's quick commands as the example).

When the local model has picked the same action for the same words three times, the words are remembered and the model is no
longer asked. Nothing else changes: the action still counts as the model's pick, so every rule about asking first applies.
Actions that can't be undone and weapon fire are never learned. Kept in DATA/learned_phrases.json. No Qt.
"""
import json
from pathlib import Path

from . import safe_store

FILE='learned_phrases.json'
FORMAT='nexus-learned-phrases-v1'
TIMES=3
MAX=200
LIMIT=64*1024


def _words(text):
    return ' '.join(''.join(c if c.isalnum() else ' ' for c in str(text).casefold()).split())[:120]


def load(data):
    try:saved=safe_store.read(Path(data)/FILE,limit=LIMIT)
    except OSError:return {}
    rows=saved.get('phrases') if saved.get('format')==FORMAT else None
    if not isinstance(rows,dict):return {}
    return {k:v for k,v in rows.items() if isinstance(v,list) and len(v)==2 and isinstance(v[0],str) and type(v[1]) is int}


def _save(data,rows):
    safe_store.write(Path(data)/FILE,json.dumps({'format':FORMAT,'phrases':rows},ensure_ascii=False),format=FORMAT,limit=LIMIT)


def recall(data,text):
    """The action id learned for these words, or ''."""
    row=load(data).get(_words(text))
    return row[0] if row and row[1]>=TIMES else ''


def note(data,text,action):
    """The model picked this action for these words."""
    from .action_intent import destructive
    from .game_actions import GUESS_ASKS
    words=_words(text)
    if not words or destructive(action) or GUESS_ASKS.search(action):return
    rows=load(data);old=rows.pop(words,None)
    rows[words]=[action,old[1]+1 if old and old[0]==action else 1]
    while len(rows)>MAX:rows.pop(next(iter(rows)))
    try:_save(data,rows)
    except (OSError,ValueError):pass


def forget(data):
    (Path(data)/FILE).unlink(missing_ok=True)
