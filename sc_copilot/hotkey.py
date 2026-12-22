"""Global keys the player picks: registered Windows hotkeys, no keyboard hooks or injected input.

Windows gives a registered key to Nexus alone, so the game no longer gets it. A bare letter, digit or arrow is therefore refused:
one key on its own must be a function key or one of the few others in ALONE, anything else needs Ctrl or Alt.
"""
import ctypes
import sys

HOTKEY_ID=0x5343
STOP_ID=0x5344
WM_HOTKEY=0x0312
NOREPEAT=0x4000
DEFAULT='Ctrl+Alt+F9'
MODIFIERS={'Ctrl':0x0002,'Alt':0x0001,'Shift':0x0004}      # in the order they are written
FUNCTION={f'F{n}':0x6F+n for n in range(1,25)}
ALONE={**FUNCTION,'Pause':0x13,'Scroll Lock':0x91,'Insert':0x2D,'Home':0x24,'End':0x23,'Page Up':0x21,'Page Down':0x22}
KEYS={**ALONE,**{c:ord(c) for c in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'},'Space':0x20,'Left':0x25,'Up':0x26,'Right':0x27,'Down':0x28}
RESERVED={'Alt+F4','F12','Ctrl+C','Ctrl+V','Ctrl+X','Ctrl+Z','Ctrl+A','Ctrl+S'}      # Windows keeps F12 for debuggers; the rest would break every other program


def parse(text):
    """(modifier flags, virtual key code) for "Ctrl+Alt+F9". Raises ValueError with what is wrong."""
    names={k.casefold():k for k in (*MODIFIERS,*KEYS)}
    parts=[names.get(p.strip().casefold()) for p in text.split('+')] if isinstance(text,str) and len(text)<=60 else [None]
    if None in parts or not parts or parts[-1] not in KEYS or any(p not in MODIFIERS for p in parts[:-1]) or len(set(parts))!=len(parts):raise ValueError('That key can not be used here.')
    key=parts[-1];held=[m for m in MODIFIERS if m in parts];name='+'.join([*held,key])
    if name in RESERVED:raise ValueError(f'{name} is used by Windows or other programs. Pick another one.')
    if key not in ALONE and not {'Ctrl','Alt'}&set(held):raise ValueError(f'Hold Ctrl or Alt with {key}: the game would no longer get it.')
    return sum(MODIFIERS[m] for m in held),KEYS[key]


def clean(text):
    """The same key written the usual way, or '' when it can't be used."""
    try:mods,code=parse(text)
    except ValueError:return ''
    return '+'.join([*(m for m,flag in MODIFIERS.items() if mods&flag),next(k for k,c in KEYS.items() if c==code)])


class GlobalKey:
    def __init__(self,ident=HOTKEY_ID,combo=DEFAULT):self.hwnd=None;self.ident=ident;self.combo=combo
    def enable(self,hwnd):
        if self.hwnd is not None:return
        if sys.platform!='win32':raise OSError('Windows global hotkey unavailable.')
        mods,code=parse(self.combo);api=ctypes.windll.user32.RegisterHotKey
        api.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_uint,ctypes.c_uint]
        api.restype=ctypes.c_int
        if not api(hwnd,self.ident,mods|NOREPEAT,code):raise OSError(f'{self.combo} is unavailable or already used by another program. Pick another key.')
        self.hwnd=hwnd
    def disable(self):
        if self.hwnd is not None:
            api=ctypes.windll.user32.UnregisterHotKey
            api.argtypes=[ctypes.c_void_p,ctypes.c_int]; api.restype=ctypes.c_int
            if not api(self.hwnd,self.ident): raise OSError('Could not unregister hotkey.')
            self.hwnd=None
    def matches(self,message,wparam):
        return self.hwnd is not None and message==WM_HOTKEY and wparam==self.ident
    def held(self):
        """Is the main key of this combination down now? Reads that one key only."""
        if sys.platform!='win32':return False
        api=ctypes.windll.user32.GetAsyncKeyState
        api.argtypes=[ctypes.c_int]; api.restype=ctypes.c_short
        return bool(api(parse(self.combo)[1])&0x8000)
