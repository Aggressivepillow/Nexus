"""One-click self-test on the player's own PC: each check reports pass, warn, fail or skip with how long it took.

Checks: other operations and the scheduled-sync lock, the knowledge database, offline commands, Ollama, the selected
model and how much of it sits in GPU memory (/api/ps), a real chat round trip through core.answer, Windows speech
rendered to a WAV file (and transcribed back when a Whisper model is set; with a Gemini or OpenAI key saved, up to
COMPARE_SENTENCES sentences heard by Whisper and by those services), the game telemetry port, the live stream,
the game's action list, and the code-only safety rules (every action, combat included, waits for confirmation; bug-report redaction).

Nothing here downloads a model or sends a game action. The only use of the network beyond loopback is the speech comparison
(owner requests 2026-12-27): computer-made speech of set sentences and saved game names, on the player's own keys, never in private mode. The report is scrubbed with
the Report bug rules and refused if the passphrase or the OS user name is still in it. Play-test steps that the code
can fully check are filled in, but never over a result the player recorded by hand.
"""
import http.client
import json
import math
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import wave
from dataclasses import dataclass,field
from pathlib import Path
from time import perf_counter

STATUSES=('pass','warn','fail','skip')
AUTO_PREFIX='Self-test: '
CHAT_QUESTION='Nexus self-test: in one sentence, what does a quantum drive do?'
SPOKEN_PHRASE='Landing gear down. Quantum drive ready.'
# The speech comparison. 200 sentences while Nexus was being tested (owner request 2026-12-27), 20 since 2026-12-31 (owner's yes).
# Google's free limits for gemini-transcribe-1 (rate limits page, 2026-12): 30 requests a minute, 300 a day, shared with the
# player's own talking. 3 asks only the three below.
COMPARE_SENTENCES=20
COMPARE_PER_MINUTE=24
COMPARE_PHRASES=(('Set a course for Lorville, then Orison.',('Lorville','Orison')),
                 ('Where can I sell Quantainium near MicroTech?',('Quantainium','MicroTech')),
                 ('Compare the Gladius with the Carrack in Pyro.',('Gladius','Carrack','Pyro')))
CATEGORY_LIMIT=80

DETAIL_LIMIT=500
REPORT_LIMIT=512*1024
# Play-test steps a check settles completely. Others need eyes or ears in the game and stay manual.
PLAYTEST={'offline_commands':'P03','telemetry_stream':'P08','game_actions':'P14','action_confirmation':'P17',
          'report_redaction':'P31','chat_round_trip':'P32'}


def _words(text):return [w for w in (part.strip('.,!?"\'').lower() for part in str(text).split()) if w]


def unexpected(exc):
    """An unexpected error, with enough to find it: type, message and where it was raised (file name, function, line).
    Only the file's base name is kept; the report scrubber removes any path left in the message."""
    import traceback
    frames=traceback.extract_tb(exc.__traceback__) if exc.__traceback__ else []
    where=''
    if frames:
        last=frames[-1];where=f' (in {Path(last.filename).name}:{last.lineno}, {last.name}'
        ours=[f for f in frames if 'sc_copilot' in f.filename.replace('\\','/')]
        if ours and ours[-1] is not last:where+=f'; called from {Path(ours[-1].filename).name}:{ours[-1].lineno}'
        where+=')'
    message=str(exc).replace('\n',' ').strip()[:200]
    if any(c in message for c in '/\\') or '@' in message:message=''   # could be a path or account: leave it out
    return f'{type(exc).__name__}'+(f': {message}' if message else '')+where+'.'


@dataclass
class Inputs:
    """Everything the checks need, captured on the UI thread before the test starts."""
    kb:object
    model:str='qwen2.5:3b'
    voice:str=''
    rate:int=0
    volume:int=80
    whisper_path:str=''
    busy:tuple=()                 # in-app operations running when the test was started
    telemetry_connected:bool=False
    live_state:object=None
    passphrase:str|None=None       # memory only: used for the action list and to redact the report
    settings:dict=field(default_factory=dict)
    session:dict=field(default_factory=dict)   # live UI state (booleans and the saved profile), not saved settings
    gemini_key:str=field(default='',repr=False)   # memory only; '' when no key is saved or in private mode
    openai_key:str=field(default='',repr=False)   # the same for OpenAI
    private:bool=False
    hints:tuple=()                # the words the recognizers are told to expect, as when the player talks


@dataclass
class Result:
    id:str
    title:str
    status:str
    seconds:float
    detail:str
    data:dict=field(default_factory=dict)

    def line(self):
        return f'{self.status.upper():4}  {self.title} ({self.seconds:.2f} s): {self.detail}'


class Skip(Exception):
    """A check that does not apply right now (for example, the game is not running)."""


class Warn(Exception):
    """Works, but not as well as it should."""


class Runner:
    def __init__(self,inputs,*,progress=None,cancel=None,open_url=None,provider_factory=None,platform=None,
                 run_process=subprocess.run,probe=None,list_actions=None,transcriber=None,opener=None,clock=time.monotonic):
        self.inputs=inputs;self.progress=progress;self.cancel=cancel;self.open_url=open_url
        self.provider_factory=provider_factory;self.platform=platform or sys.platform;self.run_process=run_process
        self.probe=probe;self.list_actions=list_actions;self.transcriber=transcriber;self.opener=opener;self.clock=clock
        self.results=[];self.facts={};self.catalog=None;self.stream_wait=4.0

    def check(self,id,title,fn):
        if self.cancel is not None and self.cancel.is_set():
            self.results.append(Result(id,title,'skip',0.0,'Self-test stopped.'));return
        if self.progress:self.progress(f'Self-test: {title}…')
        started=perf_counter();data={}
        try:status,detail='pass',fn(data)
        except Skip as exc:status,detail='skip',str(exc)
        except Warn as exc:status,detail='warn',str(exc)
        except Exception as exc:  # one broken check must not stop the rest
            status,detail='fail',(str(exc) if isinstance(exc,(AssertionError,ValueError,ConnectionError)) and str(exc) else
                                  unexpected(exc))
        self.results.append(Result(id,title,status,round(perf_counter()-started,3),str(detail)[:DETAIL_LIMIT],data))

    def run(self):
        self.check('busy','No other operation is holding Nexus',self.busy)
        self.check('knowledge','Knowledge database',self.knowledge)
        self.check('offline_commands','Offline commands (/ship, /lore)',self.offline_commands)
        self.check('ollama','Ollama reachable',self.ollama)
        self.check('model_gpu','Model loaded on the GPU',self.model_gpu)
        self.check('chat_round_trip','Chat round trip through the co-pilot',self.chat_round_trip)
        self.check('speech_render','Windows speech renders',self.speech_render)
        self.check('speech_roundtrip','Speech understood by Whisper',self.speech_roundtrip)
        self.check('telemetry_port','Game telemetry port',self.telemetry_port)
        self.check('telemetry_stream','Telemetry frames arriving',self.telemetry_stream)
        self.check('game_actions','Game action list (/actions)',self.game_actions)
        self.check('action_confirmation','Actions wait for confirmation',self.action_confirmation)
        self.check('report_redaction','Reports leave out the passphrase',self.report_redaction)
        self.check('speech_compare','Speech comparison: Whisper, Gemini, OpenAI',self.speech_compare)      # last: it takes minutes
        return self.results

    # Nexus itself.
    def busy(self,data):
        from .refresh_coordination import path_for
        data['operations']=list(self.inputs.busy)
        held=False
        try:
            db=sqlite3.connect(path_for(self.inputs.kb),timeout=.1)
            try:db.execute('BEGIN IMMEDIATE');db.rollback()
            finally:db.close()
        except sqlite3.OperationalError:held=True
        data['scheduled_sync_lock_held']=held
        notes=[]
        if self.inputs.busy:notes.append('running now: '+', '.join(self.inputs.busy)+'. Buttons and questions wait until it ends')
        if held:notes.append('a scheduled knowledge sync holds its lock (another Nexus window, or a sync still running)')
        if notes:raise Warn('; '.join(notes)+'.')
        return 'Nothing else running, so questions and downloads start straight away.'

    def knowledge(self,data):
        with self.inputs.kb.connect() as db:
            ok=db.execute('PRAGMA quick_check').fetchone()[0]=='ok'
            rows=db.execute('SELECT category,count(*) FROM records GROUP BY category ORDER BY count(*) DESC').fetchall()
        total=sum(n for _,n in rows)
        data['database_ok']=ok;data['total_records']=total;data['categories']=dict(rows[:CATEGORY_LIMIT])
        self.facts['records']=total
        if not ok:raise AssertionError('Database integrity check failed. Restore the recovery copy or acquire knowledge again.')
        if not total:raise AssertionError('The knowledge database is empty. Run Knowledge > Acquire initial knowledge.')
        top=', '.join(f'{c} {n:,}' for c,n in rows[:6])
        missing=[c for c in ('ships','locations','galactapedia_details') if c not in data['categories']]
        if missing:raise Warn(f'{total:,} records in {len(rows)} categories, but none for {", ".join(missing)}. Re-run Acquire initial knowledge. Largest: {top}.')
        return f'{total:,} records in {len(rows)} categories. Largest: {top}.'

    def offline_commands(self,data):
        from .core import answer
        if not self.facts.get('records'):raise AssertionError('No knowledge to answer from.')
        with self.inputs.kb.connect() as db:
            row=db.execute("SELECT name FROM records WHERE category='ships' AND name GLOB '[A-Za-z]*' ORDER BY length(name),name LIMIT 1").fetchone()
        if row is None:raise AssertionError('No ships in the database.')
        answers={}
        for command in (f'/ship {row[0]}','/lore Hurston'):
            reply=answer(command,self.inputs.kb,None)
            answers[command]=len(reply) if isinstance(reply,str) else 0
            if (not isinstance(reply,str) or len(reply.strip())<20 or reply.lstrip().lower().startswith(('no ','unknown','usage','advisor input'))
                    or 'no article text stored' in reply.lower()):
                raise AssertionError(f'{command} gave no usable answer: '+' '.join(str(reply).split())[:160])
        data['answer_chars']=answers
        return f'/ship {row[0]} and /lore Hurston both answered from the local database.'

    # Local AI.
    def ollama_json(self,path,body=None,timeout=5):
        from .ai_setup import _json
        return _json(path,body=body,timeout=timeout,open_url=self.open_url)

    def ollama(self,data):
        from .ai_setup import check
        state=check(self.inputs.model,open_url=self.open_url)
        data.update(version=state.version,model=self.inputs.model,model_installed=state.model_installed,
                    installed_models=list(state.installed)[:40],thinking_model=state.thinking)
        if state.error:raise AssertionError(state.error)
        if not state.running:raise AssertionError('Ollama is not answering on 127.0.0.1:11434. Start Ollama (system tray), then run the self-test again.')
        if not state.model_installed:raise AssertionError(f'Ollama {state.version} is running, but {self.inputs.model} is not installed. Use Settings > Local AI > Set up local AI.')
        self.facts['model_ready']=True
        return f'Ollama {state.version or "(version unknown)"} is running and {self.inputs.model} is installed.'

    def model_gpu(self,data):
        if not self.facts.get('model_ready'):raise Skip('Needs Ollama with the selected model installed.')
        from .ai_setup import installed_name
        started=perf_counter()
        # An empty prompt only loads the model. On its own GPU it stays loaded, else Ollama frees it after a minute.
        from .intelligence import ai_own_gpu,preferences
        from .core import DEDICATED_KEEP_ALIVE,LOAD_OPTIONS,Ollama
        profile=preferences(self.inputs.kb)
        try:ctx=Ollama(self.inputs.model,profile.get('performance','light')).configured(profile).performance[0] or 4096
        except (KeyError,ValueError):ctx=4096
        # Load with the context size chat uses: a different num_ctx would make the timed answer reload the model.
        self.ollama_json('/api/generate',{'model':self.inputs.model,'prompt':'','keep_alive':DEDICATED_KEEP_ALIVE if ai_own_gpu(profile) else '60s','options':{**LOAD_OPTIONS,'num_ctx':ctx}},timeout=300)
        load=perf_counter()-started
        models=self.ollama_json('/api/ps').get('models')
        if not isinstance(models,list):raise ValueError('Unexpected /api/ps reply.')
        wanted={self.inputs.model,self.inputs.model+':latest'}
        row=next((m for m in models[:64] if isinstance(m,dict) and (m.get('name') in wanted or m.get('model') in wanted)),None)
        if row is None:raise AssertionError('Ollama did not keep the model loaded, so its GPU use is unknown.')
        size,vram=row.get('size'),row.get('size_vram')
        if type(size) is not int or type(vram) is not int or size<=0 or not 0<=vram<=size*1.01:raise ValueError('Unexpected sizes in /api/ps.')
        share=min(100.0,vram*100/size)
        data.update(load_seconds=round(load,2),size_gb=round(size/1024**3,2),vram_gb=round(vram/1024**3,2),gpu_percent=round(share,1),
                    context=row.get('context_length') if type(row.get('context_length')) is int else None)
        text=f'{size/1024**3:.1f} GB loaded in {load:.1f} s, {share:.0f}% in GPU memory'
        if share>=99.5:return text+' (100% GPU).'
        if share<=0:raise AssertionError(text+'. It is running on the CPU: check the Ollama GPU setting (GGML_VK_VISIBLE_DEVICES) and drivers, or pick a smaller model.')
        raise Warn(text+f', {100-share:.0f}% on the CPU, which slows answers. Pick a smaller model or a lower context in Settings.')

    def chat_round_trip(self,data):
        if not self.facts.get('model_ready'):raise Skip('Needs Ollama with the selected model installed.')
        from .core import answer,Ollama
        from .intelligence import preferences
        performance=preferences(self.inputs.kb).get('performance','light')
        if performance=='offline':raise Skip('Performance is set to Offline, so chat does not use the model.')
        calls={'count':0,'seconds':0.0,'metrics':None}
        base=self.provider_factory or Ollama

        class Counting(base):
            def _chat(self,messages,cancel=None,progress=None,on_text=None):
                started=perf_counter()
                try:return super()._chat(messages,cancel,progress,on_text)
                finally:
                    calls['count']+=1;calls['seconds']+=perf_counter()-started;calls['metrics']=getattr(self,'last_metrics',None)
        # Streamed like the app: the time to the first words is what the player feels.
        first=[]
        def on_text(delta):
            if not first:first.append(perf_counter())
        import threading
        started=perf_counter()
        reply=answer(CHAT_QUESTION,self.inputs.kb,Counting(self.inputs.model,performance),cancel=threading.Event(),on_text=on_text)
        total=perf_counter()-started
        data.update(performance=performance,total_seconds=round(total,2),model_seconds=round(calls['seconds'],2),model_calls=calls['count'])
        if first:data['first_words_seconds']=round(first[0]-started,2)
        metrics=calls['metrics'] or {}
        if metrics.get('generated_tokens_per_second'):data['tokens_per_second']=metrics['generated_tokens_per_second']
        # Where the model time went (Ollama's own figures): loading, reading the prompt, writing the reply.
        for key,name in (('load_duration_ms','load_ms'),('prompt_eval_count','prompt_tokens'),('prompt_eval_duration_ms','prompt_ms'),
                         ('eval_count','reply_tokens'),('eval_duration_ms','reply_ms')):
            if key in metrics:data[name]=metrics[key]
        if not isinstance(reply,str) or not reply.strip():raise AssertionError('The co-pilot returned nothing.')
        if 'Offline search results only:' in reply:raise AssertionError(reply.split('Offline search results only:')[0].strip()[:300])
        if not calls['count']:raise Warn(f'Answered in {total:.1f} s without calling the model (a built-in advisor took it).')
        speed=f", {metrics['generated_tokens_per_second']:.0f} tokens/s" if metrics.get('generated_tokens_per_second') else ''
        firsts=f'first words after {data["first_words_seconds"]:.1f} s, ' if 'first_words_seconds' in data else ''
        parts=[f'{data[k]/1000:.1f} s {label}' for k,label in (('load_ms','loading'),('prompt_ms','reading the prompt'),('reply_ms','writing')) if k in data]
        split=f' Model time: {", ".join(parts)}.' if parts else ''
        warn=f' The model was reloaded for this answer ({data["load_ms"]/1000:.1f} s); answers after the first should skip that.' if data.get('load_ms',0)>=2000 else ''
        return f'Answer in {total:.1f} s ({firsts}{calls["seconds"]:.1f} s in the model{speed}, {performance} profile).'+split+warn

    # Voice.
    def speech_render(self,data):
        if self.platform!='win32':raise Skip('Windows speech only runs on Windows.')
        from .voice import render_command,render_request
        folder=tempfile.TemporaryDirectory(prefix='nexus-self-test-');self.facts['speech_dir']=folder
        path=Path(folder.name)/'speech.wav'
        exe,args=render_command()
        started=perf_counter()
        done=self.run_process([exe,*args],input=render_request(SPOKEN_PHRASE,path,self.inputs.voice,self.inputs.rate,self.inputs.volume),
                              capture_output=True,timeout=60)
        took=perf_counter()-started
        if done.returncode:
            raise AssertionError('Windows speech failed'+(' (is the voice in Settings > Voice installed?)' if self.inputs.voice else '')+'.')
        with wave.open(str(path),'rb') as audio:
            frames,rate=audio.getnframes(),audio.getframerate();self.facts['speech_pcm']=audio.readframes(frames)
        seconds=frames/rate if rate else 0
        data.update(render_seconds=round(took,2),audio_seconds=round(seconds,2))
        if seconds<0.5:raise AssertionError('Windows speech produced almost no audio.')
        return f'{seconds:.1f} s of speech rendered in {took:.1f} s. Speaker output itself is not checked: use play-test step P04.'

    def speech_roundtrip(self,data):
        pcm=self.facts.get('speech_pcm')
        try:
            if not pcm:raise Skip('Needs the Windows speech render.')
            if not self.inputs.whisper_path:raise Skip('No Whisper model folder selected in Settings > Listening.')
            from .voice import Transcriber
            started=perf_counter()
            text=(self.transcriber or Transcriber()).transcribe(pcm,self.inputs.whisper_path,cpu_threads=2)
            took=perf_counter()-started
            heard={w.strip('.,!?').lower() for w in text.split()}
            expected={w.strip('.').lower() for w in SPOKEN_PHRASE.split()}
            share=len(heard&expected)/len(expected)
            data.update(transcribe_seconds=round(took,2),words_matched=round(share,2))
            if share>=0.8:return f'Whisper heard "{text[:120]}" in {took:.1f} s.'
            raise AssertionError(f'Whisper heard "{text[:120]}" ({share:.0%} of the words).')
        finally:
            folder=self.facts.pop('speech_dir',None)
            if folder is not None:folder.cleanup()

    def render(self,text,path):
        from .voice import render_command,render_request
        exe,args=render_command()
        done=self.run_process([exe,*args],input=render_request(text,path,self.inputs.voice,self.inputs.rate,self.inputs.volume),
                              capture_output=True,timeout=60)
        if done.returncode:raise AssertionError('Windows speech failed.')
        with wave.open(str(path),'rb') as audio:
            if (audio.getframerate(),audio.getnchannels(),audio.getsampwidth())!=(16000,1,2):raise AssertionError('Unexpected audio from Windows speech.')
            return audio.readframes(audio.getnframes())

    def compare_list(self):
        """((sentence, the names in it), ...): the three fixed ones, then questions about saved names, the same every run."""
        out=list(COMPARE_PHRASES)
        try:
            from .voice_sweep_names import extra
            out+=[(sentence,(name,)) for _,_,sentence,name in extra(self.inputs.kb)]
        except Exception:pass                       # an unreadable database is its own check; the fixed three still run
        return out[:COMPARE_SENTENCES]

    def speech_compare(self,data):
        """The same computer-made sentences heard by Whisper on this PC and by each online service with a saved key.

        Gemini and OpenAI get the same audio and expected words. Each stops on its own when it refuses, and what it heard
        until then is still counted, beside Whisper on those same sentences. Paced under Google's limit while Gemini runs.
        """
        if self.inputs.private:raise Skip('Private mode is on: nothing is sent online.')
        from .voice import Transcriber
        from .voice_cloud import google_text,openai_text
        from .voice_sweep import plain
        from .voice_vocabulary import hint_list
        services=[{'id':who,'label':label,'maker':maker,'ask':ask,'key':key,'stopped':'','refused':False,'failures':0,
                   'requests':0,'heard':0,'words':0,'in_words':0,'names':0,'in_names':0,'seconds':0.0,'whisper_names':0}
                  for who,label,maker,ask,key in (('gemini','Gemini','Google',google_text,self.inputs.gemini_key),
                                                  ('openai','OpenAI','OpenAI',openai_text,self.inputs.openai_key)) if key]
        if not services:raise Skip('No Google Gemini or OpenAI key saved in Settings > Voice.')
        if self.platform!='win32':raise Skip('Windows speech only runs on Windows.')
        sentences=self.compare_list();hints=hint_list(self.inputs.hints);whisper_on=bool(self.inputs.whisper_path)
        if whisper_on:self.transcriber=self.transcriber or Transcriber()
        whisper={'words':0,'names':0,'seconds':0.0};rows=[];words=names=done=0;cancelled=False;last=None
        def right(text,sentence,wanted):
            said=_words(text)
            return sum(w in said for w in _words(sentence)),sum(plain(n) in plain(text) for n in wanted)
        with tempfile.TemporaryDirectory(prefix='nexus-self-test-') as folder:
            for number,(sentence,wanted) in enumerate(sentences):
                if self.cancel is not None and self.cancel.is_set():cancelled=True;break
                active=[x for x in services if not x['stopped']]
                if not active:break
                if number%20==0 and self.progress:self.progress(f'Self-test: comparing speech, {number} of {len(sentences)}…')
                path=Path(folder)/'compare.wav';path.unlink(missing_ok=True);pcm=self.render(sentence,path)
                local=None
                if whisper_on:
                    started=perf_counter()
                    local=self.transcriber.transcribe(pcm,self.inputs.whisper_path,cpu_threads=2,vocabulary=self.inputs.hints)
                    local_seconds=perf_counter()-started
                expected=len(_words(sentence));row={'sentence':sentence};missed=answered=False
                for service in active:
                    paced=service['id']=='gemini'
                    if paced:
                        if last is not None:self.wait(max(0.0,60/COMPARE_PER_MINUTE-(self.clock()-last)))
                        last=self.clock()
                    started=perf_counter()
                    try:
                        service['requests']+=1
                        try:text=service['ask'](service['key'],pcm,self.opener,[] if service['refused'] else hints)
                        except urllib.error.HTTPError as error:
                            if error.code!=400 or service['refused'] or not hints:raise
                            if paced:self.wait(60/COMPARE_PER_MINUTE);last=self.clock()
                            service['requests']+=1
                            text=service['ask'](service['key'],pcm,self.opener);service['refused']=True
                        if not isinstance(text,str):raise ValueError('No text came back.')
                    except urllib.error.HTTPError as error:
                        service['stopped']=(f'{service["maker"]} limit reached or no billing (error 429)' if error.code==429
                                            else f'{service["maker"]} refused (error {error.code})');continue
                    except (OSError,http.client.HTTPException,ValueError,KeyError,IndexError,TypeError,AttributeError) as exc:
                        service['failures']+=1                      # one slow or odd answer is not a refusal
                        if service['failures']>=3:service['stopped']=f'no answer three times running ({type(exc).__name__})'
                        continue
                    took=perf_counter()-started;found,named=right(text,sentence,wanted);answered=True
                    service['failures']=0;service['heard']+=1;service['seconds']+=took
                    service['words']+=found;service['in_words']+=expected;service['names']+=named;service['in_names']+=len(wanted)
                    row[service['id']]=text[:200];missed|=found<expected
                    if local is not None:service['whisper_names']+=right(local,sentence,wanted)[1]
                if not answered:continue
                done+=1;words+=expected;names+=len(wanted)
                if local is not None:
                    found,named=right(local,sentence,wanted);whisper['words']+=found;whisper['names']+=named
                    whisper['seconds']+=local_seconds;row['whisper']=local[:200];missed|=found<expected
                if missed:rows.append(row)
        data.update(sentences=done,planned=len(sentences),missed=rows[:200])
        for service in services:
            data[service['id']]={'sentences':service['heard'],'requests':service['requests'],'names_right':service['names'],
                'names_in_sentences':service['in_names'],'words_right':service['words'],'words_in_sentences':service['in_words'],
                'average_seconds':round(service['seconds']/max(service['heard'],1),2),'whisper_names_on_same':service['whisper_names'],
                'names_refused':service['refused'],'stopped':service['stopped']}
        stops=[f'{x["label"]} stopped early: {x["stopped"]}.' for x in services if x['stopped']]
        if cancelled:stops.append('Self-test stopped.')
        if not done:raise AssertionError('Nothing was compared. '+' '.join(stops))
        if whisper_on:
            data['whisper']={'names_right':whisper['names'],'names_in_sentences':names,'words_right':whisper['words'],
                             'words_in_sentences':words,'average_seconds':round(whisper['seconds']/done,2)}
        parts=[f'{done} of {len(sentences)} sentences.',
               f'Whisper: {whisper["names"]}/{names} names, {whisper["words"]*100//max(words,1)}% words, {whisper["seconds"]/done:.1f} s.'
               if whisper_on else 'Whisper: no model folder.']
        worse=[]
        for x in services:
            if not x['heard']:continue
            same=f' (Whisper {x["whisper_names"]})' if whisper_on else ''
            parts.append(f'{x["label"]}: {x["names"]}/{x["in_names"]} names{same}, {x["words"]*100//max(x["in_words"],1)}% words, '
                         f'{x["seconds"]/x["heard"]:.1f} s.')
            if x['refused']:worse.append(f'{x["label"]} refused the name list, so it was asked without.')
            if whisper_on and x['names']<x['whisper_names']:worse.append(f'{x["label"]} caught fewer names.')
        line=' '.join(parts)
        if stops or worse:raise Warn(' '.join([line,*stops,*worse]))
        return line+' Misses are in the report.'

    def wait(self,seconds):
        if self.cancel is not None:self.cancel.wait(seconds)
        else:time.sleep(seconds)

    # Game telemetry.
    def telemetry_port(self,data):
        # The reconnect worker runs even while the game is closed.
        self.facts['game_available']=False
        if self.inputs.telemetry_connected and self.inputs.live_state is not None and self.inputs.live_state.snapshot()[2]:
            self.facts['game_available']=True
            return 'Receiving fresh game telemetry.'
        from .official_telemetry import probe
        if (self.probe or probe)():
            self.facts['game_available']=True
            return 'The game is listening on 127.0.0.1:2942. Connect under Operations with the passphrase.'
        raise Skip('Nothing is listening on 127.0.0.1:2942. Start Star Citizen with Game Telemetry = Yes to check this.')

    def telemetry_stream(self,data):
        if self.facts.get('game_available') is False:raise Skip('Game telemetry unavailable. Start the game and retry.')
        state=self.inputs.live_state
        if not self.inputs.telemetry_connected or state is None:raise Skip('Not connected. Connect game telemetry under Operations first.')
        deadline=perf_counter()+self.stream_wait
        while True:
            status,values,fresh=state.snapshot()
            if fresh or perf_counter()>=deadline:break
            time.sleep(.2)
        data['fields']=len(values)
        if not fresh:raise AssertionError(f'Connected, but no fresh frames in {self.stream_wait:g} s (status: {str(status)[:120]}). Are you loaded into the game?')
        ship=values.get('ship_class')
        return f'Fresh frames with {len(values)} fields'+(f', ship {ship}.' if isinstance(ship,str) and ship else ' (no ship: sit in a pilot seat to see ship fields).')

    def game_actions(self,data):
        if self.facts.get('game_available') is False:raise Skip('Game telemetry unavailable. Start the game and retry.')
        if not self.inputs.passphrase:raise Skip('Needs a telemetry connection, so the passphrase is in memory.')
        from .game_actions import allowed_actions,catalog_report
        from .official_telemetry import list_actions
        self.catalog=(self.list_actions or list_actions)(self.inputs.passphrase)
        allowed=allowed_actions(self.catalog)
        names={a.name for a in allowed}
        data.update(listed=len(self.catalog),allowed=len(allowed),refused_ids=sorted({a.name for a in self.catalog}-names)[:120],
                    allowed_ids=sorted(names)[:200],report=catalog_report(self.catalog))
        if not self.catalog:raise AssertionError('The game listed no actions. Set Game Telemetry Actions = Yes in the game options.')
        return f'The game lists {len(self.catalog)} actions; Nexus allows {len(allowed)}, and those that can\'t be undone always wait for your confirmation.'

    # Safety rules that need no game.
    def action_confirmation(self,data):
        from .game_actions import Gate,parse
        from .official_telemetry import Action
        catalog=(Action('v_attack1','combat',False),Action('v_target_cycle_hostile_fwd','targeting',False),Action('v_toggle_landing_system','general',False))
        proposed=[name for name in ('v_attack1','v_target_cycle_hostile_fwd','v_toggle_landing_system')
                  if (parse('/action '+name,catalog,{}) or ('',))[0]=='propose']
        data['proposed']=proposed
        if len(proposed)!=3:raise AssertionError('A listed action was not offered for confirmation.')
        if (parse('/action Bad-Id',catalog,{}) or ('',))[0]!='refuse':raise AssertionError('A malformed action id was not refused: tell the developer straight away.')
        from .game_actions import CONFIRM_MODES,needs_confirmation
        if not all(needs_confirmation(n,m) for n in ('v_self_destruct','v_eject','v_emergency_exit','v_jettison_volatile_cargo') for m in CONFIRM_MODES):raise AssertionError('An action that can\'t be undone would run without asking: tell the developer straight away.')
        clock=[0.0];gate=Gate(clock=lambda:clock[0]);gate.propose(catalog[0]);clock[0]=16.0
        try:gate.confirm();raise AssertionError('An expired proposal was confirmed: tell the developer straight away.')
        except TimeoutError:pass
        try:gate.confirm();raise AssertionError('A confirmation was reused: tell the developer straight away.')
        except LookupError:pass
        return 'Requested ids become proposals first; self-destruct, eject and jettison always wait for you; an expired or reused confirmation sends nothing, and malformed ids are refused.'

    def report_redaction(self,data):
        from . import bug_report
        secret=self.inputs.passphrase or 'SelfTestPassphrase-7f3a9c'
        report=bug_report.build(description=f'passphrase {secret} at C:\\Users\\someone\\Game.log',live_status=f'Bearer {secret}',
                                passphrase=secret,settings={'telemetry_passphrase':secret})
        body=bug_report.render(report,secret)
        if secret in body or 'someone' in body:raise AssertionError('A bug report kept the passphrase or a file path.')
        return 'A bug report built with the passphrase, a bearer header and a file path leaves all three out.'


def run(inputs,**kwargs):
    return Runner(inputs,**kwargs).run()


def counts(results):
    tally={s:0 for s in STATUSES}
    for r in results:tally[r.status]+=1
    return tally


def summary(results,filled=()):
    tally=counts(results);total=sum(r.seconds for r in results)
    head=f"Self-test: {tally['pass']} pass, {tally['warn']} warn, {tally['fail']} fail, {tally['skip']} skipped in {total:.1f} s."
    lines=[head,*[r.line() for r in results]]
    if filled:lines.append('Play-test steps filled in: '+', '.join(filled)+'.')
    return '\n'.join(lines)


def fill_playtest(path,results):
    """Record pass/fail for steps a check settles. Steps the player recorded by hand are never touched."""
    from . import playtest
    current=playtest.load(path);filled=[]
    for result in results:
        step=PLAYTEST.get(result.id)
        if step is None or result.status not in ('pass','fail'):continue
        previous=current.get(step)
        if previous and not previous.get('note','').startswith(AUTO_PREFIX):continue
        current=playtest.record(path,step,result.status,AUTO_PREFIX+result.detail);filled.append(step)
    return filled


def _clean(value,secrets,depth=0):
    from .bug_report import scrub
    if depth>6:return None   # results -> result -> data -> list -> item sits at depth 5
    if isinstance(value,str):return scrub(value,secrets,2000)
    if isinstance(value,bool) or value is None or isinstance(value,int):return value
    if isinstance(value,float):return round(value,4) if math.isfinite(value) else None
    if isinstance(value,(list,tuple)):return [_clean(v,secrets,depth+1) for v in list(value)[:200]]
    if isinstance(value,dict):return {scrub(str(k),secrets,80):_clean(v,secrets,depth+1) for k,v in list(value.items())[:200]}
    return None


SESSION_KEYS=('copilot_mode','speak_replies','speak_alerts','wake_listening','whisper_selected','performance','workload','ai_own_gpu')
SESSION_WORDS=('light','balanced','quality','deep','offline','manual','gameplay','desktop')


def session_summary(session):
    """What is on right now, which can differ from saved settings (co-pilot mode turns voice on for the session)."""
    out={}
    for key in SESSION_KEYS:
        value=(session or {}).get(key)
        if isinstance(value,bool) or (isinstance(value,str) and value in SESSION_WORDS):out[key]=value
    return out


def report(results,inputs,filled=()):
    """The report as a dict, scrubbed with the Report bug rules."""
    from .bug_report import known_secrets,settings_summary
    from .release import VERSION,diagnostic_report
    secrets=known_secrets(inputs.passphrase)
    try:environment=diagnostic_report(inputs.kb)
    except Exception as exc:environment={'error':type(exc).__name__}
    body={'kind':'nexus-self-test','format':1,'app_version':VERSION,'created_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),
          'counts':counts(results),'total_seconds':round(sum(r.seconds for r in results),2),
          'results':[{'id':r.id,'title':r.title,'status':r.status,'seconds':r.seconds,'detail':r.detail,'data':r.data} for r in results],
          'playtest_filled':list(filled),'environment':environment,'settings':settings_summary(inputs.settings),'session':session_summary(inputs.session),
          'privacy':'Passphrase, tokens, file paths, emails and the OS user name are removed. No chat history, Game.log lines or audio.'}
    return _clean(body,secrets)


def render(body,passphrase=None):
    from .bug_report import known_secrets
    text=json.dumps(body,indent=2,ensure_ascii=False)
    if len(text.encode('utf-8'))>REPORT_LIMIT:raise ValueError('Self-test report is too large.')
    for secret in known_secrets(passphrase):
        if secret in text or json.dumps(secret)[1:-1] in text:raise ValueError('Self-test report still contained a secret; nothing was saved.')
    return text


def default_name():
    return time.strftime('Nexus-self-test-%Y%m%d-%H%M%S.json',time.localtime())
