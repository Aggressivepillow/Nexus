"""Install and update MrKraken's StarStrings (community English global.ini) for Star Citizen LIVE.

Source: https://github.com/MrKraken/StarStrings. Its release workflow republishes the GitHub release tagged ``latest``
on every push to master, with one asset ``StarStrings-LIVE.zip`` holding ``USER.cfg``, ``readme.md`` and
``Data/Localization/english/global.ini``. The README install steps: put ``data/Localization/english/global.ini`` in
the LIVE folder and add ``g_language = english`` to the existing ``user.cfg`` instead of overwriting it.

Network is explicit: one GitHub API request (release metadata) and, for an install, one asset download that may
redirect once to GitHub's asset hosts. No proxy, HTTPS only, size caps, SHA-256 checked when GitHub reports it.
The zip is never extracted to disk; only the one expected member is read. Existing files are backed up into the
Nexus data folder before anything in the game folder changes, and writes are atomic.
"""
import functools
import hashlib
import io
import json
import os
import re
import sqlite3
import string
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

from . import safe_store

REPO_PAGE='https://github.com/MrKraken/StarStrings'
RELEASE_API='https://api.github.com/repos/MrKraken/StarStrings/releases/tags/latest'
ASSET='StarStrings-LIVE.zip'
MEMBER='data/localization/english/global.ini'   # compared case-insensitively
README_MEMBER='readme.md'
ASSET_HOSTS={'github.com','objects.githubusercontent.com','release-assets.githubusercontent.com'}
README_AT='https://raw.githubusercontent.com/MrKraken/StarStrings/{commit}/readme.md'
MAX_META=1024*1024
MAX_ZIP=64*1024*1024
MAX_INI=64*1024*1024
MIN_INI=200*1024
MIN_KEYS=5000
MAX_CFG=256*1024
STATE_NAME='starstrings.json'
MAX_STATE=64*1024
BACKUP_DIR='starstrings-backups'
_WRITING=threading.Lock()   # the knowledge update and a button can now run side by side; one writes the game folder at a time
KEEP_BACKUPS=5
LANGUAGE_LINE='g_language = english'
DEFAULT_SUFFIXES=(r'Program Files\Roberts Space Industries\StarCitizen',r'Roberts Space Industries\StarCitizen',
                  r'RSI\StarCitizen',r'StarCitizen',r'Games\Roberts Space Industries\StarCitizen')


def _agent():
    from .release import VERSION
    return 'Nexus/'+VERSION


def opener():
    from .core import NoRedirect
    return urllib.request.build_opener(NoRedirect(),urllib.request.ProxyHandler({}))


# ---- game folder -----------------------------------------------------------------------------------------------

def looks_like_live(path):
    p=Path(path)
    return p.is_dir() and ((p/'Data.p4k').is_file() or (p/'Bin64'/'StarCitizen.exe').is_file())


def normalise_game_dir(path):
    """Accept the LIVE folder or the StarCitizen folder above it. Returns the LIVE folder or raises ValueError."""
    if not isinstance(path,(str,os.PathLike)) or not str(path).strip() or len(str(path))>400:raise ValueError('Choose the Star Citizen LIVE folder.')
    p=Path(str(path).strip())
    for candidate in (p,p/'LIVE'):
        if looks_like_live(candidate):return candidate
    raise ValueError('That folder is not a Star Citizen LIVE install (no Data.p4k or Bin64\\StarCitizen.exe found).')


def candidates(drives=None):
    """Common RSI Launcher library locations on every present drive letter. Windows only by default."""
    if drives is None:
        if os.name!='nt':return []
        drives=[f'{d}:\\' for d in string.ascii_uppercase if Path(f'{d}:\\').exists()]
    out=[]
    for d in drives:
        for suffix in DEFAULT_SUFFIXES:out.append(Path(d)/suffix.replace('\\',os.sep)/'LIVE')
    return out


def detect(drives=None):
    for c in candidates(drives):
        try:
            if looks_like_live(c):return c
        except OSError:continue
    return None


def resolve_game_dir(state,drives=None):
    """User override first (validated), then auto-detection. Returns (Path or None, source)."""
    override=state.get('game_dir')
    if override:
        try:return normalise_game_dir(override),'chosen'
        except ValueError:pass
    found=detect(drives)
    return (found,'detected') if found else (None,'none')


def target_ini(live):return Path(live)/'data'/'Localization'/'english'/'global.ini'


def find_user_cfg(live):
    """Windows paths ignore case; match an existing user.cfg in any case so we never create a second one."""
    live=Path(live)
    try:
        for entry in live.iterdir():
            if entry.name.casefold()=='user.cfg' and entry.is_file():return entry
    except OSError:pass
    return live/'user.cfg'


# ---- state -----------------------------------------------------------------------------------------------------

def read_state(data_dir):
    """Saved choices and install record. Raises OSError when the file exists but can't be read, so a save never drops them."""
    return safe_store.read(Path(data_dir)/STATE_NAME,limit=MAX_STATE)


def load_state(data_dir):
    try:return read_state(data_dir)
    except OSError:return {}


def save_state(data_dir,state):
    keep={k:state[k] for k in ('game_dir','check_on_launch','auto_install','add_stats','installed','last_check') if k in state}
    safe_store.write(Path(data_dir)/STATE_NAME,json.dumps(keep,indent=1,sort_keys=True),limit=MAX_STATE)


def set_option(data_dir,key,value):
    if key not in ('game_dir','check_on_launch','auto_install','add_stats'):raise ValueError('Unknown StarStrings option.')
    state=read_state(data_dir)
    if key=='game_dir':
        if value:state['game_dir']=str(normalise_game_dir(value))
        else:state.pop('game_dir',None)
    else:state[key]=bool(value)
    save_state(data_dir,state);return state


# ---- network ---------------------------------------------------------------------------------------------------

def _read(op,request,limit):
    with op.open(request,timeout=20) as response:
        data=response.read(limit+1)
    if len(data)>limit:raise ValueError('StarStrings download exceeds its size limit.')
    return data


def parse_release(payload):
    """Validate the GitHub release JSON and return the one asset we use."""
    if not isinstance(payload,dict) or payload.get('draft') or payload.get('prerelease'):raise ValueError('No published StarStrings LIVE release.')
    name=payload.get('name') or payload.get('tag_name')
    if not isinstance(name,str) or not name.strip() or len(name)>200:raise ValueError('StarStrings release has no usable name.')
    assets=[a for a in payload.get('assets') or [] if isinstance(a,dict) and a.get('name')==ASSET]
    if len(assets)!=1:raise ValueError(f'StarStrings release does not contain exactly one {ASSET}.')
    a=assets[0];url=a.get('browser_download_url');size=a.get('size');digest=a.get('digest')
    if not isinstance(url,str) or not _allowed_url(url):raise ValueError('Unexpected StarStrings download address.')
    if not isinstance(size,int) or isinstance(size,bool) or not 0<size<=MAX_ZIP:raise ValueError('StarStrings asset size is missing or too large.')
    sha=None
    if isinstance(digest,str) and re.fullmatch(r'sha256:[0-9a-fA-F]{64}',digest):sha=digest[7:].lower()
    published=payload.get('published_at') if isinstance(payload.get('published_at'),str) else ''
    body=payload.get('body') if isinstance(payload.get('body'),str) else ''
    commit=re.search(r'\bcommit ([0-9a-f]{40})\b',body[:4000])
    return {'name':name.strip(),'published_at':published[:40],'url':url,'size':size,'sha256':sha,'commit':commit.group(1) if commit else '',
            'updated_at':(a.get('updated_at') if isinstance(a.get('updated_at'),str) else '')[:40]}


def _allowed_url(url):
    try:p=urllib.parse.urlsplit(url)
    except ValueError:return False
    return (p.scheme=='https' and p.hostname in ASSET_HOSTS and p.port is None and not p.username and not p.password
            and not any(c in url for c in ' \\\r\n\t'))


def fetch_release(op=None):
    from .core import strict_small_json
    op=op or opener()
    req=urllib.request.Request(RELEASE_API,headers={'Accept':'application/vnd.github+json','User-Agent':_agent()})
    raw=_read(op,req,MAX_META)
    return parse_release(strict_small_json(raw.decode('utf-8'),max_depth=16))


def fetch_build(release,op=None):
    """Best effort: the game build named in the README at the release commit (the zip has no readme). '' on failure."""
    commit=release.get('commit') or ''
    if not re.fullmatch(r'[0-9a-f]{40}',commit):return ''
    req=urllib.request.Request(README_AT.format(commit=commit),headers={'User-Agent':_agent()})
    try:return build_from_readme(_read(op or opener(),req,256*1024).decode('utf-8','replace'))
    except (OSError,ValueError):return ''


def download(release,op=None,max_redirects=2):
    """Download the release asset, following GitHub's redirect only to its own asset hosts."""
    op=op or opener();url=release['url']
    for _ in range(max_redirects+1):
        if not _allowed_url(url):raise ValueError('StarStrings download redirected to an unexpected host.')
        req=urllib.request.Request(url,headers={'Accept':'application/octet-stream','User-Agent':_agent()})
        try:
            data=_read(op,req,MAX_ZIP);break
        except urllib.error.HTTPError as exc:
            if exc.code not in (301,302,303,307,308):raise
            location=exc.headers.get('Location','') if exc.headers else ''
            url=urllib.parse.urljoin(url,location)
    else:raise ValueError('Too many redirects for the StarStrings download.')
    if len(data)!=release['size']:raise ValueError('StarStrings download size does not match the release.')
    if release.get('sha256') and hashlib.sha256(data).hexdigest()!=release['sha256']:raise ValueError('StarStrings download failed its SHA-256 check.')
    return data


# ---- package ---------------------------------------------------------------------------------------------------

def extract(zip_bytes):
    """Return (global.ini bytes, game build the pack targets or '') without writing anything to disk."""
    try:archive=zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile as exc:raise ValueError('StarStrings download is not a valid zip.') from exc
    with archive:
        infos=archive.infolist()
        if len(infos)>200:raise ValueError('StarStrings zip has too many entries.')
        ini=[i for i in infos if i.filename.replace('\\','/').casefold()==MEMBER]
        if len(ini)!=1:raise ValueError('StarStrings zip does not contain Data/Localization/english/global.ini.')
        if ini[0].file_size>MAX_INI:raise ValueError('StarStrings global.ini is larger than expected.')
        with archive.open(ini[0]) as stream:data=stream.read(MAX_INI+1)
        if len(data)>MAX_INI:raise ValueError('StarStrings global.ini is larger than expected.')
        build=''
        readme=[i for i in infos if i.filename.casefold()==README_MEMBER and i.file_size<=256*1024]
        if readme:
            with archive.open(readme[0]) as stream:build=build_from_readme(stream.read(256*1024).decode('utf-8','replace'))
    validate_ini(data)
    return data,build


def build_from_readme(text):
    m=re.search(r'Build:\s*(sc-alpha-[0-9.]+_[a-z]+_\d{5,12})',text or '')
    return m.group(1) if m else ''


def validate_ini(data):
    if len(data)<MIN_INI:raise ValueError('StarStrings global.ini is too small to be a full language file.')
    try:text=data.decode('utf-8-sig')
    except UnicodeDecodeError as exc:raise ValueError('StarStrings global.ini is not UTF-8 text.') from exc
    if '\x00' in text:raise ValueError('StarStrings global.ini contains binary data.')
    keys=sum(1 for line in text.splitlines() if re.match(r'[A-Za-z0-9_.,\-]+(,P)?=',line))
    if keys<MIN_KEYS:raise ValueError('StarStrings global.ini has too few key=value lines.')
    return keys


# ---- user.cfg --------------------------------------------------------------------------------------------------

LANG_RE=re.compile(r'^\s*g_language\s*=\s*(.*?)\s*$',re.IGNORECASE)


def ensure_language(text):
    """Return (new_text, change) with exactly one active g_language = english, keeping every other line as is.
    change is 'unchanged', 'added' or 'updated:<old value>'."""
    newline='\r\n' if '\r\n' in text else '\n'
    lines=text.splitlines()
    active=[i for i,l in enumerate(lines) if LANG_RE.match(l)]
    if any(LANG_RE.match(lines[i]).group(1).casefold()=='english' for i in active) and len(active)==1:return text,'unchanged'
    if active:
        old=LANG_RE.match(lines[active[0]]).group(1)[:40]
        lines[active[0]]=LANGUAGE_LINE
        for i in reversed(active[1:]):del lines[i]
        return newline.join(lines)+newline,('updated:'+old if old.casefold()!='english' else 'updated:duplicate')
    body=text if not text or text.endswith(('\n','\r')) else text+newline
    return body+LANGUAGE_LINE+newline,'added'


# ---- install ---------------------------------------------------------------------------------------------------

def _atomic_write(path,data):
    """For the game's own files and their backups, which are not Nexus stores (those use safe_store.write)."""
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name(path.name+'.nexus-tmp')
    try:
        with tmp.open('wb') as stream:
            stream.write(data);stream.flush();os.fsync(stream.fileno())
        os.replace(tmp,path)
    finally:tmp.unlink(missing_ok=True)


def sha256_bytes(data):return hashlib.sha256(data).hexdigest()


def _sha_file(path):
    try:
        h=hashlib.sha256()
        with Path(path).open('rb') as stream:
            for chunk in iter(lambda:stream.read(1024*1024),b''):h.update(chunk)
        return h.hexdigest()
    except OSError:return None


def _prune(root,keep=KEEP_BACKUPS):
    try:dirs=sorted((d for d in Path(root).iterdir() if d.is_dir()),key=lambda d:d.name)
    except OSError:return
    # The oldest is what the player had before Nexus first touched the game folder, so it always stays.
    for d in dirs[1:-keep]:
        for f in d.iterdir():
            try:f.unlink()
            except OSError:pass
        try:d.rmdir()
        except OSError:pass


def install(live,ini_bytes,release,data_dir,build='',now=None):
    """Back up then write global.ini and user.cfg. Returns a short report. Raises OSError/ValueError."""
    live=normalise_game_dir(live);validate_ini(ini_bytes)
    try:state=read_state(data_dir)   # before the game folder changes
    except OSError as exc:raise ValueError('The saved StarStrings settings are in use by another program. Try again in a moment.') from exc
    ini=target_ini(live);cfg=find_user_cfg(live)
    cfg_old=b''
    if cfg.exists():
        if cfg.stat().st_size>MAX_CFG:raise ValueError('user.cfg is unexpectedly large; not changed.')
        cfg_old=cfg.read_bytes()
    try:cfg_text=cfg_old.decode('utf-8-sig')
    except UnicodeDecodeError:cfg_text=cfg_old.decode('cp1252','replace')
    new_cfg,change=ensure_language(cfg_text)
    stamp=time.strftime('%Y%m%d-%H%M%S',time.localtime(now or time.time()))
    backup=Path(data_dir)/BACKUP_DIR/stamp;n=1
    while backup.exists():backup=Path(data_dir)/BACKUP_DIR/f'{stamp}-{n:02d}';n+=1      # never over an earlier backup
    backup.mkdir(parents=True)
    manifest={'ini_existed':ini.exists(),'cfg_existed':cfg.exists(),'cfg_name':cfg.name,'live':str(live)}
    if ini.exists():_atomic_write(backup/'global.ini',ini.read_bytes())
    if cfg.exists():_atomic_write(backup/'user.cfg',cfg_old)
    _atomic_write(backup/'manifest.json',json.dumps(manifest).encode('utf-8'))
    _atomic_write(ini,ini_bytes)
    if change!='unchanged':
        bom=b'\xef\xbb\xbf' if cfg_old.startswith(b'\xef\xbb\xbf') else b''
        _atomic_write(cfg,bom+new_cfg.encode('utf-8'))
    _prune(Path(data_dir)/BACKUP_DIR)
    state['installed']={'name':release.get('name',''),'published_at':release.get('published_at',''),'sha256':sha256_bytes(ini_bytes),
                        'zip_sha256':release.get('sha256') or '','build':build,'installed_at':int(now or time.time()),'live':str(live)}
    save_state(data_dir,state)
    cfg_note={'unchanged':'user.cfg already had g_language = english.','added':'Added g_language = english to user.cfg.'}.get(change)
    if not cfg_note:cfg_note=('user.cfg had a duplicate g_language line; kept one set to english.' if change=='updated:duplicate'
                              else f'user.cfg had g_language = {change[8:]}; changed it to english (StarStrings is English only).')
    return '\n'.join([f'StarStrings installed: {release.get("name","")}'+(f' (for {build})' if build else '')+'.',
                      cfg_note,'Previous files were backed up in the Nexus data folder (Diagnostics can restore them).',
                      'Restart Star Citizen to load the new text.'])


def _one_writer(change):
    @functools.wraps(change)
    def locked(*args,**kwargs):
        with _WRITING:return change(*args,**kwargs)
    return locked

@_one_writer
def restore_latest(data_dir):
    """Undo the most recent install from its backup."""
    root=Path(data_dir)/BACKUP_DIR
    try:dirs=sorted((d for d in root.iterdir() if d.is_dir() and (d/'manifest.json').is_file()),key=lambda d:d.name)
    except OSError:dirs=[]
    if not dirs:raise ValueError('No StarStrings backup to restore.')
    state=read_state(data_dir)   # before the game folder changes
    d=dirs[-1];m=json.loads((d/'manifest.json').read_text(encoding='utf-8'))
    live=normalise_game_dir(m.get('live',''));ini=target_ini(live)
    cfg=find_user_cfg(live)
    if m.get('ini_existed'):_atomic_write(ini,(d/'global.ini').read_bytes())
    elif ini.exists():ini.unlink()
    if m.get('cfg_existed'):_atomic_write(cfg,(d/'user.cfg').read_bytes())
    elif cfg.exists():cfg.unlink()
    for f in d.iterdir():f.unlink()
    d.rmdir()
    state.pop('installed',None);save_state(data_dir,state)
    return 'Restored global.ini and user.cfg from before the last StarStrings install. Restart Star Citizen to apply.'


# ---- status / update -------------------------------------------------------------------------------------------

def game_build(live):
    """Best effort: LIVE\\build_manifest.id is JSON with Data.Branch and Data.RequestedP4ChangeNum. '' if unreadable."""
    try:
        path=Path(live)/'build_manifest.id'
        if path.stat().st_size>256*1024:return ''
        data=json.loads(path.read_text(encoding='utf-8-sig')).get('Data',{})
        branch=str(data.get('Branch',''));change=str(data.get('RequestedP4ChangeNum',''))
        if re.fullmatch(r'sc-alpha-[0-9.]+',branch) and re.fullmatch(r'\d{5,12}',change):return f'{branch}_{change}'
    except (OSError,ValueError,AttributeError):pass
    return ''


def build_note(game,pack):
    """Compare the Perforce change numbers of the game build and the build StarStrings targets."""
    g=re.search(r'_(\d{5,12})$',game or '');p=re.search(r'_(\d{5,12})$',pack or '')
    if not g or not p or g.group(1)==p.group(1):return ''
    return f'Your game build ({game}) differs from the build StarStrings targets ({pack}); check for an update after a patch.'


def local_status(data_dir,drives=None):
    state=load_state(data_dir);live,source=resolve_game_dir(state,drives)
    lines=[]
    if not live:
        return 'Star Citizen LIVE folder not found. Use "Choose Star Citizen folder" in Diagnostics.',state,None
    lines.append(f'Star Citizen LIVE folder: {source}.')
    rec=state.get('installed') or {}
    ini=target_ini(live)
    if not rec:lines.append('StarStrings: not installed by Nexus'+(' (a custom global.ini is present).' if ini.exists() else '.'))
    else:
        current=_sha_file(ini)
        if current==rec.get('sha256'):lines.append(f'StarStrings installed: {rec.get("name","?")}'+(f' for {rec["build"]}' if rec.get('build') else '')+'.')
        elif current is None:lines.append('StarStrings global.ini is missing (removed by a patch or verify?). Install again.')
        else:lines.append('global.ini changed since Nexus installed StarStrings. Install again to restore it.')
        note=build_note(game_build(live),rec.get('build',''))
        if note:lines.append(note)
    return '\n'.join(lines),state,live


def is_update(release,state):
    rec=(state or {}).get('installed') or {}
    if not rec:return True
    if release.get('sha256') and rec.get('zip_sha256'):return release['sha256']!=rec['zip_sha256']
    return release.get('name')!=rec.get('name')


def check(data_dir,op=None,drives=None):
    """Explicit internet check. Returns (report, release or None, update_available)."""
    report,state,live=local_status(data_dir,drives)
    try:release=fetch_release(op)
    except urllib.error.HTTPError as exc:return report+f'\nStarStrings release check unavailable (HTTP {exc.code}).',None,False
    except (OSError,ValueError) as exc:return report+f'\nStarStrings release check unavailable ({type(exc).__name__}).',None,False
    try:state=read_state(data_dir);state['last_check']=int(time.time());save_state(data_dir,state)
    except OSError:pass   # only the time of this check is lost
    update=is_update(release,state);build=fetch_build(release,op)
    target=f' (for {build})' if build else ''
    tail=[f'New StarStrings release available: {release["name"]}{target}.' if update and state.get('installed') else
          f'Latest StarStrings release: {release["name"]}{target}.' if update else 'StarStrings is up to date.']
    note=build_note(game_build(live),build) if live and build else ''
    if note:tail.append(note.replace('check for an update after a patch','StarStrings may not have caught up with this patch yet'))
    return report+'\n'+'\n'.join(tail),release,update


def _with_extras(ini,extras):
    """The pack with Nexus's own facts added, or the pack as downloaded when that fails for any reason a record can cause."""
    if extras is None:return ini,''
    try:
        more,note=extras(ini)
        if len(more)>MAX_INI or validate_ini(more)!=validate_ini(ini):raise ValueError('unexpected result')
        return more,'\n'+note
    except (ValueError,TypeError,KeyError,AttributeError,sqlite3.Error) as exc:return ini,f'\nThe extra facts were left out ({type(exc).__name__}); StarStrings itself is complete.'


@_one_writer
def install_latest(data_dir,op=None,drives=None,force=False,extras=None):
    """Check, download, verify and install. One explicit user action (or the opt-in launch auto-install).
    extras(ini bytes) -> (ini bytes, note) may add to the verified pack (text_stats.chosen)."""
    report,state,live=local_status(data_dir,drives)
    if not live:return report
    op=op or opener()
    try:
        release=fetch_release(op)
        if not force and not is_update(release,state) and _sha_file(target_ini(live))==(state.get('installed') or {}).get('sha256'):
            return report+'\nStarStrings is already up to date; nothing changed.'
        ini,build=extract(download(release,op))
        build=build or fetch_build(release,op)
        ini,note=_with_extras(ini,extras)
    except urllib.error.HTTPError as exc:return f'StarStrings download unavailable (HTTP {exc.code}); nothing changed.'
    except (OSError,ValueError) as exc:return f'StarStrings not installed: {exc if isinstance(exc,ValueError) else type(exc).__name__}. Nothing in the game folder changed.'
    try:return install(live,ini,release,data_dir,build)+note
    except PermissionError:
        return 'Windows refused to write to the Star Citizen folder. Close Star Citizen and the RSI Launcher and try again, or check folder permissions.'
    except ValueError as exc:return f'StarStrings not installed: {exc} Nothing in the game folder changed.'
    except OSError as exc:return f'StarStrings install failed ({type(exc).__name__}). If game text looks wrong, use Restore in Diagnostics.'
