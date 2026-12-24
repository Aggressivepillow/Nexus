"""An answer a warning cut off, kept until the warning is over and then said from where it stopped (owner request 2026-12-23).

This only remembers and decides; Window.hold_answer and Window.resume_answer do the talking. Anything else that takes the voice,
and "stop talking", drops what is kept.
"""
from dataclasses import dataclass,field

QUIET=0.8          # seconds without a warning before the answer goes on
STALE=120          # an answer held longer than this is not worth picking up again


@dataclass
class Held:
    at:float                                   # when the warning cut in
    sentences:list=field(default_factory=list)  # still to be said
    voice:str=None                             # a crew member's Kokoro voice; None is the ship computer
    who:object=None                            # the crew member whose answer is being written, or their name
    mood:str='calm'
    open:bool=False                            # the model is still writing: more sentences will come
    token:int=0                                # the stream it is written on
    followup:bool=False                        # listen for a follow-up once it has been said
    question:str=None
    kokoro:bool=True                           # False: Piper or the Windows voice, which say it again from the start
    quiet:float=None

    def due(self,now,busy):
        """'say' to go on now, 'drop' when it is too old, else 'wait'."""
        if now-self.at>STALE:return 'drop'
        if busy:self.quiet=None;return 'wait'
        if self.quiet is None:self.quiet=now
        return 'say' if now-self.quiet>=QUIET else 'wait'
