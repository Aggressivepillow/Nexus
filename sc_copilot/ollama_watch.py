"""Says plainly when the local AI (Ollama) is off, and starts it when the player presses the button.

Play-test 2026-12-22: after an update Ollama was simply not running, and only the self-test said so. The probe is one small
loopback request (127.0.0.1, no proxy, no redirects) on its own thread. Nexus never starts or stops Ollama by itself:
start() runs only from the Start Ollama button, and only the tray app at the path Ollama's own installer uses.
"""
import os
import subprocess
import threading
from pathlib import Path

FIRST=20            # seconds after launch: Windows may still be starting Ollama's tray app
RETRY=20            # while it is off
STEADY=120          # while it answers
CONFIRM=2           # failed checks in a row before anything is said
MESSAGE='The local AI is off, because Ollama is not running. Warnings and answers from saved data still work, but open questions do not.'
SPOKEN="The local AI is off, so I can't answer open questions yet. Press Start Ollama in the main window."
MISSING=' Start Ollama from the Start menu, or install it from ollama.com.'


def answering(open_url=None):
    """True when the local Ollama server answers a version request."""
    from .ai_setup import _json
    try:_json('/api/version',timeout=3,open_url=open_url);return True
    except (OSError,ValueError,TypeError):return False


def app_path(env=None):
    """Ollama's tray app where its per-user installer puts it, or None."""
    base=(os.environ if env is None else env).get('LOCALAPPDATA','')
    if not base or not Path(base).is_absolute():return None
    path=Path(base)/'Programs'/'Ollama'/'ollama app.exe'
    return path if path.is_file() else None


def start(env=None,popen=subprocess.Popen):
    """Start the tray app. Raises OSError when it is not installed there or Windows refuses."""
    path=app_path(env)
    if path is None:raise FileNotFoundError('Ollama not found')
    popen([str(path)],cwd=str(path.parent),stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,close_fds=True)


class Watch:
    """When to check and when the state changed. tick() is called on the Qt thread and never blocks."""
    def __init__(self,now,probe=answering):
        self.probe=probe;self.due=now+FIRST;self.failed=0;self.off=False;self.thread=None;self.result=None

    def soon(self,now):self.due=min(self.due,now)

    def tick(self,now,wanted=True):
        """'off' or 'on' when that just became true, else None. wanted: the player uses the local AI at all."""
        if self.thread is not None:
            if self.thread.is_alive():return None
            self.thread=None;answered=self.result
            self.due=now+(STEADY if answered else RETRY)
            if not wanted:pass
            elif answered:
                self.failed=0
                if self.off:self.off=False;return 'on'
            else:
                self.failed+=1
                if self.failed>=CONFIRM and not self.off:self.off=True;return 'off'
        if not wanted:
            self.failed=0
            if self.off:self.off=False;return 'on'
            return None
        if now>=self.due:
            def work():self.result=self.probe()
            self.result=False;self.thread=threading.Thread(target=work,daemon=True,name='ollama-check');self.thread.start()
        return None
