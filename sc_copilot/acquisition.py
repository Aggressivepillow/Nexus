"""Explicit HTTPS snapshot acquisition and local model readiness checks."""
import hashlib
import json
import re
import tempfile
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit
from .core import NoRedirect,validate_local_model,strict_small_json
from .release import import_verified_snapshot

LIMIT=512*1024*1024


def download_snapshot(kb,url,expected,*,opener=None,limit=LIMIT,recoverable=False):
    # A trusted hash authenticates bytes only when obtained independently.
    if not isinstance(url,str) or not 1<=len(url)<=4096 or any(c.isspace() or ord(c)<32 or ord(c)==127 for c in url) or '\\' in url:
        raise ValueError('Invalid snapshot URL.')
    parsed=urlsplit(url)
    if parsed.scheme!='https' or not parsed.hostname or parsed.username is not None or parsed.password is not None or parsed.fragment:
        raise ValueError('Enter an HTTPS snapshot URL without credentials or fragment.')
    if parsed.port is not None and not 1<=parsed.port<=65535:
        raise ValueError('Enter an HTTPS snapshot URL without credentials or fragment.')
    suffix=Path(parsed.path).suffix.lower()
    if suffix not in ('.zip','.json'): raise ValueError('URL must point to a .zip or .json snapshot.')
    if not re.fullmatch(r'[0-9a-fA-F]{64}',expected or ''): raise ValueError('Trusted SHA-256 required.')
    opener=opener or urllib.request.build_opener(NoRedirect(),urllib.request.ProxyHandler({}))
    request=urllib.request.Request(url,headers={'User-Agent':'SC-CoPilot/preview','Accept-Encoding':'identity'})
    with tempfile.TemporaryDirectory() as temp:
        path=Path(temp)/('snapshot'+suffix); digest=hashlib.sha256(); total=0
        with opener.open(request,timeout=30) as response, path.open('wb') as target:
            while True:
                block=response.read(1024*1024)
                if not block:break
                total+=len(block)
                if total>limit: raise ValueError('Download exceeds snapshot limit.')
                digest.update(block); target.write(block)
        if digest.hexdigest()!=expected.lower(): raise ValueError('Downloaded snapshot checksum mismatch; no import performed.')
        if recoverable:
            from .snapshot_review import replace
            return replace(kb,path,expected)
        return import_verified_snapshot(kb,path,expected)


def model_readiness(model,*,opener=None):
    validate_local_model(model)
    opener=opener or urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    try:
        with opener.open('http://127.0.0.1:11434/api/tags',timeout=5) as response:
            raw=response.read(1024*1024+1)
        if len(raw)>1024*1024: raise ValueError('Oversized model list.')
        data=strict_small_json(raw.decode('utf-8'))
        if not isinstance(data,dict) or not isinstance(data.get('models'),list) or len(data['models'])>512: raise ValueError('Invalid model list.')
        installed={m.get('name') for m in data['models'] if isinstance(m,dict) and isinstance(m.get('name'),str)}
    except (OSError,ValueError,TypeError):
        return 'Ollama unavailable or model list invalid. Install/start Ollama from its official site; offline advisors remain available.'
    if model in installed or model+':latest' in installed:
        return 'Selected model is installed. Inference must still be tested. Disable Ollama cloud features and verify server configuration separately.'
    return 'Selected model not listed. Review and run: ollama pull '+model+' . No download started.'
