"""Record the warnings in Nexus's acted voice (developer tool; never runs on the player's PC).

Needs torch, qwen-tts, faster-whisper and librosa in their own environment, the Qwen3-TTS-12Hz-1.7B-Base model and a
faster-whisper English model, both downloaded by hand. The reference clip was made with Qwen3-TTS VoiceDesign from a text
description, so it is nobody's real voice. Each recording is checked by speech recognition and retried with another seed
when the words do not match. Safe to stop and start again: finished clips are kept in --work.

    python scripts/record_voice_clips.py --model Qwen3-TTS-12Hz-1.7B-Base --whisper small.en --work clips
"""
import argparse
import hashlib
import json
import re
import sys
import wave
import zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from sc_copilot.voice_clips import COCKPIT,INDEX,PACK,RATE,lines

REFERENCE=Path(__file__).with_name('voice_clips_reference.wav')
REFERENCE_TEXT='Hull, six percent! Get out of there!'
ONES='zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split()
TENS='- - twenty thirty forty fifty sixty seventy eighty ninety'.split()

def number(n):
    return ONES[n] if n<20 else TENS[n//10]+('' if n%10==0 else '-'+ONES[n%10])

def said(sentence):
    """The text given to the voice model: numbers as words, full stops as exclamations."""
    text=re.sub(r'\d+',lambda m:number(int(m.group())),sentence).replace(' percent',' percent')
    text=re.sub(r'^(Hull|Shields) ',r'\1, ',text) if 'percent' in text else text
    return text[:-1]+'!' if text.endswith('.') else text

def plain(text):
    text=re.sub(r'\d+',lambda m:number(int(m.group())) if int(m.group())<100 else m.group(),text.lower().replace('%',' percent'))
    return re.sub(r'[^a-z]','',text.replace('gonna','going to').replace('outta','out of'))

def main():
    p=argparse.ArgumentParser();p.add_argument('--model',required=True);p.add_argument('--whisper',required=True);p.add_argument('--work',required=True)
    p.add_argument('--batch',type=int,default=8);p.add_argument('--tries',type=int,default=5);a=p.parse_args()
    import numpy as np,torch,librosa
    from faster_whisper import WhisperModel
    from qwen_tts import Qwen3TTSModel
    from sc_copilot.kokoro_voice import trim
    work=Path(a.work);work.mkdir(parents=True,exist_ok=True)
    model=Qwen3TTSModel.from_pretrained(a.model,device_map='cpu',dtype=torch.float32)
    ears=WhisperModel(a.whisper,device='cpu',compute_type='int8')
    # The recordings copy the delivery of the reference.
    prompt=model.create_voice_clone_prompt(ref_audio=str(REFERENCE),ref_text=REFERENCE_TEXT)
    wanted=[s for s in lines() if s not in COCKPIT];path=lambda s:work/(hashlib.sha256(s.encode()).hexdigest()[:16]+'.wav')
    def score(sentence,audio):
        heard=' '.join(s.text for s in ears.transcribe(librosa.resample(audio,orig_sr=RATE,target_sr=16000),language='en',beam_size=5)[0])
        import difflib
        words=len(sentence.split())
        return difflib.SequenceMatcher(None,plain(sentence),plain(heard)).ratio()-(0.5 if len(audio)/RATE>0.6*words+1.8 else 0),heard.strip()
    todo=[s for s in wanted if not path(s).exists()];best={}
    todo.sort(key=len)
    for attempt in range(a.tries):
        left=[s for s in todo if best.get(s,(0,))[0]<0.999]
        for start in range(0,len(left),a.batch):
            batch=left[start:start+a.batch];torch.manual_seed(1000*attempt+start)
            limit=int(12*max(0.6*len(s.split())+1.8 for s in batch))
            waves,rate=model.generate_voice_clone(text=[said(s) for s in batch],language=['English']*len(batch),
                                                  voice_clone_prompt=prompt*len(batch),max_new_tokens=limit)
            assert rate==RATE
            for s,w in zip(batch,waves):
                w=trim(np.asarray(w,dtype=np.float32),top_db=45)
                w=w*(0.15/max(float(np.sqrt((w**2).mean())),1e-6))
                w=np.where(np.abs(w)>0.6,np.sign(w)*(0.6+0.35*np.tanh((np.abs(w)-0.6)/0.35)),w).astype(np.float32)
                value,heard=score(s,w)
                if s not in best or value>best[s][0]:best[s]=(value,w,heard)
                # A clip that is clearly right, or the last chance, is written at once so a restart keeps it.
                if best[s][0]>=0.999 or attempt==a.tries-1:
                    with wave.open(str(path(s)),'wb') as out:
                        out.setnchannels(1);out.setsampwidth(2);out.setframerate(RATE);out.writeframes((best[s][1]*32767).astype('<i2').tobytes())
                    path(s).with_suffix('.json').write_text(json.dumps({'sentence':s,'score':round(best[s][0],3),'heard':best[s][2]}))
            print('try',attempt+1,start+len(batch),'of',len(left),flush=True)
    index={s:path(s).name for s in wanted if path(s).exists()}
    # The "pull up" and "altitude" lines are made by make_pull_up.py, so they are carried over from the pack as it is.
    with zipfile.ZipFile(PACK) as z:
        old=json.loads(z.read(INDEX));kept={old[s]:z.read(old[s]) for s in COCKPIT if s in old}
    index.update({s:old[s] for s in COCKPIT if s in old})
    with zipfile.ZipFile(PACK,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr(INDEX,json.dumps(index,sort_keys=True))
        for name in sorted(set(index.values())):
            if name in kept:z.writestr(name,kept[name])
            else:z.write(work/name,name)
    print('packed',len(index),'of',len(wanted),PACK.stat().st_size,'bytes')

if __name__=='__main__':main()
