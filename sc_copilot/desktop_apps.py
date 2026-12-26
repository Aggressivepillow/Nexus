"""Opening apps and folders, finding a file by name, and looking a song up (owner request 2026-12-26, as in Wingman AI).

Only when the player asks. Apps are the ones Windows lists in its Start menu, matched by name; command lines and the registry editor are
left out, and nothing gets arguments. A found file is only shown in its folder, never opened or run, and nothing is written or deleted.
A song search opens Spotify's or TIDAL's own search: neither lets another app start a song without a sign-in. No key is pressed and
nothing reaches Star Citizen. "Open" and "launch" are also ship words, so a plain name must be one of KNOWN, or be called an app.
"""
import base64
import os
import re
from pathlib import Path
from urllib.parse import quote

TIMEOUT_MS=15000
KNOWN=('spotify','tidal','discord','steam','obs','obs studio','calculator','notepad','paint','snipping tool','task manager','rsi launcher',
       'file explorer','settings','firefox','google chrome','microsoft edge')
BLOCKED=re.compile(r'command prompt|powershell|terminal|\bcmd\b|registry|regedit|uninstall|\brun\b|wsl|bash',re.I)
FOLDERS={'downloads':'Downloads','documents':'Documents','screenshots':os.path.join('Pictures','Screenshots'),'pictures':'Pictures',
         'music':'Music','videos':'Videos','desktop':'Desktop'}
SEARCHED=('Desktop','Documents','Downloads')
MOST=20000            # files and folders looked at for one search
LEAD=re.compile(r"^(?:(?:hey |ok |okay )?nexus[, ]+)?(?:(?:please|can you|could you|would you)[, ]+)*",re.I)
APP=re.compile(r"(?:open|launch|start)(?: up)? (?:(?:the )?(?P<known>"+'|'.join(KNOWN)+r")(?: app)?|(?:the )?(?P<named>[\w][\w .+'&-]{1,40}?) (?:app|program)|the app (?P<called>[\w][\w .+'&-]{1,40}))",re.I)
FOLDER=re.compile(r"(?:open|show)(?: me)? (?:my |the )(?P<name>"+'|'.join(FOLDERS)+r") folder",re.I)
FIND=re.compile(r"(?:find|search for|where is) (?:the |my |a )?file (?:called |named )?(?P<name>[\w][\w .+'()&-]{1,60})",re.I)
SONG=re.compile(r"(?:(?:play|find|search for|look up) (?P<q>.{2,80}?) (?:on|in) (?P<where>spotify|tidal)|search (?P<where2>spotify|tidal) for (?P<q2>.{2,80}))",re.I)

# Static script; the app's name arrives on stdin and is only ever compared with the Start menu's own list.
SCRIPT=r'''
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$want = [Console]::In.ReadToEnd().Trim()
$apps = @(Get-StartApps)
$found = @($apps | Where-Object { $_.Name -eq $want })
if ($found.Count -eq 0) { $found = @($apps | Where-Object { $_.Name.StartsWith($want, [StringComparison]::OrdinalIgnoreCase) } | Sort-Object { $_.Name.Length }) }
if ($found.Count -eq 0) { exit 3 }
if ($found[0].Name -match 'PowerShell|Command Prompt|Terminal|Registry|Uninstall|WSL|Bash') { exit 4 }
Start-Process ('shell:AppsFolder\' + $found[0].AppID)
'''


def parse(text):
    """('app', name), ('folder', key), ('find', name), ('song', (service, words)) or None."""
    if not isinstance(text,str) or len(text)>160 or text.lstrip().startswith('/') or any(ord(c)<32 for c in text):return None
    phrase=LEAD.sub('',' '.join(text.replace('\u2019',"'").split()).rstrip('?.! '),count=1)
    phrase=re.sub(r"[, ]+(?:please|for me)$",'',phrase,flags=re.I)
    if m:=APP.fullmatch(phrase):
        name=(m['known'] or m['named'] or m['called']).strip()
        return None if BLOCKED.search(name) else ('app',name)
    if m:=FOLDER.fullmatch(phrase):return 'folder',m['name'].casefold()
    if m:=FIND.fullmatch(phrase):return 'find',m['name'].strip()
    if m:=SONG.fullmatch(phrase):return 'song',((m['where'] or m['where2']).casefold(),(m['q'] or m['q2']).strip())
    return None


def link(service,words):
    if service=='spotify':return 'spotify:search:'+quote(words,safe='')
    return 'https://listen.tidal.com/search?q='+quote(words,safe='')


def command():
    """(program, arguments) for Windows PowerShell. Raises RuntimeError on another system."""
    from .voice import speech_command
    program,arguments=speech_command()
    return program,arguments[:-1]+[base64.b64encode(SCRIPT.encode('utf-16-le')).decode('ascii')]


def find(name,home=None):
    """Up to five files and folders under Desktop, Documents and Downloads whose name holds these words."""
    home=Path(home or Path.home());wanted=name.casefold().split();found=[];seen=0
    for top in SEARCHED:
        for folder,folders,files in os.walk(home/top):
            folders[:]=[f for f in folders if not f.startswith('.')]
            for entry in folders+files:
                seen+=1
                if all(w in entry.casefold() for w in wanted):found.append(Path(folder)/entry)
                if len(found)>=5 or seen>=MOST:return found
    return found
