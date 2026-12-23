"""Pausing and skipping the music the player already has on ("pause the music", "next song", "what song is this?").

Owner request 2026-12-22, Wingman AI's Spotify skill as the example. It asks Windows' own media controls (the panel beside the volume
slider), so it works with any player that shows up there and needs no account, key or network. No key is pressed and nothing reaches
Star Citizen. Only when the player asks. The song title comes from another program: it is trimmed, shown and read out, never handed to a model.
"""
import base64
import json
import re

DO=('pause','play','next','previous','playing')
TIMEOUT_MS=12000
_SOUND=r"(?:the |my |this |that |some )?(?:music|song|track|tune|spotify|playlist|playback)"
PHRASES=(
    ('pause',re.compile(rf"(?:pause|stop) {_SOUND}(?: for (?:now|a (?:moment|second|minute)))?")),
    ('play',re.compile(rf"(?:play|resume|unpause|continue) {_SOUND}(?: again)?|(?:turn|put) (?:the |my |some )?music back on")),
    ('next',re.compile(r"(?:play |skip to )?(?:the )?next (?:song|track)|skip (?:the |this |that )?(?:song|track|one song)")),
    ('previous',re.compile(r"(?:play |go back to )?(?:the )?(?:previous|last) (?:song|track)(?: again)?|go back (?:one|a) (?:song|track)")),
    ('playing',re.compile(r"(?:what|which) (?:song|track|music) is (?:this|that|playing|on)(?: (?:right )?now)?|what(?:'?s| is) (?:this|that|the) (?:song|track)(?: called)?|what(?:'?s| is) the name of (?:this|that|the) (?:song|track)|what(?:'?s| is) (?:playing|this playing)(?: (?:right )?now)?|who sings (?:this|that)(?: song)?")),
)
LEAD=re.compile(r"^(?:(?:hey |ok |okay )?nexus[, ]+)?(?:(?:please|can you|could you|would you)[, ]+)*")

# Static script; the one word it acts on arrives on stdin and is matched against fixed names.
SCRIPT=r'''
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
$want = [Console]::In.ReadToEnd().Trim()
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTask = @([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
  $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Await($operation, $type) {
  $task = $asTask.MakeGenericMethod($type).Invoke($null, @($operation))
  if (-not $task.Wait(4000)) { throw 'timeout' }
  $task.Result
}
[void][Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager, Windows.Media.Control, ContentType=WindowsRuntime]
[void][Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties, Windows.Media.Control, ContentType=WindowsRuntime]
$manager = Await ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager]::RequestAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager])
$session = $manager.GetCurrentSession()
if ($null -eq $session) { '{"session":false}'; exit 0 }
$result = @{ session = $true; done = $true; status = [string]$session.GetPlaybackInfo().PlaybackStatus }
switch ($want) {
  'pause'    { $result.done = [bool](Await ($session.TryPauseAsync()) ([bool])) }
  'play'     { $result.done = [bool](Await ($session.TryPlayAsync()) ([bool])) }
  'next'     { $result.done = [bool](Await ($session.TrySkipNextAsync()) ([bool])) }
  'previous' { $result.done = [bool](Await ($session.TrySkipPreviousAsync()) ([bool])) }
  'playing'  { $about = Await ($session.TryGetMediaPropertiesAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties])
               $result.title = [string]$about.Title; $result.artist = [string]$about.Artist }
  default    { throw 'unknown' }
}
$result | ConvertTo-Json -Compress
'''


def parse(text):
    """One of DO when the whole sentence is about the music, else None."""
    if not isinstance(text,str) or len(text)>120 or text.lstrip().startswith('/'):return None
    phrase=LEAD.sub('',' '.join(text.casefold().replace('\u2019',"'").strip().rstrip('?.! ').split()),count=1)
    phrase=re.sub(r"[, ]+please$",'',phrase)
    return next((kind for kind,pattern in PHRASES if pattern.fullmatch(phrase)),None)


def command():
    """(program, arguments) for Windows PowerShell. Raises RuntimeError on another system."""
    from .voice import speech_command
    program,arguments=speech_command()
    return program,arguments[:-1]+[base64.b64encode(SCRIPT.encode('utf-16-le')).decode('ascii')]


def result(raw):
    """What the script printed, or {} when that is unusable."""
    try:data=json.loads(raw[:20000].decode('utf-8-sig'))
    except (ValueError,UnicodeDecodeError,RecursionError):return {}
    return data if isinstance(data,dict) and isinstance(data.get('session'),bool) else {}


def _name(value):
    text=' '.join(''.join(c if c.isprintable() else ' ' for c in value).split()) if isinstance(value,str) else ''
    return text if len(text)<=100 else text[:99].rstrip()+'\u2026'


def reply(kind,data):
    if not data:return 'Windows did not let me reach the music.'
    if not data['session']:return 'I don\'t see a music player that is open.'
    if kind=='playing':
        title,artist=_name(data.get('title')),_name(data.get('artist'))
        if not title:return 'The music player doesn\'t say what is on.'
        return title+(f', by {artist}' if artist else '')+('' if data.get('status')=='Playing' else ', but it is paused')+'.'
    if data.get('done') is not True:return 'The music player refused that.'
    return {'pause':'Music paused.','play':'Music on.','next':'Next song.','previous':'Back a song.'}[kind]
