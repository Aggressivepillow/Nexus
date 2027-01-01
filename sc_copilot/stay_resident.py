"""Keeps Nexus itself in physical memory (owner request 2026-12-31: "nexus itself I want running from ram so it's fast").

When a game needs memory, Windows writes what a program has not touched for a while to the page file. For Nexus that is the
speech recognition, the voice and the knowledge, and the next question waits while they are read back. `Hold` asks Windows
never to shrink this process below what it uses, and takes that back while memory is really short, so the game goes first.
It only ever concerns this process, allocates nothing and needs no administrator rights.
"""
import sys

MOST=3*1024**3         # never ask for more than this
SPARE=2*1024**3        # free memory below which the hold is given up
STEP=64*1024**2        # smaller growth is not worth another call
ROOM=1024**3           # above the minimum; not enforced, Windows only wants a larger maximum
HARD_MINIMUM,NO_HARD_MINIMUM,NO_HARD_MAXIMUM=1,2,8      # QUOTA_LIMITS_HARDWS_MIN_ENABLE, _MIN_DISABLE, _MAX_DISABLE


def set_minimum(size):
    """Ask Windows to keep at least size bytes of this process in memory; 0 takes it back. False when it refuses."""
    if sys.platform!='win32':return False
    import ctypes
    from ctypes import wintypes
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.GetCurrentProcess.restype=wintypes.HANDLE
    call=kernel.SetProcessWorkingSetSizeEx
    call.argtypes=[wintypes.HANDLE,ctypes.c_size_t,ctypes.c_size_t,wintypes.DWORD];call.restype=wintypes.BOOL
    low=size or 1024**2
    return bool(call(kernel.GetCurrentProcess(),low,low+ROOM,(HARD_MINIMUM if size else NO_HARD_MINIMUM)|NO_HARD_MAXIMUM))


class Hold:
    def __init__(self,ask=set_minimum):self.ask=ask;self.size=0
    def look(self,used,free):
        """used: bytes of this process in memory now, free: free physical memory. None when Windows didn't say. Returns the bytes held."""
        if used is None or free is None:return self.size
        if free<SPARE:self.release()
        elif not self.size and free<2*SPARE:pass      # not on and off again around the limit
        else:
            want=min(used,MOST)
            if want>=self.size+STEP and self.ask(want):self.size=want
        return self.size
    def release(self):
        if self.size:self.ask(0);self.size=0
