"""Natural local speech with Kokoro-82M (onnxruntime on the CPU), spoken sentence by sentence as text arrives.

One thread turns queued sentences into audio while another plays the previous one, so the first words start as soon
as the first sentence is ready. Everything stays on this PC: the model files come from ``kokoro_setup`` and audio goes
straight to the selected output with sounddevice. ``stop()`` drops queued text and cuts playback within ~0.1 s.
Text is untrusted model output; it is only read aloud.
"""
import queue
import re
import threading
from collections import deque
from dataclasses import replace
from pathlib import Path
from . import creature_voice,japanese_accent,voice_clips
from .kokoro_mood import HOLD,INPUTS
from .voice_mood import EXPRESSION,MOODS,PAUSES,READY,finish,tone,words

# Curated subset of the Kokoro v1.0 voice pack (A = American, B = British; f/m = female/male).
VOICES={'af_heart':'Heart (US, female)','af_bella':'Bella (US, female)','af_nicole':'Nicole (US, female, soft)',
        'bf_emma':'Emma (UK, female)'}
# Blends: a weighted mix of Kokoro style vectors gives a voice no stock Kokoro user has. The first part sets the accent
# (British pronunciation when it is a UK voice). Parts must be in the v1.0 pack; weights add up to 1.
BLENDS={'nexus_signature':(('bf_emma',0.7),('bf_isabella',0.3)),
        'nexus_soft':(('bf_emma',0.6),('bf_lily',0.25),('af_nicole',0.15)),
        'nexus_synthetic':(('bf_emma',0.7),('bf_alice',0.15),('bm_fable',0.15)),
        'splicer':(('am_fenrir',0.6),('bm_lewis',0.4)),      # the one male voice, see CREATURES
        'ghost':(('bf_lily',0.55),('af_nicole',0.45)),
        'rook':(('af_bella',0.6),('af_sarah',0.4)),
        'netrunner':(('af_nova',0.55),('af_river',0.3),('am_echo',0.15)),
        'hikari':(('jf_alpha',0.7),('af_sky',0.3)),      # Japanese American, see ACCENTED
        'hikari_japanese':(('jf_nezumi',0.5),('jf_alpha',0.5)),      # the owner's second Hikari (2027-01-01), see MANNERS
        # The traffic controller (controller.py): American, so never mistaken for the ship computer's British voice.
        'controller_bright':(('af_sarah',0.6),('af_nova',0.4))}
VOICES.update({'nexus_signature':'Nexus signature (Emma blend, UK)','nexus_soft':'Nexus soft (Emma blend, UK)',
               'nexus_synthetic':'Nexus synthetic (Emma blend, UK)',
               'splicer':'Splicer (male, deep creature rasp, Abathur style)','ghost':'Ghost (Lily blend, UK, calm)','rook':'Rook (Bella blend, US)','netrunner':'Netrunner (Nova blend, US)','hikari':'Hikari (Japanese and Sky blend, Japanese American)','hikari_japanese':'Hikari, more Japanese (Japanese blend, higher)',
               'controller_bright':'Controller, bright (Sarah blend, US, female)'})
DEFAULT_VOICE='nexus_signature'   # owner asked for a more unique voice than stock Emma, 2026-12-20

# Voices whose English is said with a Japanese American accent (japanese_accent.py; owner request 2026-12-31).
ACCENTED=frozenset(('hikari','hikari_japanese'))
# A voice's own manner on top of every mood but the warnings: pitch and range factors, added effort, and the voice its phrasing leans to.
MANNERS={'hikari_japanese':(1.07,1.04,0.15,('jf_alpha',0.5))}

def mannered(m,voice,mood,strength=1.0):
    """The mood settings with the voice's own manner; less of it with a lower expression setting."""
    if voice not in MANNERS or mood in ('alert','urgent'):return m
    pitch,spread,energy,(name,share)=MANNERS[voice];k=max(0.0,min(1.0,float(strength)))
    return replace(m,pitch=m.pitch*(1+(pitch-1)*k),range=m.range*(1+(spread-1)*k),energy=m.energy+energy*k,lean=(name,share*k) if k else ())

# Voices turned into a creature after Kokoro made them (creature_voice.py).
CREATURES={'splicer':creature_voice.SPLICER}
MALE='splicer'
# Owner request 2027-01-01: no other male voices for now. What was saved with one of these speaks as MALE; to bring one back, put it in VOICES again.
RETIRED=frozenset(('am_michael','am_fenrir','am_puck','bm_george','bm_fable','wingman','chief','controller_calm','controller_gruff'))

def current(voice):
    """A saved voice id, or the one that took its place."""
    return MALE if isinstance(voice,str) and voice in RETIRED and voice not in VOICES else voice

def parts(voice):
    """(stock voice id, weight) pairs that make up a voice id."""
    return BLENDS.get(voice,((voice,1.0),))

def british(voice):
    return parts(voice)[0][0].startswith('b')
RATE=24000
BLOCK=2400                    # 100 ms per write, so stop() is quick
MAX_TEXT=600                  # one queued piece; longer text is split by the caller
MAX_QUEUE=40
TAIL=0.4                      # seconds of silence written when nothing more is ready, so no part of a word waits in the device
CLOSE=object()                # queued after a reply's last sentence: plays the comms release burst

def np_float(value):
    import numpy as np
    return np.array([float(value)],dtype=np.float32)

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
BREAKS=frozenset(VOCAB[c] for c in ',;:—');SPACE=VOCAB[' ']
FRAMES=40                     # length units a second in Kokoro


def holds(ids,seconds):
    """Least length of each symbol, padding included: a comma and the space after it share the pause, the rest is left to the model."""
    out=[0.0]*(len(ids)+2);frames=seconds*FRAMES
    for i,symbol in enumerate(ids[:-1]):
        if symbol in BREAKS:
            spaced=ids[i+1]==SPACE;out[i+1]=round(frames*(2/3 if spaced else 1))
            if spaced:out[i+2]=round(frames/3)
    return out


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


OPENING=re.compile(r'[,:;](?=\s)')
def opening(text):
    """A long first sentence as [its first part, the rest], so speech starts once the first part is made; else [text].

    Cut only where the voice pauses anyway (PAUSES gives a comma the same pause as a new sentence). The first part must be
    long enough to cover making the rest, also on two threads (about 0.3 s of work for each second of speech)."""
    if len(text)<60:return [text]
    for match in OPENING.finditer(text,19):
        head,rest=text[:match.end()],text[match.end():].strip()
        if len(rest)<20:break
        if len(rest)<=3*len(head) and head.count('(')==head.count(')'):return [head,rest]
    return [text]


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
        self.session,self.steered=self.open_model(rt,folder/MODEL,options)
        names={i.name for i in self.session.get_inputs()};self.held=HOLD in names
        self.input='input_ids' if 'input_ids' in names else 'tokens'
        with np.load(str(folder/PACK),allow_pickle=False) as pack:
            stock={k:np.asarray(pack[k],dtype=np.float32) for k in {part for v in VOICES for part,_ in parts(v)}|{m.lean[0] for m in MOODS.values() if m.lean} if k in pack.files}
        self.styles={v:sum(stock[k]*w for k,w in parts(v)).astype(np.float32) for v in VOICES if all(k in stock for k,_ in parts(v))}
        if voice not in self.styles:raise ValueError('Kokoro voice pack is missing the selected voice.')
        self.lean=stock
        self.np=np;self.voice=voice;self.weights=folder/FALLBACK;self.phonemizers={};self.data_dir=folder.parent
        self.g2p=self.phonemizer_for(voice);self.fallback=self.g2p.neural is not None
    @staticmethod
    def open_model(rt,path,options):
        """(session, True) with pitch and effort control, or the plain model (moods then change pace and loudness only)."""
        from .kokoro_mood import pausable,steerable
        try:
            model=steerable(Path(path).read_bytes())
            model=model and (pausable(model) or model)
            if model is not None:return rt.InferenceSession(model,options,providers=['CPUExecutionProvider']),True
        except Exception:pass      # an onnxruntime that rejects the added operators must not cost the player the voice
        return rt.InferenceSession(str(path),options,providers=['CPUExecutionProvider']),False
    def phonemizer_for(self,voice):
        """British pronunciation for the UK voices (ids starting with b), American for the rest; built once each."""
        uk=british(voice)
        if uk not in self.phonemizers:
            from .kokoro_g2p import Phonemizer
            self.phonemizers[uk]=Phonemizer(self.weights,british=uk)
        return self.phonemizers[uk]
    def style_for(self,voice,mood,count):
        """Style vector for a phoneme count. Its first half is the voice's sound, the second its phrasing; a mood blends only the second."""
        style=self.styles[voice][min(count,len(self.styles[voice]))-1].reshape(1,-1)
        name,share=mood.lean or ('',0);other=getattr(self,'lean',{}).get(name)
        if other is None:return style
        style=style.copy();half=style.shape[1]//2
        style[:,half:]=(1-share)*style[:,half:]+share*other[min(count,len(other))-1].reshape(1,-1)[:,half:]
        return style
    def synth(self,text,speed=1.0,voice=None,mood='neutral',strength=1.0):
        voice=voice or self.voice;m=mannered(tone(mood,strength),voice,mood,strength);creature=CREATURES.get(voice)
        if creature:m=creature_voice.delivery(m,creature)
        text=words(text,mood,strength);speed=max(0.5,min(2.0,float(speed)*m.pace))
        extra={k:np_float(v) for k,v in zip(INPUTS,(m.pitch,m.range,m.floor,m.energy))} if getattr(self,'steered',False) else {}
        if voice not in VOICES or voice not in self.styles:raise ValueError('Unknown Kokoro voice.')
        np=self.np;parts=[]
        g2p=self.phonemizer_for(voice) if getattr(self,'phonemizers',None) is not None else self.g2p
        if getattr(self,'data_dir',None) is not None and hasattr(g2p,'use_list'):
            from .pronunciations import load
            g2p.use_list(load(self.data_dir))      # the player's list, re-read only when the file changes
        phonemes=g2p.phonemize(str(text)[:MAX_TEXT])
        if voice in ACCENTED and mood not in ('alert','urgent'):phonemes=japanese_accent.apply(phonemes)      # warnings stay plain
        for ids in tokens_for(phonemes):
            audio=self.session.run(None,{self.input:np.array([[0,*ids,0]],dtype=np.int64),'style':self.style_for(voice,m,len(ids)),
                                         'speed':np_float(speed),**extra,**({HOLD:np.array([holds(ids,PAUSES[mood][0])],dtype=np.float32)} if getattr(self,'held',False) else {})})[0]
            parts.append(trim(np.asarray(audio,dtype=np.float32).ravel()))
        if not parts:return np.zeros(0,dtype=np.float32)
        samples=np.concatenate(parts)
        if creature:samples=creature_voice.apply(samples,creature,RATE,creature_voice.PLAIN_WARNING if mood in ('alert','urgent') else 1.0,seed=len(text))
        return finish(samples,m,RATE)

class SoundDeviceOutput:
    """Blocking writer for one utterance session."""
    def __init__(self,device=None):
        import sounddevice as sd
        from .voice import opened,options
        self.stream=opened(sd.OutputStream,samplerate=RATE,channels=1,dtype='float32',device=device,**options(sd,device,'output'))
    def write(self,block):
        self.stream.write(block.reshape(-1,1))
    def close(self):
        from .voice import closed
        closed(self.stream)

class Speaker:
    """Queue sentences with say(); events go to on_event(kind, generation) from worker threads.

    kinds: 'started' (first audio of an utterance), 'finished' (queue drained), 'failed' (engine or device error),
    'own_failed' (the player's own voice could not be used, so the Kokoro voice speaks instead).
    """
    def __init__(self,engine_factory,output_factory=SoundDeviceOutput,on_event=None,own_factory=None):
        self.engine_factory=engine_factory;self.own_factory=own_factory;self.own_engine=None;self.own='';self.own_bad=None;self.own_warnings=False;self.output_factory=output_factory;self.on_event=on_event or (lambda kind,gen:None)
        self.engine=None;self.lock=threading.Lock();self.generation=0;self.texts=queue.Queue();self.audio=queue.Queue()
        self.pending=0;self.queued=deque();self.started_gen=None;self.speed=1.0;self.volume=0.8;self.device=None;self.voice=None;self.error=None
        self.device_lost=False      # the last failure came from the sound device, not from making the voice
        self.effect='off';self.gen_effect={}
        self.strength=1.0;self.clips=True;self.ready={};self.ready_key=None;self.ready_left=[];self.joined=None
        self.threads=[threading.Thread(target=self._synth_loop,daemon=True,name='kokoro-synth'),
                      threading.Thread(target=self._play_loop,daemon=True,name='kokoro-play')]
        for thread in self.threads:thread.start()

    def configure(self,*,rate=0,volume=80,device=None,voice=None,effect='off',expression='full',clips=True,own='',own_warnings=False):
        """own: id of a voice made from the player's recording for the ship computer (pocket_voice), or ''.
        own_warnings: say the warnings in that voice too, instead of playing the acted recordings."""
        from .voice_fx import EFFECTS
        if not 0<=volume<=100:raise ValueError('Invalid volume.')
        if voice is not None and voice not in VOICES:raise ValueError('Unknown Kokoro voice.')
        if effect not in EFFECTS:raise ValueError('Unknown comms effect.')
        if expression not in EXPRESSION:raise ValueError('Unknown voice expression.')
        self.speed=speed_for(rate);self.volume=volume/100;self.device=device;self.voice=voice;self.effect=effect
        self.strength=EXPRESSION[expression][1];self.clips=bool(clips)
        own=own if self.own_factory else ''
        if own!=self.own:self.own_bad=None
        self.own=own;self.own_warnings=bool(own_warnings)

    def warm(self):
        """Load the model in the background so the first reply does not pay for it."""
        self.texts.put((self.generation,None,None,False,None))

    def recordings(self,sentences):
        """The sentences to play from recordings, or None to speak the reply live. They are the Nexus voice, so only its blends use them,
        and the player's own voice, which keeps the acted warnings unless the player asked for theirs."""
        if not self.clips:return None
        sentences=list(sentences)
        if voice_clips.cockpit(sentences) and not (self._own() and self.own_warnings and not self._online()):return voice_clips.plan(sentences)
        if self._own():
            if self.own_warnings and not self._online():return None
        elif not str(self.voice or DEFAULT_VOICE).startswith('nexus_'):return None
        return voice_clips.plan(sentences)

    def _own(self):
        """The own voice to speak with, or '' when none is chosen or it just failed."""
        return self.own if self.own!=self.own_bad else ''

    def _online(self):
        """An online voice (voice_cloud): never used for warnings, which must not wait for the internet."""
        return self.own.startswith('eleven:')

    def say(self,text,mood='calm',recorded=False,voice=None):
        """voice: another crew member's, for this sentence only. The ship computer's voice and its ready-made warnings stay as they are."""
        if mood not in MOODS:raise ValueError('Unknown voice mood.')
        if voice is not None and voice not in VOICES:raise ValueError('Unknown Kokoro voice.')
        text=str(text).strip()
        if not text:return self.generation
        with self.lock:
            if self.pending>=MAX_QUEUE:return self.generation
            first=self.pending==0;gen=self.generation
            # Warnings, recordings and the player's own voice (made in pieces already) stay whole.
            whole=not first or recorded or mood in ('alert','urgent') or voice is None and self._own()
            pieces=[text[:MAX_TEXT]] if whole else opening(text[:MAX_TEXT]);self.pending+=len(pieces);self.queued.extend(pieces)
        if first:self.audio.put((gen,None,'off',0,False))      # open the audio device while the voice is still being made
        for piece in pieces:self.texts.put((gen,piece,mood,recorded,voice))
        return gen

    def close_reply(self):
        """Queue the comms release burst after the sentences said so far. False (nothing queued) when the effect is off."""
        if self.effect=='off':return False
        with self.lock:
            self.pending+=1;gen=self.generation;self.queued.append(None)
        self.texts.put((gen,CLOSE,None,False,None))
        return True

    def active(self):
        with self.lock:return self.pending>0

    def unsaid(self):
        """The sentences of this reply that have not been played to their end, the one playing now included."""
        with self.lock:return [text for text in self.queued if text is not None]

    def stop(self):
        with self.lock:
            self.generation+=1;self.pending=0;self.queued.clear();self.started_gen=None
        for q in (self.texts,self.audio):
            try:
                while True:q.get_nowait()
            except queue.Empty:pass

    def close(self):
        """End both threads and let go of the model (some 300 MB). For a player that another one has replaced."""
        self.stop();self.texts.put(None);self.audio.put(None)

    def _current(self,gen):
        with self.lock:return gen==self.generation

    def _done_one(self,gen):
        with self.lock:
            if gen!=self.generation:return False
            if self.queued:self.queued.popleft()
            self.pending=max(0,self.pending-1);return self.pending==0

    @staticmethod
    def _with_squelch(samples,effect,closing):
        """Radio key click before the first sentence and release burst after the last (ship and radio effects)."""
        if effect=='off':return samples
        import numpy as np
        from .voice_fx import squelch
        burst=squelch(effect,closing,RATE)
        return np.concatenate((samples,burst) if closing else (burst,samples)) if len(burst) else samples

    def _next_job(self):
        """The next queued sentence. While there is none, get one of the READY warnings rendered at a time."""
        while True:
            key=(self.speed,self.voice,self.strength,self.clips,self._own(),self.own_warnings)
            if key!=self.ready_key:
                self.ready_key=key;self.ready={};self.ready_left=[] if key[4] else [line for line in READY if self.recordings([line[0]]) is None]
            if self.engine is None or not self.ready_left:return self.texts.get()
            try:return self.texts.get(timeout=0.2)
            except queue.Empty:pass
            if self.active():continue          # still talking: leave the processor alone
            line=self.ready_left.pop(0)
            try:self.ready[line]=self.engine.synth(line[0],key[0],key[1],mood=line[1],strength=key[2])
            except Exception:self.ready_left=[]     # only a head start; the warning itself reports a broken engine
    def _render(self,text,mood,recorded=False,voice=None):
        if recorded:
            saved=voice_clips.load(text)
            if saved is not None:return saved
        if self.engine is None:self.engine=self.engine_factory()
        if voice is not None:return self.engine.synth(text,self.speed,voice,mood=mood,strength=self.strength)
        key=(self.speed,self.voice,self.strength)
        saved=self.ready.get((text,mood)) if key+(self.clips,self._own(),self.own_warnings)==self.ready_key else None
        return saved if saved is not None else self.engine.synth(text,key[0],key[1],mood=mood,strength=key[2])

    def _own_voices(self):
        if self.own_engine is None:self.own_engine=self.own_factory()
        return self.own_engine

    def _own_failed(self,gen,exc):
        """Never stay silent: the Kokoro voice takes over until another own voice is chosen."""
        self.error=type(exc).__name__;self.own_bad=self.own;self.on_event('own_failed',gen)

    def _pause(self,gen,mood,recorded):
        """Silent samples before a sentence: a breath before every one but the first."""
        pause=PAUSES[mood][1]/max(self.speed,0.5) if self.joined==gen and not recorded else 0
        self.joined=gen
        return int(RATE*pause)

    def _say_own(self,gen,text,mood,effect):
        """Speak with the player's own voice, playing each piece as it is made. False: nothing was queued."""
        pieces=[];last=None
        try:
            for piece in self._own_voices().stream(self.own,text):
                if not self._current(gen):return True
                if effect!='off':pieces.append(piece);continue      # a comms effect needs the whole sentence
                self.audio.put((gen,piece,effect,0 if last is not None else self._pause(gen,mood,False),False));last=piece
            if effect!='off' and pieces:
                import numpy as np
                from .voice_fx import apply
                samples=apply(np.concatenate(pieces),effect,RATE,seed=len(text));pause=self._pause(gen,mood,False)
            elif last is not None:samples=last[:0];pause=0      # nothing left to play: marks the sentence as done
            else:raise ValueError('No speech was made.')
        except Exception as exc:
            self._own_failed(gen,exc)
            if last is None:return False
            samples=last[:0];pause=0
        if self._current(gen):self.audio.put((gen,samples,effect,pause,True))
        return True

    def _synth_loop(self):
        while True:
            job=self._next_job()
            if job is None:self.engine=self.own_engine=None;self.ready={};return
            gen,text,mood,recorded,voice=job
            try:
                if text is None:
                    if self._own():
                        try:self._own_voices().warm(self.own)
                        except Exception as exc:self._own_failed(gen,exc)
                    if self.engine is None:self.engine=self.engine_factory()
                if text is None or not self._current(gen):continue
                effect=self.effect
                if text is CLOSE:
                    import numpy as np
                    self.audio.put((gen,self._with_squelch(np.zeros(0,dtype=np.float32),effect,True),effect,0,True));continue
                if voice is None and not recorded and self._own() and not (self._online() and mood in ('alert','urgent')) and self._say_own(gen,text,mood,effect):continue
                samples=self._render(text,mood,recorded,voice)
                if effect!='off':
                    from .voice_fx import apply
                    samples=apply(samples,effect,RATE,seed=len(text))
                pause=self._pause(gen,mood,recorded)
                if self._current(gen):self.audio.put((gen,samples,effect,pause,True))
            except Exception as exc:  # engine/model failure: report the type only, never the text
                self.error=type(exc).__name__;self.device_lost=False
                if text is not None and self._current(gen):self.stop();self.on_event('failed',gen)

    def _play_loop(self):
        output=None
        while True:
            try:item=self.audio.get(timeout=0.5 if output else None)
            except queue.Empty:
                if output is not None and not self.active():      # still making the next sentence: keep the device
                    try:output.close()
                    except Exception:pass
                    output=None
                continue
            if item is None:
                try:
                    if output is not None:output.close()
                except Exception:pass
                return
            gen,samples,effect,pause,last=item
            if not self._current(gen):continue
            try:
                if output is None:output=self.output_factory(self.device)
                if samples is None:continue
                with self.lock:first=self.started_gen!=gen;self.started_gen=gen
                if first:
                    self.on_event('started',gen)
                    if len(samples):samples=self._with_squelch(samples,effect,False)
                scaled=samples*self.volume;quiet=(samples*0)[:BLOCK]
                while pause>0 and len(quiet) and self._current(gen):
                    output.write(quiet[:pause]);pause-=len(quiet)
                for start in range(0,len(scaled),BLOCK):
                    if not self._current(gen):break
                    output.write(scaled[start:start+BLOCK])
                # A sound device may hold back a last part-filled buffer until more arrives or it is closed, which cut the end
                # off "Proximity warning" and played it later (owner report 2026-12-23). Silence pushes it out at once.
                if last and len(quiet) and self.audio.empty():
                    left=int(RATE*TAIL)
                    while left>0 and self._current(gen) and self.audio.empty():
                        output.write(quiet[:left]);left-=len(quiet)
                if last and self._done_one(gen):self.on_event('finished',gen)
            except Exception as exc:
                self.error=type(exc).__name__;self.device_lost=True
                try:
                    if output is not None:output.close()
                except Exception:pass
                output=None
                if self._current(gen):self.stop();self.on_event('failed',gen)
