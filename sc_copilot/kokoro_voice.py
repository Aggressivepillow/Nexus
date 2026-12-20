"""Natural local speech with Kokoro-82M (kokoro-onnx on the CPU), spoken sentence by sentence as text arrives.

One thread turns queued sentences into audio while another plays the previous one, so the first words start as soon
as the first sentence is ready. Everything stays on this PC: the model files come from ``kokoro_setup`` and audio goes
straight to the selected output with sounddevice. ``stop()`` drops queued text and cuts playback within ~0.1 s.
Text is untrusted model output; it is only read aloud.
"""
import queue
import threading
from pathlib import Path

# Curated subset of the Kokoro v1.0 voice pack (A = American, B = British; f/m = female/male).
VOICES={'af_heart':'Heart (US, female)','af_bella':'Bella (US, female)','af_nicole':'Nicole (US, female, soft)',
        'am_michael':'Michael (US, male)','am_fenrir':'Fenrir (US, male, deep)','am_puck':'Puck (US, male, bright)',
        'bf_emma':'Emma (UK, female)','bm_george':'George (UK, male)','bm_fable':'Fable (UK, male)'}
DEFAULT_VOICE='af_heart'
RATE=24000
BLOCK=2400                    # 100 ms per write, so stop() is quick
MAX_TEXT=600                  # one queued piece; longer text is split by the caller
MAX_QUEUE=40

def speed_for(rate):
    """Map the shared -10..10 speech speed setting to Kokoro's speed factor."""
    return max(0.5,min(2.0,1+int(rate)*0.05))

def output_device(description):
    """sounddevice output index for a Qt device description, or None for the system default."""
    if not description:return None
    import sounddevice as sd
    wanted=str(description).casefold()
    for index,device in enumerate(sd.query_devices()):
        name=str(device.get('name','')).casefold()
        if device.get('max_output_channels',0)>0 and name and (wanted.startswith(name) or name.startswith(wanted)):return index
    return None

class KokoroEngine:
    """Loads the ONNX model once; synth(text) -> float32 mono samples at 24 kHz."""
    def __init__(self,folder,voice=DEFAULT_VOICE,*,threads=4):
        from .kokoro_setup import MODEL,VOICES as PACK,installed
        folder=Path(folder)
        if not installed(folder):raise ValueError('Kokoro voice files are missing; use Download Kokoro voice in Settings > Voice.')
        if voice not in VOICES:raise ValueError('Unknown Kokoro voice.')
        import onnxruntime as rt
        from kokoro_onnx import Kokoro
        options=rt.SessionOptions();options.intra_op_num_threads=max(1,min(8,int(threads)));options.inter_op_num_threads=1
        session=rt.InferenceSession(str(folder/MODEL),options,providers=['CPUExecutionProvider'])
        self.model=Kokoro.from_session(session,str(folder/PACK));self.voice=voice
    def synth(self,text,speed=1.0,voice=None):
        voice=voice or self.voice
        if voice not in VOICES:raise ValueError('Unknown Kokoro voice.')
        samples,rate=self.model.create(str(text)[:MAX_TEXT],voice=voice,speed=speed,lang='en-us')
        if rate!=RATE:raise ValueError('Unexpected Kokoro sample rate.')
        return samples

class SoundDeviceOutput:
    """Blocking writer for one utterance session."""
    def __init__(self,device=None):
        import sounddevice as sd
        self.stream=sd.OutputStream(samplerate=RATE,channels=1,dtype='float32',device=device);self.stream.start()
    def write(self,block):
        self.stream.write(block.reshape(-1,1))
    def close(self):
        try:self.stream.stop()
        finally:self.stream.close()

class Speaker:
    """Queue sentences with say(); events go to on_event(kind, generation) from worker threads.

    kinds: 'started' (first audio of an utterance), 'finished' (queue drained), 'failed' (engine or device error).
    """
    def __init__(self,engine_factory,output_factory=SoundDeviceOutput,on_event=None):
        self.engine_factory=engine_factory;self.output_factory=output_factory;self.on_event=on_event or (lambda kind,gen:None)
        self.engine=None;self.lock=threading.Lock();self.generation=0;self.texts=queue.Queue();self.audio=queue.Queue()
        self.pending=0;self.started_gen=None;self.speed=1.0;self.volume=0.8;self.device=None;self.voice=None;self.error=None
        self.threads=[threading.Thread(target=self._synth_loop,daemon=True,name='kokoro-synth'),
                      threading.Thread(target=self._play_loop,daemon=True,name='kokoro-play')]
        for thread in self.threads:thread.start()

    def configure(self,*,rate=0,volume=80,device=None,voice=None):
        if not 0<=volume<=100:raise ValueError('Invalid volume.')
        if voice is not None and voice not in VOICES:raise ValueError('Unknown Kokoro voice.')
        self.speed=speed_for(rate);self.volume=volume/100;self.device=device;self.voice=voice

    def warm(self):
        """Load the model in the background so the first reply does not pay for it."""
        self.texts.put((self.generation,None))

    def say(self,text):
        text=str(text).strip()
        if not text:return self.generation
        with self.lock:
            if self.pending>=MAX_QUEUE:return self.generation
            self.pending+=1;gen=self.generation
        self.texts.put((gen,text[:MAX_TEXT]))
        return gen

    def active(self):
        with self.lock:return self.pending>0

    def stop(self):
        with self.lock:
            self.generation+=1;self.pending=0;self.started_gen=None
        for q in (self.texts,self.audio):
            try:
                while True:q.get_nowait()
            except queue.Empty:pass

    def _current(self,gen):
        with self.lock:return gen==self.generation

    def _done_one(self,gen):
        with self.lock:
            if gen!=self.generation:return False
            self.pending=max(0,self.pending-1);return self.pending==0

    def _synth_loop(self):
        while True:
            gen,text=self.texts.get()
            try:
                if self.engine is None:self.engine=self.engine_factory()
                if text is None or not self._current(gen):continue
                samples=self.engine.synth(text,self.speed,self.voice)
                if self._current(gen):self.audio.put((gen,samples))
            except Exception as exc:  # engine/model failure: report the type only, never the text
                self.error=type(exc).__name__
                if text is not None and self._current(gen):self.stop();self.on_event('failed',gen)

    def _play_loop(self):
        output=None
        while True:
            try:gen,samples=self.audio.get(timeout=0.5 if output else None)
            except queue.Empty:
                if output is not None:
                    try:output.close()
                    except Exception:pass
                    output=None
                continue
            if not self._current(gen):continue
            try:
                if output is None:output=self.output_factory(self.device)
                with self.lock:first=self.started_gen!=gen;self.started_gen=gen
                if first:self.on_event('started',gen)
                scaled=samples*self.volume
                for start in range(0,len(scaled),BLOCK):
                    if not self._current(gen):break
                    output.write(scaled[start:start+BLOCK])
                if self._done_one(gen):self.on_event('finished',gen)
            except Exception as exc:
                self.error=type(exc).__name__
                try:
                    if output is not None:output.close()
                except Exception:pass
                output=None
                if self._current(gen):self.stop();self.on_event('failed',gen)
