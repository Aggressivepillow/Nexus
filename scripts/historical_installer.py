"""Verify only the historical installer inputs used by the upgrade gate.

The files come from the pinned GitHub workflow run, kept in the release upgrade-test-0.8.0 (SHA-256 in windows.yml).
This is deliberately not a full portable artifact verification or signature check.
"""
import argparse
import hashlib
import json
from pathlib import Path
from .artifact_manifest import checked_root,unique_keys,MAX_MANIFEST,MAX_BYTES

COMMIT='519992be05f5ba34a7ce04e0d42e54e63ef0a397'
RUN='49207924014'
INSTALLER='installer/SC-CoPilot-Setup-0.8.0.exe'
INFO='installer/build-info.json'

def regular(path):
    if path.is_symlink() or getattr(path.lstat(),'st_file_attributes',0)&0x400 or not path.is_file():
        raise ValueError('Expected regular historical artifact file.')
    return path

def read_json(path,limit):
    with regular(path).open('rb') as f:raw=f.read(limit+1)
    if len(raw)>limit:raise ValueError('Historical metadata too large.')
    return json.loads(raw.decode('utf-8-sig'),object_pairs_hook=unique_keys)

def verify_installer(root):
    root=checked_root(root)
    checked_root(root/'installer')
    manifest=read_json(root/'artifact-manifest.json',MAX_MANIFEST)
    if not isinstance(manifest,dict) or manifest.get('format')!='sc-copilot-artifact-v1' or not isinstance(manifest.get('files'),dict):
        raise ValueError('Invalid historical manifest.')
    for relative in (INFO,INSTALLER):
        expected=manifest['files'].get(relative)
        path=regular(root/relative)
        if not isinstance(expected,dict) or set(expected)!={'size','sha256'} or type(expected['size']) is not int or not 0<expected['size']<=MAX_BYTES:
            raise ValueError('Missing or invalid historical file entry.')
        if path.stat().st_size!=expected['size']:raise ValueError('Historical file size mismatch: '+relative)
        digest=hashlib.sha256();total=0
        with path.open('rb') as f:
            for chunk in iter(lambda:f.read(1024**2),b''):
                total+=len(chunk)
                if total>expected['size']:raise ValueError('Historical file changed during verification.')
                digest.update(chunk)
        if total!=expected['size'] or digest.hexdigest()!=expected['sha256']:
            raise ValueError('Historical file digest mismatch: '+relative)
    info=read_json(root/INFO,65536)
    if not isinstance(info,dict) or info.get('commit')!=COMMIT or str(info.get('run_id'))!=RUN or info.get('version')!='0.8.0':
        raise ValueError('Unexpected historical build identity.')
    return root/INSTALLER

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root')
    args=parser.parse_args()
    verify_installer(args.root)
    print('Historical installer and build metadata matched pinned run and manifest entries. Portable tree not verified.')
