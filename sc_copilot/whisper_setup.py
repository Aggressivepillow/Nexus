"""Download a small English faster-whisper model into the Nexus data folder, on explicit request only.

Source: the CTranslate2 conversions that faster-whisper itself uses (``faster_whisper.utils._MODELS``), published
by Systran on Hugging Face, e.g. https://huggingface.co/Systran/faster-whisper-base.en. Each repo holds
``config.json``, ``model.bin``, ``tokenizer.json`` and ``vocabulary.txt``; base/small have no
``preprocessor_config.json`` (faster-whisper then uses its built-in 80-mel defaults).

Network is explicit: one HTTPS GET per file from huggingface.co, which redirects ``model.bin`` to Hugging Face's own
storage hosts. No proxy, HTTPS only, size caps, and ``model.bin`` must match a pinned SHA-256. Files go to a
``.partial`` folder that is renamed into place only after every check passes, so a failed download never leaves a
folder that looks complete.
"""
import hashlib
import json
import shutil
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE_URL='https://huggingface.co/{repo}/resolve/{revision}/{name}'
# Each repo is pinned to one revision, so none of its files can change under a released Nexus.
# sha256 is the Git LFS object id of model.bin at that revision.
MODELS={
    'base.en':dict(repo='Systran/faster-whisper-base.en',size_mb=145,revision='3d3d5dee26484f91867d81cb899cfcf72b96be6c',
                   sha256='2a166925539a16005f14ff328359f9b9adb9dc4fb631bb3b227526862e93e2ef',
                   note='145 MB, fast; recommended for voice commands'),
    'small.en':dict(repo='Systran/faster-whisper-small.en',size_mb=484,revision='d1d751a5f8271d482d14ca55d9e2deeebbae577f',
                    sha256='62b2a45b05ee59acb4a5341b33ee35e041395d378d418a18acfe4c9e768ee37a',
                    note='484 MB, more accurate, slower on CPU'),
}
DEFAULT='base.en'
FILES=(('config.json',64*1024),('tokenizer.json',8*1024*1024),('vocabulary.txt',2*1024*1024),('model.bin',600*1024*1024))
JSON_FILES=('config.json','tokenizer.json')
CHUNK=1024*1024
SUBDIR='whisper'
MAX_REDIRECTS=3


def _agent():
    from .release import VERSION
    return 'Nexus/'+VERSION


def opener():
    from .core import NoRedirect
    return urllib.request.build_opener(NoRedirect(),urllib.request.ProxyHandler({}))


def allowed_url(url):
    """huggingface.co and its own storage hosts (*.huggingface.co, *.hf.co), HTTPS, default port, no credentials."""
    try:p=urllib.parse.urlsplit(url)
    except ValueError:return False
    host=(p.hostname or '').lower()
    ok_host=host=='huggingface.co' or host.endswith('.huggingface.co') or host.endswith('.hf.co')
    try:port=p.port
    except ValueError:return False
    return (p.scheme=='https' and ok_host and port is None and not p.username and not p.password
            and not any(c in url for c in ' \\\r\n\t'))


def target(data_dir,name):
    if name not in MODELS:raise ValueError('Unknown Whisper model.')
    return Path(data_dir)/SUBDIR/name


def _fetch(op,url,dest,limit,report=None,label='',cancel=None,what='Whisper'):
    """Stream one file to dest, following up to MAX_REDIRECTS redirects to allowed hosts. Returns (bytes, sha256)."""
    for _ in range(MAX_REDIRECTS+1):
        if not allowed_url(url):raise ValueError(f'{what} download redirected to an unexpected host.')
        req=urllib.request.Request(url,headers={'User-Agent':_agent()})
        try:response=op.open(req,timeout=30)
        except urllib.error.HTTPError as exc:
            if exc.code not in (301,302,303,307,308):raise ValueError(f'{what} download failed (HTTP {exc.code}).') from None
            location=exc.headers.get('Location','') if exc.headers else ''
            if not location:raise ValueError(f'{what} download redirect had no address.') from None
            url=urllib.parse.urljoin(url,location);continue
        digest=hashlib.sha256();total=0;step=0
        with response,open(dest,'wb') as out:
            while True:
                chunk=response.read(CHUNK)
                if not chunk:break
                if cancel is not None and cancel.is_set():raise ValueError(f'{what} download cancelled.')
                total+=len(chunk)
                if total>limit:raise ValueError(f'{what} {label} is larger than expected.')
                digest.update(chunk);out.write(chunk)
                if report and total//(25*CHUNK)>step:
                    step=total//(25*CHUNK);report(f'Downloading {what} {label}: {total//CHUNK} MB')
        return total,digest.hexdigest()
    raise ValueError(f'Too many redirects for the {what} download.')


def download(data_dir,name=DEFAULT,op=None,report=None,cancel=None):
    """Download one model into DATA/whisper/<name>. Returns the final folder path."""
    spec=MODELS.get(name)
    if spec is None:raise ValueError('Unknown Whisper model.')
    final=target(data_dir,name);partial=final.with_name(name+'.partial')
    op=op or opener()
    shutil.rmtree(partial,ignore_errors=True);partial.mkdir(parents=True)
    try:
        for file,limit in FILES:
            if report:report(f'Downloading Whisper {name}: {file}')
            size,sha=_fetch(op,BASE_URL.format(repo=spec['repo'],revision=spec['revision'],name=file),partial/file,limit,report,file,cancel)
            if size==0:raise ValueError(f'Whisper {file} download was empty.')
            if file=='model.bin' and sha!=spec['sha256']:raise ValueError('Whisper model.bin failed its SHA-256 check.')
            if file in JSON_FILES:
                try:value=json.loads((partial/file).read_text(encoding='utf-8'))
                except (UnicodeDecodeError,ValueError):raise ValueError(f'Whisper {file} is not valid JSON.') from None
                if not isinstance(value,dict):raise ValueError(f'Whisper {file} is not a JSON object.')
        if final.exists():shutil.rmtree(final)
        partial.rename(final)
    except BaseException:
        shutil.rmtree(partial,ignore_errors=True);raise
    return final


def installed(data_dir):
    """Names of models already downloaded into the data folder."""
    from .setup import WHISPER_FILES
    out=[]
    for name in MODELS:
        root=target(data_dir,name)
        try:
            if all((root/f).is_file() and (root/f).stat().st_size>0 for f in WHISPER_FILES):out.append(name)
        except OSError:continue
    return out


def describe(name):
    spec=MODELS[name];return f"{name} ({spec['note']})"


def run(data_dir,name=DEFAULT,op=None,report=None,cancel=None):
    """Worker entry: returns a one-line result for the UI, never raises for expected failures."""
    try:path=download(data_dir,name,op,report,cancel)
    except (OSError,ValueError) as exc:
        return f'Whisper download failed: {exc if isinstance(exc,ValueError) else type(exc).__name__}. Nothing was changed.'
    return f'WHISPER_OK {path}'
