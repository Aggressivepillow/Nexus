"""Optional online voices, each off until the player pastes their own key (owner request 2026-12-26, as in Wingman AI).

ElevenLabs can speak for the ship computer, and OpenAI or Google Gemini can turn what was said to Nexus into text. All three are
billed or limited by the provider on the player's own account. Keys are stored encrypted for this Windows user only and are sent
only to their own service: fixed addresses, no redirects, size caps, nothing logged. Nothing is sent in private mode (the callers
check). The Windows side of these has not been tried against the real services. No Qt here.
"""
import base64
import http.client
import io
import json
import os
import re
import urllib.error
import urllib.request
import uuid
import wave
from pathlib import Path

from . import passphrase_store,safe_store
from .voice_vocabulary import hint_list

SERVICES={'elevenlabs':'ElevenLabs','openai':'OpenAI','google':'Google Gemini'}
HEARING=('pc','openai','google')
ELEVEN='eleven:'
ELEVEN_ID=re.compile(r'[A-Za-z0-9]{8,40}')
KEY=re.compile(r'[\x21-\x7e]{10,300}')
FILE='voice_services.json'
FORMAT='nexus-voice-services-v1'
RATE=16000                      # what the microphone records
SPEECH_RATE=24000               # what the voice player wants
MAX_AUDIO=12*1024*1024
MAX_TEXT=600
ELEVEN_HOST='https://api.elevenlabs.io'
OPENAI_HOST='https://api.openai.com'
GOOGLE_HOST='https://generativelanguage.googleapis.com'
OPENAI_HEARING='gpt-transcribe'
GOOGLE_HEARING='gemini-transcribe-1'
PICTURE_MODEL='gpt-image-2.5-flare'


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None


def _open(request,timeout):
    return urllib.request.build_opener(_Stay).open(request,timeout=timeout)


def _read(request,*,timeout,limit,opener=None):
    with (opener or _open)(request,timeout) as response:data=response.read(limit+1)
    if len(data)>limit:raise ValueError('The answer was too large.')
    return data


def _json(raw):
    value=json.loads(raw)
    if not isinstance(value,dict):raise ValueError('Unexpected answer.')
    return value


# Keys and choices ---------------------------------------------------------------------------------------------------
def _key_path(data,service):
    if service not in SERVICES:raise ValueError('Unknown service.')
    return Path(data)/f'{service}-key.dpapi'


def save_key(data,service,key):
    key=key.strip() if isinstance(key,str) else ''
    if not KEY.fullmatch(key):raise ValueError('That does not look like an API key.')
    path=_key_path(data,service);protected=passphrase_store.protect(key.encode('ascii'))
    path.parent.mkdir(parents=True,exist_ok=True);part=path.with_name(path.name+'.partial')
    try:
        part.write_bytes(protected);os.replace(part,path)
    finally:part.unlink(missing_ok=True)


def key(data,service):
    """The saved key, or '' when there is none or it can't be read."""
    path=_key_path(data,service)
    try:
        if not path.is_file() or path.stat().st_size>8192:return ''
        value=passphrase_store.unprotect(path.read_bytes()).decode('ascii')
    except (OSError,UnicodeDecodeError):return ''
    return value if KEY.fullmatch(value) else ''


def forget(data):
    for service in SERVICES:_key_path(data,service).unlink(missing_ok=True)
    (Path(data)/FILE).unlink(missing_ok=True)


def choices(data):
    """{'hearing': 'pc'|'openai'|'google', 'voices': {ElevenLabs voice id: name}}."""
    try:saved=safe_store.read(Path(data)/FILE,limit=64*1024)
    except OSError:saved={}
    if saved.get('format')!=FORMAT:saved={}
    hearing=saved.get('hearing') if saved.get('hearing') in HEARING else 'pc'
    voices=saved.get('voices') if isinstance(saved.get('voices'),dict) else {}
    voices={i:n[:60] for i,n in voices.items() if ELEVEN_ID.fullmatch(str(i)) and isinstance(n,str) and n.strip()}
    return {'hearing':hearing,'voices':voices}


def choose(data,**changes):
    now={**choices(data),**changes}
    safe_store.write(Path(data)/FILE,json.dumps({'format':FORMAT,**now},ensure_ascii=False),format=FORMAT,limit=64*1024)


# ElevenLabs ---------------------------------------------------------------------------------------------------------
def eleven_voices(api_key,opener=None):
    """{voice id: name} on the player's account."""
    request=urllib.request.Request(ELEVEN_HOST+'/v1/voices',headers={'xi-api-key':api_key})
    rows=_json(_read(request,timeout=15,limit=4*1024*1024,opener=opener)).get('voices')
    if not isinstance(rows,list):raise ValueError('Unexpected answer.')
    found={}
    for row in rows[:100]:
        if isinstance(row,dict) and ELEVEN_ID.fullmatch(str(row.get('voice_id'))) and isinstance(row.get('name'),str):
            found[row['voice_id']]=' '.join(row['name'].split())[:60]
    return found


def eleven_speech(api_key,voice,text,opener=None):
    """16-bit mono sound at SPEECH_RATE."""
    if not ELEVEN_ID.fullmatch(voice):raise ValueError('Unknown voice.')
    request=urllib.request.Request(f'{ELEVEN_HOST}/v1/text-to-speech/{voice}?output_format=pcm_24000',
        data=json.dumps({'text':text[:MAX_TEXT],'model_id':'eleven_flash_v2_5'}).encode(),
        headers={'xi-api-key':api_key,'Content-Type':'application/json'})
    pcm=_read(request,timeout=15,limit=MAX_AUDIO,opener=opener)
    if len(pcm)<2:raise ValueError('No speech came back.')
    return pcm[:len(pcm)//2*2]


class Voices:
    """The voice player's "own voice" engine: the player's recorded voices, or an ElevenLabs one for ids starting "eleven:"."""
    def __init__(self,data,local,opener=None):self.data=data;self.local_factory=local;self.local=None;self.opener=opener
    def _local(self):
        if self.local is None:self.local=self.local_factory()
        return self.local
    def warm(self,chosen):
        if not chosen.startswith(ELEVEN):self._local().warm(chosen)
    def stream(self,chosen,text):
        if not chosen.startswith(ELEVEN):
            yield from self._local().stream(chosen,text);return
        import numpy as np
        api_key=key(self.data,'elevenlabs')
        if not api_key:raise ValueError('No ElevenLabs key is saved.')
        pcm=eleven_speech(api_key,chosen[len(ELEVEN):],text,self.opener)
        yield np.frombuffer(pcm,dtype='<i2').astype(np.float32)/32768


# Hearing ------------------------------------------------------------------------------------------------------------
def _wav(pcm):
    out=io.BytesIO()
    with wave.open(out,'wb') as f:f.setnchannels(1);f.setsampwidth(2);f.setframerate(RATE);f.writeframes(pcm)
    return out.getvalue()


def openai_text(api_key,pcm,opener=None,hints=()):
    mark=uuid.uuid4().hex
    body=(f'--{mark}\r\nContent-Disposition: form-data; name="model"\r\n\r\n{OPENAI_HEARING}\r\n'
          +''.join(f'--{mark}\r\nContent-Disposition: form-data; name="keywords[]"\r\n\r\n{word}\r\n' for word in hints)+
          f'--{mark}\r\nContent-Disposition: form-data; name="file"; filename="speech.wav"\r\nContent-Type: audio/wav\r\n\r\n').encode()
    body+=_wav(pcm)+f'\r\n--{mark}--\r\n'.encode()
    request=urllib.request.Request(OPENAI_HOST+'/v1/audio/transcriptions',data=body,
        headers={'Authorization':'Bearer '+api_key,'Content-Type':'multipart/form-data; boundary='+mark})
    return _json(_read(request,timeout=10,limit=256*1024,opener=opener)).get('text')


def google_text(api_key,pcm,opener=None,hints=()):
    body={'contents':[{'parts':[{'inline_data':{'mime_type':'audio/wav','data':base64.b64encode(_wav(pcm)).decode('ascii')}}]}]}
    if hints:body['generationConfig']={'audioTranscriptionConfig':{'customVocabulary':list(hints)}}
    request=urllib.request.Request(f'{GOOGLE_HOST}/v1beta/models/{GOOGLE_HEARING}:generateContent',data=json.dumps(body).encode(),
        headers={'x-goog-api-key':api_key,'Content-Type':'application/json'})
    answer=_json(_read(request,timeout=10,limit=256*1024,opener=opener))
    parts=answer['candidates'][0]['content']['parts']
    return ' '.join(p['text'] for p in parts if isinstance(p,dict) and isinstance(p.get('text'),str))


def heard_better(data,value,pcm,*,held,names,hints=(),opener=None):
    """value: the PC's own recognition ({"text", "warnings"} as JSON). The same with the chosen service's words, or value itself.

    Sent only when the player held the talk button, or the PC already heard Nexus or a crew member's name, so an open microphone
    does not put the room's talk online. The PC's doubts are kept: an online result never makes uncertain speech certain.
    hints: the same words this PC's recognizer is told to expect (game names and the player's own), sent with the recording.
    A service that refuses them is asked once more without. Any other failure leaves the PC's words.
    """
    service=choices(data)['hearing']
    if service=='pc' or not pcm or len(pcm)<RATE:return value
    try:
        heard=json.loads(value);words=heard['text']
        if not words.strip():return value
        if not held and not any(re.search(rf'\b{re.escape(n)}\b',words,re.I) for n in names if n):return value
        api_key=key(data,service)
        if not api_key:return value
        ask=openai_text if service=='openai' else google_text;hints=hint_list(hints)
        try:better=ask(api_key,pcm,opener,hints)
        except urllib.error.HTTPError as error:
            if error.code!=400 or not hints:raise
            better=ask(api_key,pcm,opener)
        if not isinstance(better,str):return value
        better=' '.join(better.split())[:4000]
        if not better:return value
        return json.dumps({'text':better,'warnings':heard['warnings']},ensure_ascii=True)
    except (OSError,http.client.HTTPException,ValueError,KeyError,IndexError,TypeError,AttributeError):return value   # a dropped line too


# Pictures -----------------------------------------------------------------------------------------------------------
def draw_face(api_key,description,opener=None):
    """PNG bytes of a drawn portrait, billed to the player's OpenAI account."""
    description=' '.join(str(description).split())[:400]
    if not description:raise ValueError('Describe them first.')
    body={'model':PICTURE_MODEL,'size':'1024x1024','n':1,
          'prompt':'A head and shoulders portrait, drawn, centred, plain dark background, no text, of an original science fiction crew member: '+description}
    request=urllib.request.Request(OPENAI_HOST+'/v1/images/generations',data=json.dumps(body).encode(),
        headers={'Authorization':'Bearer '+api_key,'Content-Type':'application/json'})
    answer=_json(_read(request,timeout=120,limit=MAX_AUDIO,opener=opener))
    picture=base64.b64decode(answer['data'][0]['b64_json'],validate=True)
    if not picture.startswith(b'\x89PNG'):raise ValueError('No picture came back.')
    return picture
