"""End-of-speech detection for hands-free capture, so Nexus stops listening soon after the player stops talking.

Plain energy detector over 16 kHz mono 16-bit PCM, standard library only. It learns the background level (game audio,
fans) from the first frames and keeps adapting it while nobody speaks, so loud constant noise raises the bar instead of
holding the microphone open. The caller still keeps its fixed maximum (8 s after the wake word) as a hard ceiling.
Fed from the audio callback thread; ``done`` is a plain bool the Qt thread polls.
"""
from array import array
import math

RATE=16000
FRAME=480                     # 30 ms
MIN_RMS=250                   # floor for a quiet room; int16 units
RATIO=2.6                     # speech must be this many times louder than the learned background
START_FRAMES=3                # 90 ms of loud frames before it counts as speech
CALIBRATION_FRAMES=8          # first 240 ms learn the background level
MAX_FLOOR=1200                # never learn a background louder than ordinary speech

class Endpointer:
    def __init__(self,*,silence_ms=700,no_speech_ms=4000,min_speech_ms=250,floor=None,sensitivity=50):
        if not 200<=silence_ms<=3000 or not 1000<=no_speech_ms<=30000:raise ValueError('Invalid end-of-speech timing.')
        if not 0<=sensitivity<=100:raise ValueError('Invalid microphone sensitivity.')
        self.demand=2**((50-sensitivity)/25)      # 50 keeps the measured defaults; 100 needs a quarter of the loudness, 0 four times
        self.silence_frames=max(1,silence_ms*RATE//1000//FRAME)
        self.no_speech_frames=no_speech_ms*RATE//1000//FRAME
        self.min_speech_frames=max(1,min_speech_ms*RATE//1000//FRAME)
        self.pending=bytearray();self.frames=0;self.floor=min(MAX_FLOOR,max(0.0,floor)) if isinstance(floor,(int,float)) else None   # floor: background learned by the previous quiet cycle
        self.loud_run=0;self.quiet_run=0;self.speech_frames=0;self.started=False
        self.quiet_levels=[]                      # loudness of each frame of the current pause (early_transcript)
        self.done=False;self.reason=None;self.speech_end_frame=None;self.speech_start_frame=None

    def threshold(self):
        return max(MIN_RMS*self.demand,(self.floor or 0)*(1+(RATIO-1)*self.demand))

    def feed(self,data):
        """Add raw PCM bytes; returns True once speech has ended (or never started in time)."""
        if self.done:return True
        self.pending.extend(data)
        while len(self.pending)>=FRAME*2 and not self.done:
            chunk=bytes(self.pending[:FRAME*2]);del self.pending[:FRAME*2]
            self._frame(rms(chunk))
        return self.done

    def _frame(self,level):
        self.frames+=1
        if self.frames<=CALIBRATION_FRAMES and not self.started:
            # Quietest early frame, capped, so a player who talks straight after the wake word is not learned as noise.
            self.floor=min(level,MAX_FLOOR) if self.floor is None else min(self.floor,level)
        loud=level>=self.threshold()
        if loud:
            self.loud_run+=1;self.quiet_run=0;self.quiet_levels=[]
            if self.loud_run>=START_FRAMES and not self.started:self.started=True;self.speech_start_frame=self.frames-START_FRAMES+1
            if self.started:self.speech_frames+=1
        else:
            self.loud_run=0
            if not self.started and self.frames>CALIBRATION_FRAMES:
                # Slowly follow background noise while nobody is speaking.
                self.floor=min(MAX_FLOOR,self.floor*0.95+level*0.05)
            if self.started:
                self.quiet_levels.append(level);self.quiet_run+=1
                if self.quiet_run>=self.silence_frames and self.speech_frames>=self.min_speech_frames:
                    self.done=True;self.reason='speech ended';self.speech_end_frame=self.frames-self.quiet_run
        if not self.started and self.frames>=self.no_speech_frames:
            self.done=True;self.reason='no speech'

def rms(chunk):
    samples=array('h');samples.frombytes(chunk[:len(chunk)//2*2])
    if not samples:return 0.0
    return math.sqrt(sum(s*s for s in samples)/len(samples))
