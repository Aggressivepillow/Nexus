"""Find, download, check and start a newer Nexus installer (owner decision 2026-12-23). Nothing is installed without the player's click.

Where from: the releases of this project's own public GitHub repository, nowhere else. The Windows workflow publishes the installer it has just
tested there. Before an installer runs, all of this must hold: the release is final and newer than this version; the file has the expected name and
was uploaded by GitHub's build robot, not by hand; it came from GitHub's own hosts over HTTPS; and its size and SHA-256 match what GitHub reports.
The SHA-256 is computed again right before the start. This catches a damaged or swapped download. It does not protect against someone who has
taken over the GitHub account, because the installer is not signed with a certificate.

The installer runs after Nexus has closed, waits until its files are free, and starts Nexus again. It never touches the data folder.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .kokoro_setup import allowed_url,opener
from .release import RELEASE_PAGE,RELEASE_URL,VERSION,version_tuple

ASSET_URL=RELEASE_PAGE+'/download/v{version}/{name}'
NAME='Nexus-Setup-{version}.exe'
BUILDER='github-actions[bot]'
SUBDIR='updates'
PENDING='pending.json'
CHUNK=1024*1024
MIN_SIZE=1024*1024
MAX_SIZE=1024*CHUNK
MAX_REDIRECTS=3
STOPPED='The update was stopped. Nothing was changed.'
FLAGS=('/SILENT','/SUPPRESSMSGBOXES','/NORESTART','/NOCANCEL','/SP-','/NEXUSUPDATE=1')


@dataclass(frozen=True)
class Offer:
    version:str
    size:int
    sha256:str
    @property
    def name(self):return NAME.format(version=self.version)
    @property
    def url(self):return ASSET_URL.format(version=self.version,name=self.name)


def offer(payload,current=VERSION):
    """The newer installer in GitHub's answer about the latest release, or None when this version is up to date. ValueError when it can't be trusted."""
    if not isinstance(payload,dict) or payload.get('draft') or payload.get('prerelease'):raise ValueError('GitHub gave no finished release.')
    tag=payload.get('tag_name')
    if not isinstance(tag,str):raise ValueError('The release has no version.')
    numbers=version_tuple(tag)
    if numbers<=version_tuple(current):return None
    version='.'.join(map(str,numbers));name=NAME.format(version=version);assets=payload.get('assets')
    found=[a for a in assets if isinstance(a,dict) and a.get('name')==name] if isinstance(assets,list) else []
    if len(found)!=1:raise ValueError(f'Nexus {version} has no installer yet.')
    asset=found[0];size=asset.get('size');digest=asset.get('digest');uploader=asset.get('uploader')
    if asset.get('state')!='uploaded' or type(size) is not int or not MIN_SIZE<=size<=MAX_SIZE:raise ValueError('The installer on GitHub is incomplete.')
    if not isinstance(uploader,dict) or uploader.get('login')!=BUILDER:raise ValueError("The installer on GitHub did not come from Nexus's own build.")
    match=re.fullmatch(r'sha256:([0-9a-f]{64})',digest) if isinstance(digest,str) else None
    if not match:raise ValueError('GitHub gave no checksum for the installer.')
    return Offer(version,size,match[1])


def check(op=None):
    """(Offer or None, a line for the player). One GET without any personal data."""
    from .core import strict_small_json
    request=urllib.request.Request(RELEASE_URL,headers={'Accept':'application/vnd.github+json','User-Agent':'Nexus/'+VERSION})
    try:
        with (op or opener()).open(request,timeout=10) as response:data=response.read(CHUNK+1)
        if len(data)>CHUNK:raise ValueError('The answer from GitHub was too long.')
        found=offer(strict_small_json(data.decode('utf-8')))
    except urllib.error.HTTPError as exc:
        return None,'No version of Nexus is published on GitHub yet.' if exc.code==404 else f'Could not check for a new version (HTTP {exc.code}).'
    except UnicodeDecodeError:return None,'Could not check for a new version: the answer from GitHub was not readable.'
    except ValueError as exc:return None,f'Could not check for a new version: {str(exc)[:200]}'
    except (OSError,TypeError) as exc:return None,f'Could not check for a new version ({type(exc).__name__}).'
    return found,f'Nexus {found.version} is ready to download. You have {VERSION}.' if found else f'You have the newest version ({VERSION}).'


def folder(data_dir):return Path(data_dir)/SUBDIR


def genuine(path,found):
    """True when the file is exactly the installer GitHub described."""
    path=Path(path)
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size!=found.size:return False
        digest=hashlib.sha256()
        with path.open('rb') as source:
            for chunk in iter(lambda:source.read(CHUNK),b''):digest.update(chunk)
    except OSError:return False
    return digest.hexdigest()==found.sha256


def _fetch(op,url,dest,size,report,cancel):
    for _ in range(MAX_REDIRECTS+1):
        if not allowed_url(url):raise ValueError('the download was sent to an unexpected address')
        try:response=op.open(urllib.request.Request(url,headers={'User-Agent':'Nexus/'+VERSION}),timeout=30)
        except urllib.error.HTTPError as exc:
            location=exc.headers.get('Location','') if exc.headers else ''
            if exc.code not in (301,302,303,307,308) or not location:raise ValueError(f'GitHub answered with HTTP {exc.code}') from None
            url=urllib.parse.urljoin(url,location);continue
        total=0
        with response,open(dest,'wb') as out:
            while chunk:=response.read(CHUNK):
                if cancel is not None and cancel.is_set():raise ValueError('it was stopped')
                total+=len(chunk)
                if total>size:raise ValueError('the file is larger than GitHub said')
                out.write(chunk)
                if report:report(str(total*100//size))
        return
    raise ValueError('the download was passed on too many times')


def download(data_dir,found,op=None,report=None,cancel=None):
    """Put the checked installer in DATA/updates and return its path. A checked copy that is already there is used again."""
    home=folder(data_dir);final=home/found.name;partial=home/(found.name+'.partial')
    if genuine(final,found):return final
    if home.is_symlink():raise ValueError('the updates folder is a link')
    shutil.rmtree(home,ignore_errors=True);home.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(home).free<found.size*6:raise ValueError('there is not enough free disk space')      # the download and the unpacked program
    try:
        _fetch(op or opener(),found.url,partial,found.size,report,cancel)
        if not genuine(partial,found):raise ValueError('the file does not match its checksum, so it was thrown away')
        partial.replace(final)
    except BaseException:
        partial.unlink(missing_ok=True);raise
    return final


def run(data_dir,found,op=None,report=None,cancel=None):
    """For the worker: '' when the installer is ready, else why not."""
    try:download(data_dir,found,op,report,cancel)
    except ValueError as exc:return f'The download did not work: {exc}. Nothing was changed.'
    except OSError as exc:return f'The download did not work ({type(exc).__name__}). Nothing was changed.'
    return STOPPED if cancel is not None and cancel.is_set() else ''      # Stop also counts while the finished file is being checked


def installed_folder():
    """The folder the installer made, or None for a copy that can't be updated in place (run from source, or unpacked by hand)."""
    if os.name!='nt' or not getattr(sys,'frozen',False):return None
    home=Path(sys.executable).parent
    return home if (home/'unins000.exe').is_file() else None


def command(installer,target,log):
    return [str(installer),*FLAGS,f'/LOG={log}',f'/DIR={target}']


def clean_environment(environment):
    """Without what PyInstaller sets for this process, which would confuse the new Nexus.exe the installer starts."""
    return {k:v for k,v in environment.items() if not k.upper().startswith(('_PYI','_MEI'))}


def start(data_dir,found,target,popen=subprocess.Popen):
    """Check the installer once more and start it. Called when Nexus is about to end. Returns '' or why it was not started."""
    home=folder(data_dir);installer=home/found.name
    if version_tuple(found.version)<=version_tuple(VERSION):return 'It is not newer than this version.'
    if not genuine(installer,found):
        installer.unlink(missing_ok=True);return 'The downloaded file changed on disk, so it was not used.'
    try:
        (home/PENDING).write_text(json.dumps({'version':found.version}),encoding='utf-8')
        if os.name=='nt':
            import ctypes
            ctypes.windll.kernel32.SetDllDirectoryW(None)      # the installer must not load libraries from the folder it replaces
        popen(command(installer,target,home/'install.log'),env=clean_environment(os.environ),cwd=tempfile.gettempdir(),close_fds=True)
    except OSError as exc:
        (home/PENDING).unlink(missing_ok=True);return f'Windows did not start it ({type(exc).__name__}).'
    return ''


def outcome(data_dir,current=VERSION):
    """After a start: (True, version) when the last update arrived, (False, version) when it did not finish, None when there was none. Told once."""
    path=folder(data_dir)/PENDING
    try:
        with path.open('rb') as source:raw=source.read(1000)
        version=json.loads(raw)['version'];arrived=version_tuple(version)<=version_tuple(current)
    except (OSError,ValueError,KeyError,TypeError):return None
    path.unlink(missing_ok=True)
    return arrived,version


def tidy(data_dir,current=VERSION):
    """Remove installers that are no longer newer than this version. One that is still closing is left for next time."""
    home=folder(data_dir)
    if home.is_symlink() or not home.is_dir():return
    for path in home.iterdir():
        match=re.fullmatch(r'Nexus-Setup-(\d+\.\d+\.\d+)\.exe(\.partial)?',path.name)
        if match and (match[2] or version_tuple(match[1])<=version_tuple(current)):
            try:path.unlink()
            except OSError:pass
