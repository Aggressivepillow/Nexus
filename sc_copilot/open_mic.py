"""Always-listening co-pilot capture: no wake word (owner request 2026-12-20).

While co-pilot mode is on and the listening mode is 'always', the microphone stays open and the end-of-speech detector
(voice_endpoint.Endpointer) decides when a command was spoken. Each spoken phrase is transcribed locally and goes through
exactly the same filters as words said after the wake phrase (copilot_voice.wake_command, background_allowed): chatter
that is not a question or a co-pilot command is dropped quietly, uncertain speech never sends a game action, and
actions that can't be undone still ask for "confirm action". Audio is never saved. Pure helpers here; the Qt glue is in desktop.py.
"""
from .voice_endpoint import FRAME,RATE

MODES={'always':'Always listening (no wake word)','wake':'Wake phrase first'}
NO_SPEECH_MS=15000       # one listening cycle; when nobody speaks it ends quietly and the next one starts
MAX_SPEECH_MS=12000      # longest command once speech starts, unless the player sets another limit (the 30 s audio buffer stays the hard ceiling)
PRE_ROLL_FRAMES=10       # keep 300 ms before speech started, so the first word is not clipped
SILENCE_MS=700           # used when Settings > Voice end-of-speech is set to the fixed 8 s capture


def mode(value):
    return value if value in MODES else 'always'


def silence_ms(endpoint_ms):
    """End-of-speech pause for open-mic capture: the player's setting, or 700 ms when that setting is off (0)."""
    return endpoint_ms if isinstance(endpoint_ms,int) and 300<=endpoint_ms<=2000 else SILENCE_MS


def trimmed(pcm,speech_start_frame):
    """Drop the silence recorded while waiting, keeping a short pre-roll, so Whisper only transcribes the command."""
    if not isinstance(pcm,(bytes,bytearray)):return b''
    if not isinstance(speech_start_frame,int) or speech_start_frame<=1:return bytes(pcm)
    start=max(0,speech_start_frame-1-PRE_ROLL_FRAMES)*FRAME*2
    return bytes(pcm[start:])


def waiting_ms(longest_ms):
    """How long one cycle waits for speech, so that waiting plus the longest sentence fits the 30 s buffer."""
    return min(NO_SPEECH_MS,29000-longest_ms)


def speech_too_long(endpointer,longest_ms=MAX_SPEECH_MS):
    """True once the player has talked for longer than one command may last."""
    if endpointer is None or not endpointer.started or endpointer.speech_start_frame is None:return False
    return (endpointer.frames-endpointer.speech_start_frame+1)*FRAME*1000//RATE>=longest_ms
