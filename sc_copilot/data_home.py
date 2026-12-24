"""Where Nexus keeps the player's data: %LOCALAPPDATA%\\Nexus, which was %LOCALAPPDATA%\\SC-CoPilot up to 0.9.37.

The old folder is renamed, never copied, so nothing is downloaded again and a rename that does not work changes nothing. A hidden junction
is left at the old name: saved settings hold full paths into the folder, and an older Nexus looks there. Imports nothing from the package,
because `core.DATA` is fixed at import and `move` has to run before that.
"""
import os
from pathlib import Path

NAME='Nexus'
OLD='SC-CoPilot'
MARKERS=('knowledge.sqlite','desktop-settings.json','setup-seen','window.ini','nexus.lock','startup-error.log')
HIDDEN=0x2


def root():return Path(os.environ.get('LOCALAPPDATA') or Path.home())


def ours(folder):return any((folder/name).exists() for name in MARKERS)


def taken(folder):
    """True when something else already uses this name: another program may also call its folder "Nexus"."""
    return folder.exists() and (not folder.is_dir() or any(folder.iterdir()))


def locate(base=None):
    """The data folder to use. Changes nothing."""
    base=Path(base or root());new=base/NAME;old=base/OLD
    if ours(new):return new
    if old.is_dir() or taken(new):return old
    return new


def current(path,base=None):
    """A path saved before the rename, under its new name. The link at the old name can't be relied on: Windows refuses to follow it
    in a program that Setup started with RedirectionGuard on, and in whatever that program starts later."""
    if not path or base is None and os.environ.get('SC_COPILOT_DATA'):return path
    base=Path(base or root());old=os.path.normcase(str(base/OLD));plain=os.path.normcase(path)
    if plain!=old and not plain.startswith(old+os.sep):return path
    return str(base/NAME)+path[len(old):] if ours(base/NAME) else path


def is_link(path):return os.path.islink(path) or getattr(os.path,'isjunction',lambda _:False)(path)


def junction(target,link):
    import _winapi
    _winapi.CreateJunction(str(target),str(link))


def hide(path):
    if os.name=='nt':
        import ctypes
        ctypes.windll.kernel32.SetFileAttributesW(str(path),HIDDEN)      # on a junction this hides the junction, not its target


def move(base=None,link=junction):
    """Rename the old data folder once. True when it was moved. Every failure leaves the old folder where it was."""
    if base is None and (os.name!='nt' or os.environ.get('SC_COPILOT_DATA') or not os.environ.get('LOCALAPPDATA')):return False
    base=Path(base or root());new=base/NAME;old=base/OLD
    try:
        if is_link(old) or not old.is_dir() or ours(new) or taken(new):return False
        (old/'nexus.lock').unlink(missing_ok=True)      # Windows refuses this while a Nexus is running; a left-over one is safe to remove
        if new.exists():new.rmdir()
        os.rename(old,new)
    except OSError:return False
    try:link(new,old)
    except (OSError,ImportError,AttributeError):
        try:os.rename(new,old)
        except OSError:return True      # moved and could not move back: locate() finds the new folder
        return False
    try:hide(old)
    except OSError:pass
    return True
