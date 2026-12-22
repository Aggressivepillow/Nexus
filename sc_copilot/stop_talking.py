"""Stop Nexus mid-sentence by voice (owner request 2026-12-22): "stop", "stop talking", "be quiet", "shut up".

The co-pilot microphone closes while Nexus speaks, so nothing could be heard then. While an answer is spoken in always-listening
co-pilot mode, Listener opens the chosen microphone only to look for these phrases. Everything else it hears is thrown away:
it is never a question, never an action and never saved. Each short phrase is transcribed with the player's local Whisper model.
Saying it cuts off what is being said and nothing else: later warnings still speak, and a pending game action is not touched
("cancel action" does that). With a headset the microphone hears only the player. Through speakers it also hears Nexus, so a bare "stop"
can be lost; "stop talking" is then also accepted at the end of a longer phrase, unless Nexus is saying those words.
"""
import re
import threading

SILENCE_MS=350           # a one-word command should not wait for the usual pause
MAX_FRAMES=100           # 3 s of 30 ms frames: longer sound is checked in pieces
PAD=32000                # bytes: one second, because the transcriber ignores clips under half a second

LONG=r"(?:(?:stop|quit) (?:talking|speaking)(?: now)?|(?:please )?be quiet|shut up|(?:nexus|okay|ok|hey|please) stop|stop(?: it)? nexus)"
WHOLE=re.compile(r"(?:(?:nexus|okay|ok|hey|please|no|just|you can|can you|could you) )*(?:"+LONG+r"|stop(?: stop)*|stop it|quiet|hush|silence|enough|that's enough|thats enough)(?: (?:please|now|nexus|thanks|thank you))*")
TAIL=re.compile(r"\b(?:"+LONG+r")(?: (?:please|now|nexus))?$")


def words(text):
    if not isinstance(text,str) or len(text)>4000:return ''
    return ' '.join(re.sub(r"[^a-z' ]+",' ',text.casefold().replace('\u2019',"'")).split())


def asked(text,own=()):
    """The whole phrase asks Nexus to stop talking. "stop mining" or "stop suggesting that" does not. own: the player's phrases."""
    phrase=words(text);return phrase in own or WHOLE.fullmatch(phrase) is not None


def heard(text,speaking='',extra=()):
    """The same while Nexus is talking, when its own voice may be in the recording."""
    phrase=words(text);own=' '+words(speaking[-4000:] if isinstance(speaking,str) else '')+' '
    if asked(text,extra):return ' ' not in phrase or ' '+phrase+' ' not in own   # one word alone is not an echo of a sentence
    tail=TAIL.search(phrase)
    return tail is not None and ' '+tail[0]+' ' not in own


class Listener:
    """Owns one microphone stream while Nexus talks. tick() runs on the Qt thread; transcription runs on a daemon thread."""
    def __init__(self,recorder,transcribe):
        self.recorder=recorder;self.transcribe=transcribe;self.session=None;self.failed=None;self.thread=None;self.found=None;self.phrases=();self.sensitivity=50

    @property
    def active(self):return self.recorder.stream is not None

    def close(self):
        self.session=None
        if self.recorder.stream is None:return
        try:self.recorder.stop()
        except Exception:pass   # an overflow or a device that was unplugged; the audio is discarded either way

    def fresh(self):
        from .voice_endpoint import Endpointer
        self.recorder.audio.clear();self.recorder.endpointer=Endpointer(silence_ms=SILENCE_MS,no_speech_ms=15000,min_speech_ms=120,sensitivity=self.sensitivity)

    def tick(self,session,device,speaking=''):
        """session: what is being said now. A phrase that began during another one is ignored. True: stop talking."""
        found,self.found=self.found,None
        if found is not None and found[0]==session and heard(found[1],speaking,self.phrases):return True
        if self.recorder.stream is None:
            if self.failed==session:return False
            try:self.recorder.start(device)
            except Exception:self.failed=session;return False   # no microphone: try again with the next thing said
            self.session=session;self.fresh();return False
        endpointer=self.recorder.endpointer
        if endpointer is None or self.session!=session:self.session=session;self.fresh();return False
        begun=endpointer.speech_start_frame
        if not endpointer.done and not (endpointer.started and begun is not None and endpointer.frames-begun>=MAX_FRAMES):return False
        pcm=bytes(self.recorder.audio);self.fresh()
        if not endpointer.started or self.thread is not None and self.thread.is_alive():return False
        from .open_mic import trimmed
        pcm=trimmed(pcm,begun);pcm=pcm[:len(pcm)//2*2];pcm+=b'\0'*max(0,PAD-len(pcm))
        def work():
            try:self.found=(session,self.transcribe(pcm))
            except Exception:self.found=None   # the model can't be loaded: the ordinary listener reports that
        self.thread=threading.Thread(target=work,daemon=True,name='stop-listener');self.thread.start()
        return False
