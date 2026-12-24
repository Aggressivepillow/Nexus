"""Voices made from a short recording, spoken on this PC with Kyutai's Pocket TTS (onnxruntime on the CPU).

Recordings stay in DATA/own_voices and never leave the computer; the model files come from ``pocket_setup``. A voice is
added only after the player confirms it is theirs or they have the person's clear permission (``confirmed``).

Inference follows ``pocket_tts_onnx.py`` from https://huggingface.co/KevinAHM/pocket-tts-onnx (code Apache-2.0),
rewritten for Nexus. Model: Pocket TTS by Kyutai, CC BY 4.0, ONNX export by KevinAHM.
"""
import json
import os
import re
import uuid
import wave
from datetime import date
from pathlib import Path

SR=24000
SUBDIR='own_voices'
INDEX='index.json'
MAX_VOICES=8
MIN_SECONDS=4
MAX_SECONDS=30               # the model learns a voice from a few seconds; more only slows loading
MAX_FILE=30*1024*1024
MAX_INDEX=64*1024
MAX_PIECE_TOKENS=50
THREADS=2                    # two cores were as fast as four in testing and leave the rest to the game
TEMPERATURE=0.7
EOS_LOGIT=-4.0
CHUNKS=(8,8,12)              # latent frames decoded per piece of audio (80 ms each); the last size repeats
ID=re.compile(r'[0-9a-f]{12}\Z')


def read_wav(path):
    """float32 mono samples at 24 kHz from a PCM WAV file."""
    import numpy as np
    path=Path(path)
    if path.stat().st_size>MAX_FILE:raise ValueError('That file is too large. Use a recording of 30 seconds or less.')
    try:
        with wave.open(str(path),'rb') as f:
            width,channels,rate,count=f.getsampwidth(),f.getnchannels(),f.getframerate(),f.getnframes()
            if width not in (1,2,3,4) or not 1<=channels<=8 or not 8000<=rate<=192000:raise ValueError('Unsupported WAV file.')
            raw=f.readframes(min(count,rate*(MAX_SECONDS+30)))
    except (wave.Error,EOFError):
        raise ValueError('Nexus reads plain (PCM) WAV files. Save the recording as 16-bit WAV, or record it here.') from None
    raw=raw[:len(raw)-len(raw)%(width*channels)]
    if width==1:data=(np.frombuffer(raw,np.uint8).astype(np.float32)-128)/128
    elif width==3:
        b=np.frombuffer(raw,np.uint8).reshape(-1,3).astype(np.int32)
        v=b[:,0]|b[:,1]<<8|b[:,2]<<16;data=((v^0x800000)-0x800000).astype(np.float32)/8388608
    else:data=np.frombuffer(raw,'<i2' if width==2 else '<i4').astype(np.float32)/(32768 if width==2 else 2147483648)
    return resample(data.reshape(-1,channels).mean(axis=1),rate)


def resample(samples,rate,target=SR):
    """Windowed-sinc resampling, so a 44.1 or 48 kHz recording does not alias."""
    import numpy as np
    samples=np.asarray(samples,dtype=np.float32)
    if rate==target or not len(samples):return samples
    scale=min(1.0,target/rate);half=int(16/scale)+1;out=int(len(samples)*target/rate)
    padded=np.concatenate((np.zeros(half),samples,np.zeros(half+1)));result=np.empty(out,dtype=np.float32)
    offsets=np.arange(-half+1,half+1)
    for start in range(0,out,8192):
        at=np.arange(start,min(out,start+8192))*(rate/target);base=np.floor(at).astype(np.int64)
        x=offsets[None,:]-(at-base)[:,None]
        kernel=scale*np.sinc(scale*x)*(0.5+0.5*np.cos(np.pi*np.clip(x/half,-1,1)))
        result[start:start+len(at)]=(padded[base[:,None]+offsets[None,:]+half]*kernel).sum(axis=1)
    return result


def prepare(samples):
    """Trim the silence, keep at most 30 s and even the loudness; refuse what is too short or silent to copy."""
    import numpy as np
    from .kokoro_voice import trim
    samples=np.asarray(samples,dtype=np.float32).ravel()
    if not len(samples) or not np.isfinite(samples).all() or float(np.abs(samples).max())<0.02:
        raise ValueError('The recording is silent or far too quiet. Check the microphone and record again.')
    samples=trim(samples,top_db=40)[:MAX_SECONDS*SR]
    if len(samples)<MIN_SECONDS*SR:raise ValueError(f'Use at least {MIN_SECONDS} seconds of speech; about 15 seconds works well.')
    return (samples*(0.9/float(np.abs(samples).max()))).astype(np.float32)


def folder(data_dir):
    return Path(data_dir)/SUBDIR


def listing(data_dir,*,strict=False):
    """{voice id: name} for the saved voices whose recording is still there.
    strict: raise when the list can't be read, so adding or removing one voice never drops the others."""
    path=folder(data_dir)/INDEX
    try:
        if path.stat().st_size>MAX_INDEX:return {}
        raw=json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:return {}
    except OSError:
        if strict:raise ValueError('Your saved voices are in use by another program. Try again in a moment.') from None
        return {}
    except ValueError:return {}      # damaged: safe_store.write keeps a copy before the next save
    if not isinstance(raw,dict):return {}
    out={}
    for key,row in list(raw.items())[:MAX_VOICES]:
        if ID.match(key) and isinstance(row,dict) and isinstance(row.get('name'),str) and (folder(data_dir)/(key+'.wav')).is_file():
            out[key]=row['name'][:40]
    return out


def _write_index(data_dir,names):
    from .safe_store import write
    write(folder(data_dir)/INDEX,json.dumps({k:{'name':v,'added':date.today().isoformat(),'permission_confirmed':True} for k,v in names.items()}),limit=MAX_INDEX)


def add(data_dir,name,samples,*,confirmed):
    """Save a prepared recording as a new voice and return its id."""
    import numpy as np
    if confirmed is not True:raise ValueError('Confirm that this is your voice or that you have permission to use it.')
    name=' '.join(str(name).split())[:40]
    if not name:raise ValueError('Give the voice a name.')
    names=listing(data_dir,strict=True)
    if len(names)>=MAX_VOICES:raise ValueError(f'Nexus keeps up to {MAX_VOICES} voices. Delete one first.')
    if name.casefold() in {n.casefold() for n in names.values()}:raise ValueError('You already have a voice with that name.')
    audio=prepare(samples);root=folder(data_dir);root.mkdir(parents=True,exist_ok=True)
    key=uuid.uuid4().hex[:12]
    with wave.open(str(root/(key+'.wav')),'wb') as f:
        f.setnchannels(1);f.setsampwidth(2);f.setframerate(SR);f.writeframes((np.clip(audio,-1,1)*32767).astype('<i2').tobytes())
    _write_index(data_dir,{**names,key:name})
    return key


def remove(data_dir,key):
    if not ID.match(str(key)):raise ValueError('Unknown voice.')
    names=listing(data_dir,strict=True);names.pop(key,None)
    (folder(data_dir)/(key+'.wav')).unlink(missing_ok=True)
    if folder(data_dir).is_dir():_write_index(data_dir,names)


def split_text(text,count,limit=MAX_PIECE_TOKENS):
    """Break a long sentence at punctuation (then at spaces) into pieces of at most ``limit`` tokens."""
    out=[];current=''
    for part in re.split(r'(?<=[.!?;:,])\s+',' '.join(str(text).split())):
        for word in ([part] if count(part)<=limit else part.split()):
            joined=(current+' '+word).strip()
            if current and count(joined)>limit:out.append(current);current=word
            else:current=joined
    if current:out.append(current)
    return out


def prompt(text):
    """(text as the model expects it, frames to keep after it signals the end)."""
    text=text.strip();frames=(3 if len(text.split())<=4 else 1)+2
    if not text[0].isupper():text=text[0].upper()+text[1:]
    if text[-1].isalnum():text+='.'
    return text,frames


class PocketEngine:
    """The Pocket TTS models in one folder; ``voice(samples)`` then ``stream(text, state)``."""
    def __init__(self,path,*,threads=THREADS,rt=None,tokenizer=None,seed=None):
        import numpy as np
        if rt is None:import onnxruntime as rt
        self.np=np;self.rt=rt;self.path=Path(path);self.threads=max(1,min(8,int(threads)))
        self.meta=json.loads((self.path/'bundle.json').read_text(encoding='utf-8'))
        if int(self.meta['sample_rate'])!=SR:raise ValueError('Unexpected voice model.')
        if tokenizer is None:
            import sentencepiece
            tokenizer=sentencepiece.SentencePieceProcessor(model_file=str(self.path/'tokenizer.model'))
        self.tokenizer=tokenizer;self.latent=int(self.meta['latent_dim']);self.width=int(self.meta['conditioning_dim'])
        self.bos=np.load(self.path/'bos_before_voice.npy',allow_pickle=False).astype(np.float32) if self.meta.get('insert_bos_before_voice') else None
        self.conditioner=self._open('text_conditioner.onnx');self.main=self._open('flow_lm_main_int8.onnx')
        self.flow=self._open('flow_lm_flow_int8.onnx');self.decoder=self._open('mimi_decoder_int8.onnx')
        self.random=np.random.default_rng(seed)

    def _open(self,name):
        options=self.rt.SessionOptions();options.intra_op_num_threads=self.threads;options.inter_op_num_threads=1
        options.enable_cpu_mem_arena=False      # about half the memory for the same speed
        return self.rt.InferenceSession(str(self.path/name),options,providers=['CPUExecutionProvider'])

    def _state(self,manifest):
        np=self.np;state={}
        types={'float32':np.float32,'float16':np.float16,'int64':np.int64,'bool':np.bool_}
        for entry in manifest:
            fill={'nan':np.nan,'ones':1}.get(entry['fill'],0)
            state[entry['input_name']]=np.full(entry['shape'],fill,dtype=types[entry['dtype']])
        return state

    def _run(self,session,feed,state,manifest,offset):
        result=session.run(None,{**feed,**state})
        for entry in manifest:state[entry['input_name']]=result[offset+entry['index']]
        return result

    def voice(self,samples):
        """Model state for a voice, from its recording. The encoder is only needed here, so it is dropped afterwards."""
        np=self.np
        audio=np.asarray(samples,dtype=np.float32).reshape(1,1,-1)
        encoded=self._open('mimi_encoder.onnx').run(None,{'audio':audio})[0].astype(np.float32)
        encoded=encoded.reshape(1,-1,encoded.shape[-1])
        if self.bos is not None:encoded=np.concatenate((self.bos,encoded),axis=1)
        manifest=self.meta['flow_lm_state_manifest'];state=self._state(manifest)
        self._run(self.main,{'sequence':np.zeros((1,0,self.latent),np.float32),'text_embeddings':encoded},state,manifest,2)
        return state

    def _frames(self,ids,voice,after_end):
        np=self.np;manifest=self.meta['flow_lm_state_manifest']
        state={k:v.copy() for k,v in voice.items()}
        embedded=self.conditioner.run(None,{'token_ids':np.array([ids],np.int64)})[0]
        if embedded.ndim==2:embedded=embedded[None]
        none=np.zeros((1,0,self.latent),np.float32);no_text=np.zeros((1,0,self.width),np.float32)
        self._run(self.main,{'sequence':none,'text_embeddings':embedded},state,manifest,2)
        current=np.full((1,1,self.latent),np.nan,np.float32);end=None
        start=np.zeros((1,1),np.float32);stop=np.ones((1,1),np.float32)
        frame_rate=float(self.meta['frame_rate'])
        for step in range(int((len(ids)/3+2)*frame_rate)+1):          # a ceiling, so a missed end cannot run on
            result=self._run(self.main,{'sequence':current,'text_embeddings':no_text},state,manifest,2)
            if end is None and result[1][0][0]>EOS_LOGIT:end=step
            if end is not None and step>=end+after_end:return
            x=self.random.normal(0.0,TEMPERATURE**0.5,(1,self.latent)).astype(np.float32)
            x=x+self.flow.run(None,{'c':result[0],'s':start,'t':stop,'x':x})[0]
            current=x.reshape(1,1,self.latent)
            yield current

    def stream(self,text,voice):
        """float32 audio at 24 kHz, piece by piece as it is made."""
        np=self.np;manifest=self.meta['mimi_state_manifest']
        for piece in split_text(text,lambda t:len(self.tokenizer.encode(t))):
            prompted,after_end=prompt(piece)
            state=self._state(manifest);held=[];sent=0
            def decode():
                audio=self._run(self.decoder,{'latent':np.concatenate(held,axis=1)},state,manifest,1)[0]
                held.clear();return np.clip(np.asarray(audio,np.float32).reshape(-1),-1.0,1.0)
            for latent in self._frames(self.tokenizer.encode(prompted),voice,after_end):
                held.append(latent)
                if len(held)>=CHUNKS[min(sent,len(CHUNKS)-1)]:sent+=1;yield decode()
            if held:yield decode()


class OwnVoices:
    """The player's saved voices, loaded when first spoken."""
    def __init__(self,data_dir,engine=None):
        self.data_dir=Path(data_dir);self.engine=engine;self.states={}

    def warm(self,key):
        """The voice's model state, loading the models and the recording once."""
        if key not in self.states:
            from . import pocket_setup
            if key not in listing(self.data_dir):raise ValueError('That voice has been deleted.')
            if self.engine is None:
                if not pocket_setup.installed(pocket_setup.target(self.data_dir)):raise ValueError('The voice copying files are missing.')
                self.engine=PocketEngine(pocket_setup.target(self.data_dir))
            self.states={key:self.engine.voice(read_wav(folder(self.data_dir)/(key+'.wav')))}    # one voice in memory at a time
        return self.states[key]

    def stream(self,key,text):
        from .pronunciations import load,respell
        state=self.warm(key)
        yield from self.engine.stream(respell(str(text),load(self.data_dir)),state)
