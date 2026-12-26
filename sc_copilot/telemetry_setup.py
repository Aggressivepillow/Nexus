"""One switch that sets Star Citizen up for CIG's telemetry (owner request 2026-12-26, as in Wingman AI).

It edits only the lines below in the game's user.cfg, after the player's yes, keeping a copy of the file first. The names are the ones
CIG's SDK page lists. The game reads user.cfg when it starts. The passphrase has to be in that file as plain text for the game to use it:
one already there is kept, else the one Nexus has stored, else a new random one.
"""
import re
import secrets
import time
from pathlib import Path

from .official_telemetry import valid_passphrase
from .starstrings import MAX_CFG,_atomic_write,find_user_cfg

ENABLED='server.game.telemetry.enabled'
ACTIONS='server.game.telemetry.trigger.actions.enabled'
PASSPHRASE='server.game.telemetry.passphrase'
KEEP=5


def _line(name):return re.compile(r'^\s*'+re.escape(name)+r'\s*(?:=|\s)\s*(.*?)\s*$',re.I)


def value(text,name):
    """The last value the file gives name, or None."""
    found=None;pattern=_line(name)
    for line in text.splitlines():
        if m:=pattern.match(line):found=m[1]
    return found


def put(text,name,new):
    """text with exactly one `name = new` line, every other line as it was."""
    newline='\r\n' if '\r\n' in text else '\n';pattern=_line(name);lines=text.splitlines()
    at=[i for i,l in enumerate(lines) if pattern.match(l)]
    if at:
        lines[at[0]]=f'{name} = {new}'
        for i in reversed(at[1:]):del lines[i]
    else:lines.append(f'{name} = {new}')
    return newline.join(lines)+newline


def changed(text,on,stored=None):
    """(new user.cfg text, the passphrase in it or None)."""
    if not on:
        for name in (ENABLED,ACTIONS):
            if value(text,name) is not None:text=put(text,name,'0')
        return text,None
    phrase=value(text,PASSPHRASE)
    if not (phrase and valid_passphrase(phrase)):
        phrase=stored if stored and valid_passphrase(stored) and stored==stored.strip() else secrets.token_urlsafe(24)
        text=put(text,PASSPHRASE,phrase)
    return put(put(text,ENABLED,'1'),ACTIONS,'1'),phrase


def read(live):
    """(path, bytes, text) of user.cfg; empty when there is none. Raises OSError/ValueError."""
    cfg=find_user_cfg(live)
    if not cfg.exists():return cfg,b'',''
    if cfg.stat().st_size>MAX_CFG:raise ValueError('user.cfg is unexpectedly large; not changed.')
    raw=cfg.read_bytes()
    try:return cfg,raw,raw.decode('utf-8-sig')
    except UnicodeDecodeError:return cfg,raw,raw.decode('cp1252','replace')


def is_on(live):
    try:text=read(live)[2]
    except (OSError,ValueError):return False
    return value(text,ENABLED)=='1'


def apply(live,data_dir,on,stored=None,now=None):
    """Back up, then write. Returns the passphrase to connect with (None when switching off). Raises OSError/ValueError."""
    live=Path(live)
    if not live.is_dir():raise ValueError('The Star Citizen folder was not found.')
    cfg,raw,text=read(live);new,phrase=changed(text,on,stored)
    if new!=text:
        if raw:
            folder=Path(data_dir)/'telemetry-backups'
            _atomic_write(folder/(time.strftime('user-%Y%m%d-%H%M%S',time.localtime(now))+'.cfg'),raw)
            for old in sorted(folder.glob('user-*.cfg'))[1:-KEEP]:old.unlink(missing_ok=True)     # the first stays
        bom=b'\xef\xbb\xbf' if raw.startswith(b'\xef\xbb\xbf') else b''
        _atomic_write(cfg,bom+new.encode('utf-8'))
    return phrase
