"""Hauling stops from a screenshot of a contract (owner request 2026-12-26).

Windows' own text recognition reads the picture the player picked, on this PC: no AI model, no download, nothing
sent. Only objective lines with an SCU amount or a place are kept, and the player sees them before they are saved.
The wording matches the game log's (hauling.py); it has not been tried on a screenshot from the game.
"""
import base64
import re
from pathlib import Path

from .hauling import leg,load,save

TIMEOUT_MS=20000
MAX_BYTES=20*1024*1024
LOOSE=re.compile(r'(?:collect|pick ?up) (?P<cargo>[A-Za-z][A-Za-z0-9 \'()\-]{1,58}?) from (?P<place>.{2,100}?)\.?',re.I)

# Static script; the picture's path arrives on stdin and is only ever used as a file name.
SCRIPT=r'''
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
[Console]::InputEncoding = New-Object System.Text.UTF8Encoding $false
$file = [Console]::In.ReadToEnd().Trim()
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTask = @([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
  $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Await($operation, $type) {
  $task = $asTask.MakeGenericMethod($type).Invoke($null, @($operation))
  if (-not $task.Wait(8000)) { throw 'timeout' }
  $task.Result
}
[void][Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime]
[void][Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType=WindowsRuntime]
[void][Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]
$item = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($file)) ([Windows.Storage.StorageFile])
$stream = Await ($item.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if ($null -eq $engine) { throw 'no language' }
$read = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
foreach ($line in $read.Lines) { $line.Text }
'''


def command():
    """(program, arguments) for Windows PowerShell. Raises RuntimeError on another system."""
    from .voice import speech_command
    program,arguments=speech_command()
    return program,arguments[:-1]+[base64.b64encode(SCRIPT.encode('utf-16-le')).decode('ascii')]


def picture(file):
    """The full path to hand to the script; ValueError when it is not a readable PNG or JPEG."""
    path=Path(file).resolve()
    if path.suffix.casefold() not in ('.png','.jpg','.jpeg') or not path.is_file():raise ValueError('Choose a PNG or JPEG screenshot.')
    if path.stat().st_size>MAX_BYTES:raise ValueError('That picture is too large (20 MB at most).')
    return str(path)


def legs(text):
    """Hauling legs found in the recognised lines. A line wrapped onto the next one is joined. Pure."""
    lines=[' '.join(line.split()).lstrip('-•*◇◆ ').rstrip(' .') for line in str(text)[:20000].splitlines()]
    lines=[line for line in lines if line][:200]
    found=[];loose=[];skip=False
    for i,line in enumerate(lines):
        if skip:skip=False;continue
        joined=line+' '+lines[i+1] if i+1<len(lines) else line
        one=leg(line)
        # A place name often wraps: take the next line too when it is not a new objective.
        if i+1<len(lines) and not re.match(r'(?:deliver|collect|pick ?up)\b',lines[i+1],re.I):
            two=leg(joined)
            if two is not None and (one is None or (len(lines[i+1].split())<=3 and lines[i+1][:1].isupper() and one['place'].split()[-1].casefold() in ('at','on','above','the','near'))):one,skip=two,True
        if one is not None:found.append(one);continue
        if m:=LOOSE.fullmatch(line):loose.append((m['cargo'].strip(),m['place'].strip()))
    for cargo,place in loose:        # "Collect X from Y" has no amount: it is what the deliveries of X add up to
        total=sum(f['scu'] for f in found if f['action']=='drop' and f['cargo'].casefold()==cargo.casefold())
        if total and not any(f['action']=='pick' and f['place']==place and f['cargo'].casefold()==cargo.casefold() for f in found):
            found.append({'action':'pick','scu':total,'cargo':cargo,'place':place})
    return found[:30]


def add(found,file,*,now):
    """Put the legs on the hauling list as one contract. Returns how many were new."""
    stops=load(file,now=now);mission=f'screenshot-{int(now)}';new=0
    for n,one in enumerate(found):
        if any(all(s[k]==one[k] for k in ('action','scu','cargo','place')) for s in stops):continue
        stops.append({'mission':mission,'objective':str(n),'at':now,**one});new+=1
    if new:save(stops,file)
    return new
