"""Local-only audio. No microphone is opened until an explicit request."""
import base64
import json
import os
import sys
import threading
import wave
import io
from pathlib import Path

RATE = 16000
# One second try at most, and one guess in it. faster-whisper's own default is up to five more tries of five guesses each on
# unclear speech, which made a reply about 2 s slower now and then (measured 2026-12-23: 0.6 s against 2.4 s).
TRIES = {'temperature':(0.0,0.4),'best_of':1}
MAX_SECONDS = 30
MAX_BYTES = RATE * 2 * MAX_SECONDS


def whisper_model_class():
    """Import faster_whisper.WhisperModel. The Windows build leaves out PyAV (``av``): faster-whisper only needs it to
    decode audio files, Nexus always passes raw samples, and its FFmpeg build bundles GPL encoders (x264/x265). When
    ``av`` is absent, a stub stands in so the import works; any attempt to decode a file fails with a clear error."""
    import importlib.util
    if 'av' not in sys.modules and importlib.util.find_spec('av') is None:
        import types
        stub=types.ModuleType('av');stub.__doc__='Stub: PyAV is not bundled with Nexus.'
        def missing(name):
            if name.startswith('__'):raise AttributeError(name)
            raise RuntimeError('Audio file decoding is not included in Nexus; pass raw samples.')
        stub.__getattr__=missing;sys.modules['av']=stub
    from faster_whisper import WhisperModel
    return WhisperModel

OPENING=threading.RLock()   # held while a stream opens and while the device list is read again
OPEN=set()                  # ids of the open sound streams


def options(sd,device,kind):
    """Extra stream settings for a device. Windows' own sound system (WASAPI) refuses every rate but the device's unless it may convert."""
    if device is None:return {}
    try:
        host=sd.query_hostapis(sd.query_devices(device,kind)['hostapi'])['name']
        return {'extra_settings':sd.WasapiSettings(auto_convert=True)} if isinstance(host,str) and 'WASAPI' in host else {}
    except Exception:return {}      # opening the stream says what is wrong


def opened(make,**settings):
    """Open and start a stream made by make(**settings); closed again when it won't start."""
    with OPENING:
        stream=make(**settings)
        try:stream.start()
        except Exception:
            stream.close();raise
        OPEN.add(id(stream))
    return stream


def closed(stream):
    """Stop and close a stream from opened()."""
    try:
        try:stream.stop()
        finally:stream.close()
    finally:OPEN.discard(id(stream))


def rescan():
    """Read the sound devices again: PortAudio lists them once, so something plugged in later stays unknown. It closes every
    stream, so this does nothing and returns False while one is open."""
    import sounddevice as sd
    with OPENING:
        if OPEN:return False
        sd._terminate();sd._initialize()
    return True


class Recorder:
    def __init__(self):
        self.stream = None
        self.audio = bytearray()
        self.overflow = False
        self.endpointer = None   # optional voice_endpoint.Endpointer for hands-free capture
    def start(self, device=None):
        import sounddevice as sd
        if self.stream is not None:
            raise RuntimeError('Recording already active')
        self.audio.clear(); self.overflow = False
        def callback(data, frames, timing, status):
            if status.input_overflow:
                self.overflow = True
            remaining = MAX_BYTES - len(self.audio)
            if remaining > 0:
                self.audio.extend(bytes(data)[:remaining])
            endpointer = self.endpointer
            if endpointer is not None:
                endpointer.feed(bytes(data))
        try: self.stream = opened(sd.RawInputStream, samplerate=RATE, channels=1, dtype='int16', device=device, callback=callback, **options(sd,device,'input'))
        except Exception:
            self.audio.clear(); raise
    def stop(self):
        try:
            if self.stream is not None:
                stream, self.stream = self.stream, None
                closed(stream)
            if self.overflow: raise RuntimeError('Microphone overflow; try again')
            return bytes(self.audio)
        finally:
            self.audio.clear(); self.overflow = False; self.endpointer = None

def devices():
    import sounddevice as sd
    return [(i, str(d['name'])) for i,d in enumerate(sd.query_devices()) if d['max_input_channels'] > 0]

def wav_bytes(pcm):
    if not isinstance(pcm, bytes) or len(pcm) % 2 or len(pcm) > MAX_BYTES:
        raise ValueError('Invalid audio buffer')
    out = io.BytesIO()
    with wave.open(out, 'wb') as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(RATE); f.writeframes(pcm)
    return out.getvalue()

def model_audio(pcm):
    """16 kHz mono int16 PCM as the float32 array faster-whisper takes directly.

    Passing WAV bytes makes faster-whisper decode them with PyAV, and faster-whisper 1.2.1 calls
    av.open(..., metadata_errors=...), which PyAV 19 rejects with a TypeError. An array skips PyAV entirely.
    numpy always comes with faster-whisper; the WAV fallback only serves environments without it."""
    data=wav_bytes(pcm)   # validates length and size
    try:import numpy as np
    except ImportError:return io.BytesIO(data)
    return np.frombuffer(pcm,dtype='<i2').astype(np.float32)/32768.0

class Transcriber:
    def __init__(self):
        self.model = None; self.path = None; self.threads = None; self.lock = threading.RLock()   # the stop listener shares it
        self.last_warnings=('no recognition diagnostics',)
    def transcribe(self, pcm, model_path, *, cpu_threads=2, vocabulary=()):
        with self.lock:return self._transcribe(pcm, model_path, cpu_threads=cpu_threads, vocabulary=vocabulary)
    def _transcribe(self, pcm, model_path, *, cpu_threads=2, vocabulary=()):
        self.last_warnings=('no recognition diagnostics',)
        if type(cpu_threads) is not int or not 1<=cpu_threads<=4:raise ValueError('Voice thread limit must be 1–4.')
        if len(pcm) < RATE: return ''  # less than half a second
        self._load(model_path, cpu_threads)
        from .voice_vocabulary import hint_text
        hints=hint_text(vocabulary)
        options={'hotwords':hints} if hints else {}
        segments, _ = self.model.transcribe(model_audio(pcm), beam_size=1, language='en', condition_on_previous_text=False, vad_filter=True, **TRIES, **options)
        # Bound text while consuming the generator, even for malformed model output.
        from .voice_review import segment_warnings
        parts=[];remaining=4000;warnings=set()
        for i, segment in enumerate(segments):
            if i>=1024 or remaining<=0:
                warnings.add('transcription output limit reached');break
            raw=segment.text.strip();text=raw[:remaining]
            if len(raw)>remaining:warnings.add('transcription output limit reached')
            if text:
                warnings.update(segment_warnings(segment));parts.append(text);remaining-=len(text)+1
        if not parts:warnings.add('no speech recognized')
        self.last_warnings=tuple(sorted(warnings))
        return ' '.join(parts)[:4000]

    def _load(self, model_path, cpu_threads):
        path = Path(model_path).expanduser().resolve()
        # Upstream may fetch a tokenizer if absent. Refuse incomplete local bundles (preprocessor config is optional).
        from .setup import WHISPER_FILES
        for name in WHISPER_FILES:
            if not (path / name).is_file():
                raise ValueError('Select a complete local faster-whisper model directory (model.bin, config.json and tokenizer.json).')
        if self.path != path or self.model is None or self.threads!=cpu_threads:
            WhisperModel = whisper_model_class()
            model = WhisperModel(str(path), device='cpu', compute_type='int8', local_files_only=True, cpu_threads=cpu_threads)
            self.model, self.path, self.threads = model, path, cpu_threads
    def warm(self, model_path, *, cpu_threads=2):
        """Load the model and its speech filter before the first command, on a worker thread."""
        with self.lock:self._transcribe(bytes(RATE*2), model_path, cpu_threads=cpu_threads)

    def transcribe_review(self,pcm,model_path,*,cpu_threads=2,vocabulary=()):
        with self.lock:
            text=self.transcribe(pcm,model_path,cpu_threads=cpu_threads,vocabulary=vocabulary)
            return json.dumps({'text':text,'warnings':list(self.last_warnings)},ensure_ascii=True)

# Static script, never concatenate user/model content into PowerShell code.
SPEAK_SCRIPT = r'''
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$raw = [Console]::In.ReadToEnd()
$p = ConvertFrom-Json -InputObject $raw
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
  if ($p.voice) { $s.SelectVoice([string]$p.voice) }
  $s.Rate = [int]$p.rate
  $s.Volume = [int]$p.volume
  $s.SetOutputToDefaultAudioDevice()
  $s.Speak([string]$p.text)
} finally { $s.Dispose() }
'''

def speech_request(text, voice='', rate=0, volume=80):
    if not -10 <= rate <= 10 or not 0 <= volume <= 100: raise ValueError('Invalid speech settings')
    # JSON escaped to ASCII, so Windows PowerShell stdin encoding is immaterial.
    return json.dumps({'text':str(text)[:4000],'voice':str(voice)[:200],'rate':rate,'volume':volume}, ensure_ascii=True).encode('ascii')

def speech_command():
    if sys.platform != 'win32': raise RuntimeError('Windows speech engine unavailable on this platform')
    root=Path(os.environ.get('SystemRoot',r'C:\Windows'))
    exe=root/'System32'/'WindowsPowerShell'/'v1.0'/'powershell.exe'
    encoded=base64.b64encode(SPEAK_SCRIPT.encode('utf-16-le')).decode('ascii')
    return str(exe), ['-NoLogo','-NoProfile','-NonInteractive','-EncodedCommand',encoded]

# Self-test variant: the same static script, writing 16 kHz mono 16-bit PCM to the WAV path given as JSON data.
RENDER_SCRIPT = SPEAK_SCRIPT.replace('$s.SetOutputToDefaultAudioDevice()',
    "$f = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo -ArgumentList 16000,([System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen),([System.Speech.AudioFormat.AudioChannel]::Mono)\n"
    "  $s.SetOutputToWaveFile([string]$p.output, $f)")

def render_request(text, output, voice='', rate=0, volume=80):
    data=json.loads(speech_request(text,voice,rate,volume))
    output=Path(output)
    if output.suffix.lower()!='.wav' or output.exists():raise ValueError('Expected a new WAV path')
    data['output']=str(output)
    return json.dumps(data,ensure_ascii=True).encode('ascii')

def render_command():
    exe,args=speech_command()
    return exe,args[:-1]+[base64.b64encode(RENDER_SCRIPT.encode('utf-16-le')).decode('ascii')]

# Optional one-shot local wake phrase via Windows desktop speech recognition.
WAKE_SCRIPT = r'''
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$p = ConvertFrom-Json -InputObject ([Console]::In.ReadToEnd())
$r = New-Object System.Speech.Recognition.SpeechRecognitionEngine
try {
  $g = New-Object System.Speech.Recognition.GrammarBuilder
  $g.Culture = $r.RecognizerInfo.Culture
  $g.Append([string]$p.phrase)
  $r.LoadGrammar((New-Object System.Speech.Recognition.Grammar -ArgumentList $g))
  $r.SetInputToDefaultAudioDevice()
  $end = [DateTime]::UtcNow.AddSeconds(60)
  while ([DateTime]::UtcNow -lt $end) {
    $hit = $r.Recognize([TimeSpan]::FromSeconds(5))
    if ($hit -and $hit.Confidence -ge 0.80 -and $hit.Text -ieq $p.phrase) {
      [Console]::WriteLine('WAKE'); break
    }
  }
} finally { $r.Dispose() }
'''

def wake_request(phrase):
    phrase = str(phrase).strip()
    if not 3 <= len(phrase) <= 60 or not all(c.isalpha() or c==' ' for c in phrase):
        raise ValueError('Wake phrase must be 3–60 letters/spaces.')
    return json.dumps({'phrase':phrase},ensure_ascii=True).encode('ascii')

def wake_command():
    exe,args=speech_command()
    return exe,args[:-1]+[base64.b64encode(WAKE_SCRIPT.encode('utf-16-le')).decode('ascii')]
