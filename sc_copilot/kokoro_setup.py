"""Download the Kokoro-82M voice files into the Nexus data folder, on an explicit button press only.

Source: the ONNX export published with kokoro-onnx (https://github.com/thewh1teagle/kokoro-onnx, release
``model-files-v1.0``). Kokoro-82M weights are Apache-2.0. Two files: the fp16 model (about 170 MB, near full quality,
faster on CPU than fp32) and the voice style pack. Both must match SHA-256 values pinned here (taken from the release
files on 2026-12-20). HTTPS only, no proxy, GitHub hosts only, size caps, and a ``.partial`` folder that is renamed
into place only after every check passes.
"""
import hashlib
import shutil
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE_URL='https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/{name}'
MODEL='kokoro-v1.0.fp16.onnx'
VOICES='voices-v1.0.bin'
FILES={MODEL:dict(sha256='c1610a859f3bdea01107e73e50100685af38fff88f5cd8e5c56df109ec880204',size=177464787),
       VOICES:dict(sha256='bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d',size=28214398)}
SUBDIR='kokoro'
CHUNK=1024*1024
MAX_REDIRECTS=3
HOSTS=('github.com','release-assets.githubusercontent.com','objects.githubusercontent.com')
SIZE_MB=sum(spec['size'] for spec in FILES.values())//(1024*1024)


def allowed_url(url):
    try:p=urllib.parse.urlsplit(url)
    except ValueError:return False
    try:port=p.port
    except ValueError:return False
    return (p.scheme=='https' and (p.hostname or '').lower() in HOSTS and port is None and not p.username and not p.password
            and not any(c in url for c in ' \\\r\n\t'))


def opener():
    from .core import NoRedirect
    return urllib.request.build_opener(NoRedirect(),urllib.request.ProxyHandler({}))


def target(data_dir):
    return Path(data_dir)/SUBDIR


def installed(folder):
    """True when folder holds both voice files at their expected sizes (hashes were checked at download)."""
    try:folder=Path(folder)
    except TypeError:return False
    try:return all((folder/name).is_file() and (folder/name).stat().st_size==spec['size'] for name,spec in FILES.items())
    except OSError:return False


def _fetch(op,url,dest,spec,report=None,cancel=None):
    for _ in range(MAX_REDIRECTS+1):
        if not allowed_url(url):raise ValueError('Kokoro download redirected to an unexpected host.')
        req=urllib.request.Request(url,headers={'User-Agent':'Nexus'})
        try:response=op.open(req,timeout=30)
        except urllib.error.HTTPError as exc:
            if exc.code not in (301,302,303,307,308):raise ValueError(f'Kokoro download failed (HTTP {exc.code}).') from None
            location=exc.headers.get('Location','') if exc.headers else ''
            if not location:raise ValueError('Kokoro download redirect had no address.') from None
            url=urllib.parse.urljoin(url,location);continue
        digest=hashlib.sha256();total=0;step=0
        with response,open(dest,'wb') as out:
            while True:
                chunk=response.read(CHUNK)
                if not chunk:break
                if cancel is not None and cancel.is_set():raise ValueError('Kokoro download cancelled.')
                total+=len(chunk)
                if total>spec['size']:raise ValueError(f'Kokoro {dest.name} is larger than expected.')
                digest.update(chunk);out.write(chunk)
                if report and total//(25*CHUNK)>step:
                    step=total//(25*CHUNK);report(f'Downloading Kokoro voice: {dest.name} {total//CHUNK} MB')
        if total!=spec['size'] or digest.hexdigest()!=spec['sha256']:raise ValueError(f'Kokoro {dest.name} failed its SHA-256 check.')
        return total
    raise ValueError('Too many redirects for the Kokoro download.')


def download(data_dir,op=None,report=None,cancel=None):
    """Download both files into DATA/kokoro. Returns the folder path."""
    final=target(data_dir);partial=final.with_name(SUBDIR+'.partial')
    op=op or opener()
    shutil.rmtree(partial,ignore_errors=True);partial.mkdir(parents=True)
    try:
        for name,spec in FILES.items():
            if report:report(f'Downloading Kokoro voice: {name}')
            _fetch(op,BASE_URL.format(name=name),partial/name,spec,report,cancel)
        if final.exists():shutil.rmtree(final)
        partial.rename(final)
    except BaseException:
        shutil.rmtree(partial,ignore_errors=True);raise
    return final


def run(data_dir,op=None,report=None,cancel=None):
    """Worker entry: returns a one-line result for the UI, never raises for expected failures."""
    try:path=download(data_dir,op,report,cancel)
    except (OSError,ValueError) as exc:
        return f'Kokoro download failed: {exc if isinstance(exc,ValueError) else type(exc).__name__}. Nothing was changed.'
    return f'KOKORO_OK {path}'
