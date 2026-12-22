"""The player's own sound files, played when something happens (owner request 2026-12-22, a Wingman AI feature as the example).

A chosen file is copied to DATA/sounds as <event>__<its name>, so it keeps working when the original is moved, and no path is saved
anywhere. Files are only ever played, never opened as anything else. What happened comes from the same two sources as the reactions
(the live game log and the telemetry), through a Reactor of its own, so the sounds also work with the reactions switched off.
"""
import os
import re
import shutil
from pathlib import Path

from .anticipation import lit
from .reactions import Reactor,TTL

MAX_BYTES=20*1024*1024
SECONDS=10             # a longer file is cut off: the microphone is closed while it plays
WAIT=3                 # seconds a sound waits for the player to finish talking
TYPES=('.wav','.mp3','.ogg','.flac','.m4a')
# key -> what it is called in the list. In order of importance: a sound is only cut off by one above it.
EVENTS={
    'missile':'Missile warning','death':'You died','ship-lost':'You lost your ship','injury':'You got injured','crime-up':'Your CrimeStat went up',
    'kill':'You destroyed a ship','contract-complete':'Contract complete','contract-failed':'Contract failed','hangar-ready':'Your hangar is ready',
    'contract-accepted':'Contract accepted','paid':'Money came in','crime-clear':'Your CrimeStat is clear','objective-complete':'Objective done',
    'respawn':'Back after dying','arrived':'Quantum jump finished','jump':'Quantum jump started','landed':'Landed','takeoff':'Took off','aboard':'Boarded a ship',
}
FROM_LOG=frozenset(('ship-lost','injury','kill','contract-complete','contract-failed','contract-accepted','hangar-ready','objective-complete'))   # need the live game log
SAME_AS={'contract-paid':'paid'}
RANK={key:i for i,key in enumerate(EVENTS)}


class Watcher:
    """Turns log events and telemetry frames into event keys."""
    def __init__(self):self.reactor=Reactor();self.before=None;self.at=None

    def update(self,events,values,life,now,ship=lambda name:''):
        """events: game_log events since the last call. values: a fresh telemetry frame or {}. life: None, 'downed' or 'dead'."""
        found=[]
        for event in events:
            if event.kind=='kill':found.append('kill')
            elif event.kind=='ship-lost':found.append('ship-lost')
            else:self.reactor.event(event,now)
        if values:self.reactor.update(values,now,ship=ship(values.get('ship_class')))
        found+=[SAME_AS.get(r.kind,r.kind) for r in self.reactor.waiting];self.reactor.waiting=[]
        now_is={'life':life,'landed':values.get('landed'),'jump':values.get('qt_state')=='traveling','missile':lit(values,'missile')} if values else None
        if now_is is not None and self.before is not None and now-self.at<=TTL:
            was=self.before
            if life=='dead' and was['life']!='dead':found.append('death')
            if life is None and was['life']=='dead':found.append('respawn')
            if now_is['missile'] and not was['missile']:found.append('missile')
            if now_is['jump'] and not was['jump']:found.append('jump')
            if was['landed'] is False and now_is['landed'] is True:found.append('landed')
            if was['landed'] is True and now_is['landed'] is False:found.append('takeoff')
        if now_is is not None:self.before=now_is;self.at=now
        return sorted({key for key in found if key in EVENTS},key=RANK.get)


# The files --------------------------------------------------------------------------------------------------------
class Library:
    def __init__(self,folder):self.folder=Path(folder)

    def _all(self,key):
        if key not in EVENTS:return []
        try:return sorted(p for p in self.folder.iterdir() if p.name.startswith(key+'__') and p.suffix.lower() in TYPES and p.is_file())
        except OSError:return []

    def file(self,key):return next(iter(self._all(key)),None)

    def name(self,key):
        path=self.file(key);return path.name[len(key)+2:] if path else ''

    def choose(self,key,source):
        """Copy a file in as the sound for this event. Raises ValueError with a message for the player, or OSError."""
        source=Path(source)
        if key not in EVENTS:raise ValueError('Pick an event first.')
        if source.suffix.lower() not in TYPES:raise ValueError('Pick a sound file: '+', '.join(t[1:].upper() for t in TYPES)+'.')
        if not source.is_file():raise ValueError('That file is not there any more.')
        size=source.stat().st_size
        if not size:raise ValueError('That file is empty.')
        if size>MAX_BYTES:raise ValueError(f'That file is larger than {MAX_BYTES//1024//1024} MB. Pick a shorter sound.')
        name=' '.join(re.sub(r"[^\w .,'()-]+",' ',source.stem).split())[:60].strip(' .') or 'sound'
        target=self.folder/f'{key}__{name}{source.suffix.lower()}';self.folder.mkdir(parents=True,exist_ok=True)
        part=self.folder/f'{key}.part'
        try:
            with source.open('rb') as read,part.open('wb') as write:shutil.copyfileobj(read,write,1024*1024)
            if part.stat().st_size>MAX_BYTES:raise ValueError('That file is still being written. Try again in a moment.')
            old=[p for p in self._all(key) if p!=target];os.replace(part,target)
        finally:part.unlink(missing_ok=True)
        for path in old:path.unlink(missing_ok=True)
        return target

    def remove(self,key):
        for path in self._all(key):path.unlink(missing_ok=True)
