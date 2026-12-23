"""Start turning speech into text while Nexus still waits to hear whether the player is done.

The microphone closes only after a pause (0.7 s by default), and recognition used to start after that. This starts it a
quarter of a second into the pause. When the player goes on talking the early text is thrown away and the whole sentence
is recognized as before; when they were done, most of the work is finished by the time the pause is over. The pause
itself is not shortened, so nobody is cut off sooner.

The early text is only used when nothing was heard after it, with the same model, words and settings, and when it is
certain. Audio stays in memory, as in voice.Recorder. No Qt here; Window.start_early drives it.
"""
import threading

from .voice_endpoint import FRAME,RATE

PAUSE_MS=240        # shorter gaps are common inside a sentence
MAX_RUNS=2          # early runs for one sentence, so a slow talker does not cost the game more processor time
QUIET=0.6           # share of the speech threshold: a sound above it after the early run may be a soft last word


class Job:
    def __init__(self,read,pcm,key,speech_frames,quiet_run):
        self.key=key;self.speech_frames=speech_frames;self.quiet_run=quiet_run;self.value=None;self.read=read;self.pcm=pcm
        self.thread=threading.Thread(target=self._run,daemon=True,name='early-transcript');self.thread.start()
    def _run(self):
        try:self.value=self.read(self.pcm)
        except Exception:self.value=None      # the ordinary run after the pause reports what is wrong
        finally:self.read=self.pcm=None
    def running(self):return self.thread.is_alive()
    def result(self):
        """The recognition result, waiting for it if needed, or None when it failed. Call from a worker thread."""
        self.thread.join();return self.value


class EarlyTranscript:
    def __init__(self):self.cancel()

    def cancel(self):
        self.capture=None;self.job=None;self.runs=0

    def due(self,endpointer):
        """Qt thread, while the microphone is open: is it time to start on what was said so far?"""
        if endpointer is not self.capture:self.cancel();self.capture=endpointer
        if endpointer.done or not endpointer.started or endpointer.speech_frames<endpointer.min_speech_frames:return False
        if endpointer.quiet_run<PAUSE_MS*RATE//1000//FRAME or self.runs>=MAX_RUNS:return False
        return self.job is None or not self.job.running() and self.job.speech_frames!=endpointer.speech_frames

    def start(self,endpointer,snapshot,read,key):
        """snapshot(): the audio so far; read(pcm): recognize it, on a worker thread; key: the settings it is done with."""
        # Read before the audio is copied: anything heard meanwhile then counts as newer than the job.
        quiet,speech=endpointer.quiet_run,endpointer.speech_frames
        self.runs+=1;self.job=Job(read,snapshot(),key,speech,quiet)

    def take(self,endpointer,key):
        """The job that heard everything the player said, or None. Ends this capture either way."""
        job,capture=self.job,self.capture;self.cancel()
        if job is None or endpointer is None or endpointer is not capture or not endpointer.done or job.key!=key:return None
        if endpointer.speech_frames!=job.speech_frames:return None
        later=endpointer.quiet_levels[job.quiet_run:]
        return job if not later or max(later)<endpointer.threshold()*QUIET else None


def certain(value):
    """The early result when it holds words and no doubt about them, else None: then the whole recording is recognized."""
    from .voice_review import decode_review
    try:text,warnings=decode_review(value)
    except (ValueError,TypeError):return None
    return value if text.strip() and not warnings else None
