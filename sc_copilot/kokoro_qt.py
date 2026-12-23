"""Qt adapter for Kokoro speech: turns Speaker thread events into signals and knows when a whole reply is spoken."""
from PySide6.QtCore import QObject, Signal
from .kokoro_voice import Speaker, KokoroEngine, output_device


class KokoroPlayback(QObject):
    status = Signal(str)
    started = Signal()            # first audio of a reply is playing
    completed = Signal(bool)      # whole reply spoken (True) or stopped/failed (False)
    failed = Signal()             # engine or audio device error (the reply was not spoken)
    _event = Signal(str,int)      # thread -> Qt thread hop
    def __init__(self,folder,voice,threads=4,parent=None,speaker=None,own_factory=None):
        super().__init__(parent)
        self._event.connect(self._handle)
        self.speaker=speaker or Speaker(lambda:KokoroEngine(folder,voice,threads=threads),on_event=lambda kind,gen:self._event.emit(kind,gen),own_factory=own_factory)
        self.folder=folder;self.voice=voice;self.feed_open=False;self.drained=True;self.gen=None;self.reply_active=False;self.spoke=False;self.mood='calm';self.speaker_voice=None
    @property
    def active(self):
        return self.reply_active
    def configure(self,rate,volume,device_description,voice=None,effect='off',expression='full',clips=True,own='',own_warnings=False):
        self.speaker.configure(rate=rate,volume=volume,device=output_device(device_description) if device_description else None,voice=voice,effect=effect,expression=expression,clips=clips,own=own,own_warnings=own_warnings)
    def warm(self):
        self.speaker.warm()
    def begin(self,mood='calm',voice=None):
        """Start a reply whose sentences will arrive with add(); call end() when the text is complete."""
        self.stop(emit=False)
        self.feed_open=True;self.drained=True;self.reply_active=True;self.gen=self.speaker.generation;self.spoke=False;self.mood=mood;self.speaker_voice=voice
    def add(self,sentence,recorded=False):
        if not self.reply_active:return
        self.drained=False;self.spoke=True;self.speaker.say(sentence,self.mood,recorded,**({'voice':self.speaker_voice} if self.speaker_voice else {}))
    def end(self):
        if not self.reply_active:return
        self.feed_open=False
        if self.spoke and self.speaker.close_reply():
            self.drained=False;return
        if self.drained:self._finish(True)
    def speak(self,sentences,mood='calm',voice=None):
        """voice: a crew member's own; None is the ship computer."""
        self.begin(mood,voice)
        recorded=None if voice else self.speaker.recordings(sentences)     # all of the reply or none of it, so the voice never changes part way
        for sentence in recorded or sentences:self.add(sentence,recorded is not None)
        self.end()
    def stop(self,emit=True):
        was=self.reply_active
        self.reply_active=False;self.feed_open=False;self.speaker.stop()
        if was and emit:self.completed.emit(False)
    def _finish(self,success):
        if not self.reply_active:return
        self.reply_active=False;self.completed.emit(success)
    def _handle(self,kind,gen):
        if kind=='own_failed':
            self.status.emit('Your own voice could not be used, so the Kokoro voice is speaking. Check Settings > Voice > Your own voices.');return
        if not self.reply_active or gen!=self.gen:return
        if kind=='started':self.started.emit();self.status.emit('Speaking with Kokoro voice.')
        elif kind=='finished':
            self.drained=True
            if not self.feed_open:self._finish(True)
        elif kind=='failed':
            self.reply_active=False;self.status.emit('The sound device did not play ('+(self.speaker.error or 'error')+'). Trying it again in a moment.' if self.speaker.device_lost else 'Kokoro voice failed ('+(self.speaker.error or 'error')+'); using the fallback voice this session.')
            self.completed.emit(False);self.failed.emit()
