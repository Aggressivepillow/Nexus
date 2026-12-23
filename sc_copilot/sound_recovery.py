"""Getting the sound back during a long session: a headset that was unplugged, switched off or lost for a moment.

Before 2026-12-23 one failed playback ended the Kokoro voice until Nexus was restarted, and a lost microphone was tried again
every second against a device list that PortAudio reads only once, so it never came back.
"""
FIRST,LIMIT=3,120      # seconds until a lost device is tried again; doubles up to the limit
SILENT=3.0             # an open microphone delivers sound about 30 times a second, also in a quiet room


class Retry:
    """When to try a lost device again: soon at first, then less and less often."""
    def __init__(self):self.wait=0;self.due=None

    @property
    def waiting(self):return self.due is not None

    def failed(self,now):
        if self.due is None:self.wait=min(LIMIT,self.wait*2 or FIRST);self.due=now+self.wait

    def soon(self,now):
        """Something changed (a device was plugged in): don't sit out a long wait."""
        if self.due is not None:self.due=min(self.due,now)

    def ready(self,now):return self.due is not None and now>=self.due

    def tried(self):
        """Another attempt may be made. How long to wait after the next failure is kept until works()."""
        self.due=None

    def works(self):self.wait=0;self.due=None


class Flow:
    """Notices an open microphone that has stopped delivering sound: Windows reports no error when it is unplugged."""
    def __init__(self):self.capture=None;self.frames=0;self.at=0.0

    def lost(self,endpointer,now):
        if endpointer is not self.capture or endpointer.frames!=self.frames:
            self.capture=endpointer;self.frames=endpointer.frames;self.at=now;return False
        return now-self.at>=SILENT
