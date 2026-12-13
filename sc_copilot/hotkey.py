"""Opt-in registered Windows hotkey, no keyboard hooks or injected input."""
import ctypes
import sys

HOTKEY_ID=0x5343
WM_HOTKEY=0x0312

class GlobalVoiceHotkey:
    def __init__(self): self.hwnd=None
    def enable(self, hwnd):
        if self.hwnd is not None: return
        if sys.platform!='win32': raise OSError('Windows global hotkey unavailable.')
        api=ctypes.windll.user32.RegisterHotKey
        api.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_uint,ctypes.c_uint]
        api.restype=ctypes.c_int
        if not api(hwnd,HOTKEY_ID,0x0001|0x0002|0x4000,0x78): # Alt+Ctrl+F9, no repeat
            raise OSError('Global hotkey unavailable or already registered.')
        self.hwnd=hwnd
    def disable(self):
        if self.hwnd is not None:
            api=ctypes.windll.user32.UnregisterHotKey
            api.argtypes=[ctypes.c_void_p,ctypes.c_int]; api.restype=ctypes.c_int
            if not api(self.hwnd,HOTKEY_ID): raise OSError('Could not unregister hotkey.')
            self.hwnd=None
    def matches(self, message, wparam):
        return self.hwnd is not None and message==WM_HOTKEY and wparam==HOTKEY_ID


def hold_key_down():
    """Poll only the registered F9 key while opt-in recording is active."""
    if sys.platform!='win32': return False
    api=ctypes.windll.user32.GetAsyncKeyState
    api.argtypes=[ctypes.c_int]; api.restype=ctypes.c_short
    return bool(api(0x78)&0x8000)
