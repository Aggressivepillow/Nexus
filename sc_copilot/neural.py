"""Optional standalone local Piper adapter; no model downloads or shell execution."""
import wave
from pathlib import Path


def invocation(executable, model, output, text):
    exe = Path(executable).expanduser().resolve()
    voice = Path(model).expanduser().resolve()
    target = Path(output).resolve()
    if not exe.is_file() or exe.suffix.lower() != '.exe' or exe.stem.lower() != 'piper':
        raise ValueError('Select a trusted standalone piper.exe (not a script or arbitrary command).')
    if voice.suffix.lower() != '.onnx' or not voice.is_file() or not Path(str(voice)+'.json').is_file():
        raise ValueError('Select a local Piper .onnx voice with its .onnx.json configuration.')
    if target.suffix.lower() != '.wav' or target.exists():
        raise ValueError('Expected a new temporary WAV path.')
    message = str(text).strip()[:4000]
    if not message: raise ValueError('No text to speak.')
    return str(exe), ['-m', str(voice), '-f', str(target)], (message.replace('\r',' ').replace('\n',' ')+'\n').encode('utf-8')


def validate_wav(path):
    path = Path(path)
    if path.stat().st_size > 64*1024*1024: raise ValueError('Speech output too large.')
    with wave.open(str(path),'rb') as audio:
        if audio.getnchannels()!=1 or audio.getsampwidth()!=2 or not 8000<=audio.getframerate()<=48000:
            raise ValueError('Unsupported speech audio format.')
        frames=audio.getnframes()
        if not 0 < frames <= audio.getframerate()*300: raise ValueError('Invalid speech duration.')
        # Verify header length matches available PCM, without loading whole output.
        audio.setpos(frames-1)
        if len(audio.readframes(1))!=2: raise ValueError('Truncated speech output.')
    return path


def model_for_persona(settings, persona):
    return settings.get('piper_'+persona,'').strip() or settings.get('piper_model','').strip()
