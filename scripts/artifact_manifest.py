"""Generate or verify an exact file manifest for an unsigned preview artifact."""
import argparse
import hashlib
import json
import os
from pathlib import Path

NAME='artifact-manifest.json'
MAX_FILES=20000
MAX_BYTES=8*1024**3


def inventory(root):
    root=Path(root).resolve()
    if not root.is_dir():raise ValueError('Artifact directory required.')
    result={};total=0
    for directory,dirs,files in os.walk(root,followlinks=False):
        for name in dirs+files:
            path=Path(directory)/name
            if path.is_symlink() or getattr(path.lstat(),'st_file_attributes',0)&0x400:
                raise ValueError('Artifact links and reparse points are not allowed.')
        for name in sorted(files):
            path=Path(directory)/name;relative=path.relative_to(root).as_posix()
            if relative==NAME:continue
            if not path.is_file():raise ValueError('Artifact must contain regular files only.')
            if len(result)>=MAX_FILES:raise ValueError('Artifact file count exceeded.')
            digest=hashlib.sha256();size=0
            with path.open('rb') as source:
                for block in iter(lambda:source.read(1024**2),b''):
                    size+=len(block);total+=len(block)
                    if total>MAX_BYTES:raise ValueError('Artifact byte limit exceeded.')
                    digest.update(block)
            result[relative]={'size':size,'sha256':digest.hexdigest()}
    if not result:raise ValueError('Empty artifact.')
    return {'format':'sc-copilot-artifact-v1','files':dict(sorted(result.items()))}


def create(root):
    root=Path(root)
    payload=inventory(root)
    with (root/NAME).open('x',encoding='utf-8') as out:json.dump(payload,out,indent=2)
    return len(payload['files'])


def verify(root):
    root=Path(root);path=root/NAME
    if path.is_symlink() or getattr(path.lstat(),'st_file_attributes',0)&0x400:
        raise ValueError('Manifest must not be a link.')
    with path.open('rb') as source:raw=source.read(16*1024**2+1)
    if len(raw)>16*1024**2:raise ValueError('Manifest exceeds size limit.')
    expected=json.loads(raw)
    # Never dereference paths supplied by the manifest. Compare to independently
    # enumerated file paths and hashes; additions and omissions are rejected.
    observed=inventory(root)
    if expected!=observed:raise ValueError('Artifact manifest mismatch.')
    return len(observed['files'])


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('operation',choices=('create','verify'))
    parser.add_argument('root')
    args=parser.parse_args()
    count=(create if args.operation=='create' else verify)(args.root)
    print(f'{args.operation}: {count} artifact files. Hash integrity only; no publisher authentication.')
