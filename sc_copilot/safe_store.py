"""Write Nexus's small JSON files so a crash, a full disk or a damaged file never costs the player their records.

Every store reads a damaged file as empty, which is right for reading but used to mean that the next save replaced the
whole file with only the newest entry, silently. write() refuses to replace a file it can't read (locked by another
program), sets a damaged one aside as "<name>.damaged-<time>" and only then swaps in the new text, flushed to disk first
because a PC crash right after a save could otherwise leave an empty file.
"""
import os
import tempfile
import time
from pathlib import Path

KEEP=5                    # damaged copies kept per file; the oldest go first
LIMIT=16*1024*1024        # a store file larger than this was not written by Nexus


def damaged(path,*,format=None,limit=LIMIT,check=None):
    """True when path holds something other than a JSON object (with this format tag). A missing file is not damaged.
    check(raw bytes) replaces the JSON test for a file in another format. Raises OSError when the file exists but can't be read, so the caller must not replace it."""
    try:
        with Path(path).open('rb') as stream:raw=stream.read(limit+1)
    except FileNotFoundError:return False
    if len(raw)>limit:return True
    if check is not None:return check(raw)
    from .core import strict_small_json
    try:data=strict_small_json(raw.decode('utf-8'))
    except (ValueError,RecursionError):return True   # UnicodeDecodeError is a ValueError
    return not isinstance(data,dict) or format is not None and data.get('format')!=format


def read(path,*,limit=LIMIT):
    """The JSON object in path, or {} when it is missing or damaged. Raises OSError when it exists but can't be read, so
    use this (not a load() that hides the error) before changing one entry and saving the rest."""
    try:
        with Path(path).open('rb') as stream:raw=stream.read(limit+1)
    except FileNotFoundError:return {}
    if len(raw)>limit:return {}
    from .core import strict_small_json
    try:data=strict_small_json(raw.decode('utf-8'))
    except (ValueError,RecursionError):return {}
    return data if isinstance(data,dict) else {}


def locked(path):
    """True when the file is there but can't be opened just now (another program holds it). What is in memory is then not what
    is on disk, so it must not be saved over it."""
    try:
        with Path(path).open('rb') as stream:stream.read(1)
    except FileNotFoundError:return False
    except OSError:return True
    return False


def set_aside(path):
    """Rename a damaged file next to itself and return the new path."""
    path=Path(path);stamp=time.strftime('%Y%m%d-%H%M%S');target=path.with_name(f'{path.name}.damaged-{stamp}');n=1
    while target.exists():target=path.with_name(f'{path.name}.damaged-{stamp}-{n}');n+=1
    os.replace(path,target)
    old=sorted(path.parent.glob(path.name+'.damaged-*'),key=lambda p:p.name)[:-KEEP]
    for extra in old:
        try:extra.unlink()
        except OSError:pass   # an extra copy is harmless
    return target


def write(path,text,*,format=None,limit=LIMIT,check=None):
    """Replace path with text in one step. Returns where a damaged old file was kept, or None. Raises OSError when not saved."""
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    broken=damaged(path,format=format,limit=limit,check=check)
    fd,temp=tempfile.mkstemp(dir=path.parent,prefix='.'+path.stem+'-')
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as stream:
            stream.write(text);stream.flush();os.fsync(stream.fileno())
        kept=set_aside(path) if broken else None
        os.replace(temp,path)
    finally:
        if os.path.exists(temp):os.unlink(temp)
    return kept
