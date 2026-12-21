"""Natural local speech with Kokoro-82M (onnxruntime on the CPU), spoken sentence by sentence as text arrives.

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
DEFAULT_VOICE='bf_emma'   # owner choice 2026-12-20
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

# Kokoro v1.0 phoneme vocabulary (hexgrad/Kokoro-82M config.json, Apache-2.0). 0 pads each end of the input.
VOCAB={c:i for i,c in zip((1,2,3,4,5,6,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,31,33,35,36,39,41,42,43,44,45,
    46,47,48,50,51,52,53,54,55,56,57,58,59,60,61,62,63,64,65,66,67,68,69,70,71,72,75,76,77,78,80,81,82,83,85,86,87,90,92,
    99,101,102,103,110,111,112,113,114,115,116,118,119,120,123,125,126,128,129,130,131,132,133,135,136,138,139,140,142,
    143,147,148,156,157,158,162,164,169,171,172,173,177),
    ';:,.!?—…"()“” \u0303ʣʥʦʨᵝꭧAIOQSTWYᵊabcdefhijklmnopqrstuvwxyzɑɐɒæβɔɕçɖðʤəɚɛɜɟɡɥɨɪʝɯɰŋɳɲɴøɸθœɹɾɻʁɽʂʃʈʧʊʋʌɣɤχʎʒʔˈˌːʰʲ↓→↗↘ᵻ')}
MAX_TOKENS=510


def tokens_for(phonemes):
    """Phoneme string -> lists of vocab ids, each at most MAX_TOKENS, split after punctuation where possible."""
    ids=[VOCAB[c] for c in phonemes if c in VOCAB];out=[]
    while len(ids)>MAX_TOKENS:
        cut=max((i+1 for i in range(MAX_TOKENS) if ids[i] in (1,2,3,4,5,6,9,10)),default=0) or MAX_TOKENS
        out.append(ids[:cut]);ids=ids[cut:]
    if ids:out.append(ids)
    return out


def trim(samples,top_db=60,frame=2048,hop=512):
    """Drop leading and trailing silence (frames more than top_db below the loudest), like librosa.effects.trim."""
    import numpy as np
    if len(samples)<frame:return samples
    count=1+(len(samples)-frame)//hop
    frames=np.lib.stride_tricks.sliding_window_view(samples,frame)[::hop][:count]
    rms=np.sqrt(np.mean(np.square(frames,dtype=np.float64),axis=1))
    if not rms.any():return samples
    loud=np.nonzero(20*np.log10(np.maximum(rms,1e-10)/rms.max())>-top_db)[0]
    end=len(samples) if loud[-1]==count-1 else min(len(samples),loud[-1]*hop+frame)
    return samples[loud[0]*hop:end]


class KokoroEngine:
    """Loads the ONNX model once; synth(text) -> float32 mono samples at 24 kHz.

    Text becomes phonemes with ``kokoro_g2p`` (Misaki, no GPL code), then runs through the model with the voice's style
    vector for that phoneme count. Replaces kokoro-onnx, whose import pulls in phonemizer and espeak-ng (GPL-3.0)."""
    def __init__(self,folder,voice=DEFAULT_VOICE,*,threads=4):
        from .kokoro_setup import MODEL,VOICES as PACK,FALLBACK,installed
        folder=Path(folder)
        if not installed(folder):raise ValueError('Kokoro voice files are missing; use Download Kokoro voice in Settings > Voice.')
        if voice not in VOICES:raise ValueError('Unknown Kokoro voice.')
        import numpy as np
        import onnxruntime as rt
        options=rt.SessionOptions();options.intra_op_num_threads=max(1,min(8,int(threads)));options.inter_op_num_threads=1
        self.session=rt.InferenceSession(str(folder/MODEL),options,providers=['CPUExecutionProvider'])
        names={i.name for i in self.session.get_inputs()}
        self.input='input_ids' if 'input_ids' in names else 'tokens'
        with np.load(str(folder/PACK),allow_pickle=False) as pack:self.styles={k:np.asarray(pack[k],dtype=np.float32) for k in VOICES if k in pack.files}
        if voice not in self.styles:raise ValueError('Kokoro voice pack is missing the selected voice.')
        self.np=np;self.voice=voice;self.weights=folder/FALLBACK;self.phonemizers={}
        self.g2p=self.phonemizer_for(voice);self.fallback=self.g2p.neural is not None
    def phonemizer_for(self,voice):
        """British pronunciation for the UK voices (ids starting with b), American for the rest; built once each."""
        british=voice.startswith('b')
        if british not in self.phonemizers:
            from .kokoro_g2p import Phonemizer
            self.phonemizers[british]=Phonemizer(self.weights,british=british)
        return self.phonemizers[british]
    def synth(self,text,speed=1.0,voice=None):
        voice=voice or self.voice
        if voice not in VOICES or voice not in self.styles:raise ValueError('Unknown Kokoro voice.')
        np=self.np;parts=[]
        g2p=self.phonemizer_for(voice) if getattr(self,'phonemizers',None) is not None else self.g2p
        for ids in tokens_for(g2p.phonemize(str(text)[:MAX_TEXT])):
            style=self.styles[voice][min(len(ids),len(self.styles[voice]))-1].reshape(1,-1)
            audio=self.session.run(None,{self.input:np.array([[0,*ids,0]],dtype=np.int64),'style':style,
                                         'speed':np.array([float(speed)],dtype=np.float32)})[0]
            parts.append(trim(np.asarray(audio,dtype=np.float32).ravel()))
        return np.concatenate(parts) if parts else np.zeros(0,dtype=np.float32)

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
