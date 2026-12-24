"""Reputation the player told Nexus about ("I'm junior with Covalex"), kept on this PC between sessions.

Telemetry has no reputation or rank, so this is the player's word, never verified game state, and every line that
uses it says so. Per organisation it keeps the stated rank, the date it was stated and how many tracked contracts
from that organisation's contract giver were finished since. That count drives an occasional "worth checking your
rank" tip (anticipation.py). Bounded JSON in the data folder; nothing is kept in private mode; "forget my reputation"
deletes it. No network.
"""
import datetime
import json
import re
from pathlib import Path

MAX_ORGS=30
MAX_BYTES=64*1024
MAX_TEXT=40
CHECK_EVERY=3           # Finished contracts for one organisation between "worth checking your rank" tips.
NAME=re.compile(r'[^\w .\'&-]+')
FORGET=re.compile(r"^(?:please )?(?:forget|clear|reset|delete) (?:my |all my |the )?(?:reputation|reputations|ranks|rank notes|reputation notes)$")


def clean(value,limit=MAX_TEXT):
    if not isinstance(value,str):return ''
    return ' '.join(NAME.sub(' ',value).split())[:limit].strip()


def key(org):
    return clean(org).casefold()


def title(text):
    return ' '.join(w if w.isupper() else w[:1].upper()+w[1:] for w in text.split())


class Reputation:
    def __init__(self,path=None,*,today=None):
        self.path=Path(path) if path is not None else None
        self.today=today or (lambda:datetime.date.today().isoformat())
        self.private=False;self.unread=False      # unread: the saved file was locked, so entries are not all there is
        self.entries={}   # key -> {'org': str, 'rank': str, 'since': 'YYYY-MM-DD', 'done': int}
        self.load()

    def load(self):
        self.entries={};self.unread=False
        if self.path is None:return
        try:
            with self.path.open('rb') as stream:raw=stream.read(MAX_BYTES+1)
            if len(raw)>MAX_BYTES:return
            from .core import strict_small_json
            data=strict_small_json(raw.decode('utf-8'))
        except FileNotFoundError:return
        except OSError:self.unread=True;return
        except (ValueError,RecursionError):return
        items=data.get('orgs') if isinstance(data,dict) else None
        if not isinstance(items,list):return
        for item in items[:MAX_ORGS]:
            if not isinstance(item,dict):continue
            org=clean(item.get('org'));rank=clean(item.get('rank'),20);since=item.get('since');done=item.get('done')
            if not org or not rank or not isinstance(since,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',since):continue
            self.entries[key(org)]={'org':org,'rank':rank,'since':since,'done':done if type(done) is int and 0<=done<=10000 else 0}

    def save(self):
        if self.path is None or self.private:return False
        if self.unread:
            new=self.entries;self.load()
            unread=self.unread;self.entries={**self.entries,**new}
            if unread:return False      # kept in memory; the next save tries again
        try:
            from .safe_store import write
            write(self.path,json.dumps({'orgs':list(self.entries.values())},indent=1),limit=MAX_BYTES)
        except OSError:return False
        return True

    def state(self,org,rank):
        """The player said their rank with org. Starts the finished-contract count again. Returns True when kept."""
        org=clean(org);rank=clean(rank,20).casefold()
        if self.private or not org or not rank:return False
        k=key(org)
        if k not in self.entries and len(self.entries)>=MAX_ORGS:
            oldest=min(self.entries,key=lambda e:self.entries[e]['since']);del self.entries[oldest]
        self.entries[k]={'org':org,'rank':rank,'since':self.today(),'done':0}
        self.save();return True

    def match(self,giver):
        """The entry whose organisation names this contract giver (either name inside the other), or None."""
        g=key(giver)
        if not g:return None
        best=None
        for k,entry in self.entries.items():
            if (k in g or g in k) and (best is None or len(k)>len(best)):best=k
        return self.entries[best] if best else None

    def completed(self,giver):
        """A tracked contract from giver was finished. Returns the updated entry, or None when no rank is known."""
        entry=self.match(giver)
        if entry is None or self.private:return None
        entry['done']=min(10000,entry['done']+1);self.save()
        return entry

    def forget(self):
        self.entries={};self.unread=False
        if self.path is not None:
            try:self.path.unlink()
            except FileNotFoundError:pass
            except OSError:return self.save() or False
        return True

    def summary(self):
        """One line for the model prompt, labelled as unverified ('' when nothing is known)."""
        if not self.entries:return ''
        parts=[f"{e['rank']} with {e['org']} (said {e['since']}, {e['done']} contract{'s' if e['done']!=1 else ''} finished since)" for e in list(self.entries.values())[:8]]
        return 'Player said earlier (unverified, telemetry has no reputation): '+'; '.join(parts)+'.'
