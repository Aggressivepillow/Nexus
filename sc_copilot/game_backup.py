"""Copies of the player's own Star Citizen controls, settings and saved characters, so a patch or a reinstall can't lose them.

Only the files named in PATTERNS are read or written, under the chosen LIVE folder. Nothing from Data.p4k and nothing to
the running game. A restore happens only from the dialog, after a yes, and first backs up what it is about to replace.
"""
import json
import os
import re
import time
from datetime import datetime
from pathlib import Path

from . import eastern
from .keybinds import _walk

PATTERNS=((('user','client','0','Profiles','default'),('actionmaps.xml','attributes.xml','profile.xml')),
          (('user','client','0','Controls','Mappings'),('*.xml',)),
          (('user','client','0','CustomCharacters'),('*.chf',)),
          ((),('user.cfg',)))
MAX_FILE=8*1024*1024
MAX_FILES=200
RUNNING=120      # seconds: a Game.log written this recently means the game is probably open
_WHAT=r'(?:my |the )?(?:(?:star citizen|game) )?(?:controls|key ?binds|bindings|game settings|characters?|settings and controls)'
BACKUP=re.compile(rf'(?:back ?up|save a (?:copy|backup) of) {_WHAT}')
RESTORE=re.compile(rf'restore {_WHAT}(?: backup)?')


def asked(text):
    """'backup' or 'restore' when the whole sentence asks for it, else None."""
    if not isinstance(text,str) or len(text)>120:return None
    phrase=' '.join(text.casefold().strip().rstrip('?.! ').split())
    phrase=re.sub(r'^(?:(?:hey |ok |okay )?nexus[, ]+)?(?:(?:please|can you|could you) )*','',phrase)
    phrase=re.sub(r'[, ]+please$','',phrase)
    return 'backup' if BACKUP.fullmatch(phrase) else 'restore' if RESTORE.fullmatch(phrase) else None


def _files(live):
    """(relative parts, path) for every file worth keeping. Links are left out."""
    for folder,names in PATTERNS:
        base=_walk(live,*[p.lower() for p in folder]) if folder else Path(live)
        if base is None:continue
        try:entries=sorted(base.iterdir(),key=lambda p:p.name.casefold())
        except OSError:continue
        for entry in entries:
            if _wanted(entry.name,names) and entry.is_file() and not entry.is_symlink():yield (*folder,entry.name),entry


def _wanted(name,names):
    low=name.casefold()
    return any(low.endswith(n[1:]) if n.startswith('*') else low==n for n in names)


def _allowed(parts):
    """True when a manifest entry names one of the files above and nothing else."""
    if not isinstance(parts,list) or not parts or not all(isinstance(p,str) and p and p not in ('.','..')
            and not any(c in p for c in '/\\:\0') for p in parts):return False
    return any(tuple(x.casefold() for x in parts[:-1])==tuple(x.casefold() for x in folder) and _wanted(parts[-1],names)
               for folder,names in PATTERNS)


def backup(live,store,now=None):
    """Copy into a new dated folder under store. Returns (folder, how many). ValueError when there is nothing to copy."""
    now=time.time() if now is None else now
    found=[]
    for parts,path in _files(live):
        if len(found)>=MAX_FILES:break
        with path.open('rb') as stream:data=stream.read(MAX_FILE+1)
        if len(data)<=MAX_FILE:found.append((parts,data))
    if not found:raise ValueError('I found no controls, settings or characters to copy.')
    stamp=eastern.wall(now).strftime('%Y-%m-%d %H.%M.%S');store=Path(store);folder=store/stamp;n=2
    while folder.exists():folder=store/f'{stamp} ({n})';n+=1
    for parts,data in found:
        target=folder.joinpath('files',*parts);target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
    (folder/'manifest.json').write_text(json.dumps({'files':[list(p) for p,_ in found]}),encoding='utf-8')   # last: marks it complete
    return folder,len(found)


def title(name):
    """A backup folder's name (Eastern time, kept 24-hour so folders sort) as it is shown: '2026-12-27 3:05:09 PM'."""
    try:return eastern.stamp(datetime.strptime(name[:19],'%Y-%m-%d %H.%M.%S'),True)+name[19:]
    except ValueError:return name


def listing(store):
    """Complete backups, newest first."""
    try:folders=[f for f in Path(store).iterdir() if (f/'manifest.json').is_file()]
    except OSError:return []
    return sorted(folders,key=lambda f:f.name,reverse=True)


def game_open(live,now=None):
    log=_walk(live,'game.log')
    try:return log is not None and (time.time() if now is None else now)-log.stat().st_mtime<RUNNING
    except OSError:return False


def restore(folder,live,store,now=None):
    """Put a backup's files back. The current files are backed up first. Returns (how many, folder of that safety copy)."""
    folder=Path(folder)
    if game_open(live,now):raise ValueError('Close Star Citizen first, then restore.')
    with (folder/'manifest.json').open('rb') as stream:data=json.loads(stream.read(256*1024).decode('utf-8'))
    listed=data.get('files') if isinstance(data,dict) else None
    if not isinstance(listed,list) or not listed or len(listed)>MAX_FILES or not all(map(_allowed,listed)):
        raise ValueError('That backup is damaged, so nothing was changed.')
    ready=[]
    for parts in listed:
        source=folder.joinpath('files',*parts)
        if source.is_symlink() or not source.is_file() or source.stat().st_size>MAX_FILE:raise ValueError('That backup is incomplete, so nothing was changed.')
        ready.append((parts,source.read_bytes()))
    try:safety=backup(live,store,now)[0]
    except ValueError:safety=None      # nothing there now, so nothing to lose
    for parts,data in ready:
        target=Path(live)
        for part in parts:     # use the spelling already on disk, and never write through a link
            target=_walk(target,part.lower()) or target/part
            if target.is_symlink():raise ValueError(f'{part} is a link, so I did not write through it.')
        target.parent.mkdir(parents=True,exist_ok=True)
        temp=target.with_name(target.name+'.nexus-new');temp.write_bytes(data);os.replace(temp,target)
    return len(ready),safety
