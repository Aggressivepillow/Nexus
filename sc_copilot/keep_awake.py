"""Keeps Windows from going to sleep while a long job runs (owner request 2026-12-25). The screen may still turn off.

Windows holds the request for the thread that made it, so use it on the thread that does the job. Nothing in the power
settings is changed, and the request ends with the job or with Nexus. Elsewhere than Windows it does nothing.
"""
import ctypes
import sys
from contextlib import contextmanager

CONTINUOUS=0x80000000
SYSTEM_REQUIRED=0x00000001


def windows():
    return ctypes.windll.kernel32.SetThreadExecutionState if sys.platform=='win32' else None


@contextmanager
def awake(call=None):
    """Yields True when Windows accepted the request."""
    call=call or windows()
    try:held=bool(call and call(CONTINUOUS|SYSTEM_REQUIRED))
    except OSError:held=False
    try:yield held
    finally:
        if held:call(CONTINUOUS)
