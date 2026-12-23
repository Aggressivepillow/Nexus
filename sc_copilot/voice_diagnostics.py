"""Explicit local voice readiness; no recording, inference, playback or network."""
from pathlib import Path
from .setup import voice_files
from .voice import RATE,options,wake_request,speech_command
from .neural import model_for_persona

def microphone(device,*,backend=None):
    try:
        if backend is None:
            import sounddevice as backend
        info=backend.query_devices(device,'input')
        if info['max_input_channels']<1:raise ValueError('No input channels')
        backend.check_input_settings(device=device,channels=1,dtype='int16',samplerate=RATE,**options(backend,device,'input'))
    except Exception as exc:
        return 'Selected/default microphone format unavailable ('+type(exc).__name__+'). Refresh microphones, choose another input, and check Windows microphone permissions.'
    return 'Selected/default microphone reports support for 16 kHz mono int16. No stream opened; capture not tested.'

def playback(neural,executable,model):
    if not neural:
        try:
            exe,_=speech_command()
            if not Path(exe).is_file():return 'Windows PowerShell speech executable missing.'
        except (OSError,RuntimeError,ValueError):return 'Windows speech executable unavailable.'
        return 'Windows speech executable present; uses system default output. Voice installation and audible playback not tested.'
    try:
        exe=Path(executable).expanduser();voice=Path(model).expanduser()
        if exe.name.lower()!='piper.exe' or not exe.is_file() or not exe.stat().st_size:
            return 'Select trusted standalone piper.exe (nonempty file).'
        if voice.suffix.lower()!='.onnx' or not voice.is_file() or not voice.stat().st_size or not Path(str(voice)+'.json').is_file() or not Path(str(voice)+'.json').stat().st_size:
            return 'Select nonempty Piper .onnx and matching .onnx.json files for this personality or the default.'
    except (OSError,ValueError,RuntimeError):return 'Cannot inspect Piper files; verify local access.'
    return 'Piper files present; executable trust, voice compatibility and audible playback not tested.'

def report(*,device,whisper,phrase,neural,executable,voices,persona,volume,backend=None):
    try:wake_request(phrase);wake='Phrase format valid; Windows wake uses default microphone, not selected push-to-talk input.'
    except ValueError as exc:wake=str(exc)
    lines=['Voice configuration diagnostic — no audio captured or played.',
           'Microphone: '+microphone(device,backend=backend),
           'Recognition files: '+voice_files(whisper),
           'Wake: '+wake,
           'Playback: '+playback(neural,executable,model_for_persona(voices,persona)),
           'Volume: '+('Muted (0); raise volume before playback test.' if volume==0 else f'{volume}% configured; actual output level untested.'),
           'Next: test a short push-to-talk phrase and review transcript. Use Voice Training for measured recognition and wake trials. Use Test voice to confirm audible playback. No physical pass inferred.']
    return '\n\n'.join(lines)
