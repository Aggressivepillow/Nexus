"""Guided local AI setup: check Ollama and the selected model, optionally pull it, then test one short reply.

Read-only checks talk only to the local Ollama server on loopback. A model download happens only through
pull(), which the desktop calls after an explicit confirmation; Ollama itself fetches the model.
"""
import json
import urllib.error
import urllib.request
from dataclasses import dataclass,field
from time import perf_counter
from .core import LOAD_OPTIONS,NoRedirect,strict_small_json,validate_local_model

BASE='http://127.0.0.1:11434'
DEFAULT_MODEL='qwen2.5:3b'
EMBED_MODEL='nomic-embed-text'
MAX_BYTES=2*1024*1024
PULL_LINES=200000


def opener():
    return urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())


def _json(path,*,body=None,timeout=5,open_url=None):
    data=None if body is None else json.dumps(body).encode()
    request=urllib.request.Request(BASE+path,data=data,headers={'Content-Type':'application/json'} if data else {})
    with (open_url or opener().open)(request,timeout=timeout) as response:raw=response.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:raise ValueError('Ollama response too large')
    payload=strict_small_json(raw.decode('utf-8'))
    if not isinstance(payload,dict):raise ValueError('Unexpected Ollama response')
    return payload


def installed_name(model,names):
    """Return the installed name for model, accepting Ollama's implicit :latest tag."""
    for candidate in (model,model+':latest'):
        if candidate in names:return candidate
    return None


def dedicated_steps(model):
    """Guidance when the AI has its own GPU. Nexus can't see which GPU Ollama picked, so these stay to-dos."""
    steps=[(False,'Pin Ollama to the AI GPU: on AMD with Vulkan set the Windows user variable GGML_VK_VISIBLE_DEVICES to that '
            'GPU\'s number from Ollama\'s server log (NVIDIA: CUDA_VISIBLE_DEVICES), then quit and restart Ollama from the tray. '
            'Otherwise Ollama may split the model across both GPUs, including the game\'s.'),
           (False,'Check it: ask one question, then run  ollama ps  in a terminal. PROCESSOR should say 100% GPU. If it shows a CPU share, '
            'the model plus context is too big for the card: use the Balanced profile (8K) rather than Quality (12K), or a smaller model.')]
    if model in ('qwen2.5:3b','qwen2.5:3b-instruct'):
        steps.append((False,'A 12 GB AI GPU can run a bigger model: qwen2.5:7b with the Balanced profile (8K context) has room to spare, '
                      'and qwen2.5:14b with Balanced fits but is close to 12 GB. Pick one in Settings > Local AI, then Set up local AI again to download it.'))
    return steps


@dataclass
class Check:
    model:str
    running:bool=False
    version:str=''
    installed:tuple=()
    model_installed:bool=False
    thinking:bool|None=None
    embed_installed:bool=False
    error:str=''
    steps:list=field(default_factory=list)

    @property
    def ready(self):return self.running and self.model_installed and not self.error

    def report(self):
        lines=[f'Local AI setup for {self.model}']
        for done,text in self.steps:lines.append(('[done] ' if done else '[todo] ')+text)
        lines.append('Ready: the chat co-pilot can use the local model.' if self.ready else
                     'Not ready yet. Advisors, slash commands and offline search still work without a model.')
        return '\n'.join(lines)


def check(model,*,dedicated=False,open_url=None):
    """Inspect the local Ollama server. Never downloads anything."""
    result=Check(model)
    try:validate_local_model(model)
    except ValueError as exc:
        result.error=str(exc);result.steps.append((False,str(exc)+' Pick a local model name in Settings.'));return result
    try:
        version=_json('/api/version',open_url=open_url).get('version')
        result.version=version if isinstance(version,str) and len(version)<=40 else ''
        tags=_json('/api/tags',open_url=open_url).get('models')
        if not isinstance(tags,list) or len(tags)>512:raise ValueError('Invalid model list')
        result.running=True
        result.installed=tuple(sorted({m['name'] for m in tags if isinstance(m,dict) and isinstance(m.get('name'),str) and len(m['name'])<=128}))
    except (OSError,ValueError,TypeError) as exc:
        refused=isinstance(exc,urllib.error.URLError) and isinstance(getattr(exc,'reason',None),ConnectionRefusedError)
        result.steps.append((False,'Install Ollama from ollama.com and start it (it runs in the system tray). '
                             +('Nothing is listening on 127.0.0.1:11434.' if refused else f'Ollama did not answer ({type(exc).__name__}).')))
        return result
    result.steps.append((True,'Ollama is running'+(f' (version {result.version}).' if result.version else '.')))
    name=installed_name(model,result.installed)
    result.model_installed=name is not None
    result.embed_installed=installed_name(EMBED_MODEL,result.installed) is not None
    if not name:
        result.steps.append((False,f'Download the model: press "Download model" here, or run  ollama pull {model}'
                             +(' (about 2 GB).' if model==DEFAULT_MODEL else '.')))
        return result
    result.steps.append((True,f'{model} is installed.'))
    try:
        caps=_json('/api/show',body={'model':name},open_url=open_url).get('capabilities')
        if isinstance(caps,list):result.thinking='thinking' in caps
    except (OSError,ValueError,TypeError):pass
    if result.thinking:
        result.steps.append((True,f'{model} is a reasoning model. Nexus asks it not to think so replies fit the budget; '
                             'if answers come back empty, switch to qwen2.5:3b or a larger performance profile.'))
    result.steps.append((result.embed_installed,'Optional: semantic search uses nomic-embed-text'+
                         (' (installed).' if result.embed_installed else ' (ollama pull nomic-embed-text). Not required.')))
    result.steps.append((True,'In Ollama settings, keep cloud models turned off. Nexus refuses cloud model names.'))
    if dedicated:result.steps.extend(dedicated_steps(model))
    return result


def pull(model,cancel,progress=None,*,open_url=None):
    """Ask the local Ollama server to download one model. Call only after the user confirms."""
    validate_local_model(model)
    body=json.dumps({'model':model,'stream':True}).encode()
    request=urllib.request.Request(BASE+'/api/pull',data=body,headers={'Content-Type':'application/json'})
    last='';lines=0
    with (open_url or opener().open)(request,timeout=60) as response:
        while True:
            if cancel.is_set():return 'Download stopped. Run Set up local AI again to resume; Ollama keeps finished parts.'
            raw=response.readline(64*1024+1)
            if not raw:break
            lines+=1
            if len(raw)>64*1024 or lines>PULL_LINES:raise ValueError('Unexpected download progress stream')
            row=strict_small_json(raw.decode('utf-8'))
            if not isinstance(row,dict):raise ValueError('Unexpected download progress record')
            if row.get('error'):raise ValueError('Ollama could not download the model: '+str(row['error'])[:200])
            status=row.get('status') if isinstance(row.get('status'),str) else ''
            total,done=row.get('total'),row.get('completed')
            if progress and type(total) is int and type(done) is int and total>0:
                progress(f'{status[:60]} {min(100,done*100//total)}% of {total/1024**3:.1f} GB')
            elif progress and status and status!=last:progress(status[:80])
            last=status or last
            if status=='success':return f'{model} downloaded.'
    raise ValueError('Download ended before Ollama reported success')


def test_reply(model,*,open_url=None):
    """One tiny chat request to prove the model answers. Returns (ok, message)."""
    validate_local_model(model)
    started=perf_counter()
    try:
        payload=_json('/api/chat',body={'model':model,'stream':False,'think':False,'keep_alive':'0',
                                        'options':{**LOAD_OPTIONS,'num_ctx':1024,'num_predict':16,'temperature':0},
                                        'messages':[{'role':'user','content':'Reply with exactly one word: ready'}]},
                      timeout=180,open_url=open_url)
    except (OSError,ValueError,TypeError) as exc:return False,f'Test reply failed ({type(exc).__name__}).'
    message=payload.get('message')
    content=message.get('content') if isinstance(message,dict) else None
    seconds=perf_counter()-started
    if not isinstance(content,str) or not content.strip():return False,'The model answered with no text.'
    return True,f'Test reply received in {seconds:.1f} s (includes loading the model). The chat co-pilot is ready.'
