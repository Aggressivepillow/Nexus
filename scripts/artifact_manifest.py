"""Generate or verify an exact file manifest for an unsigned preview artifact."""
import argparse
import hashlib
import json
import os
from pathlib import Path

NAME='artifact-manifest.json'
MAX_FILES=20000
MAX_BYTES=8*1024**3
MAX_MANIFEST=16*1024**2


def checked_root(root):
    root=Path(root)
    if root.is_symlink() or getattr(root.lstat(),'st_file_attributes',0)&0x400 or not root.is_dir():
        raise ValueError('Artifact root must be a regular directory, not a link or reparse point.')
    return root.resolve()


def walk_error(exc):
    raise exc


def unique_keys(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValueError('Duplicate manifest key.')
        result[key]=value
    return result


def inventory(root):
    root=checked_root(root)
    result={};total=0;seen=set()
    for directory,dirs,files in os.walk(root,followlinks=False,onerror=walk_error):
        for name in dirs+files:
            path=Path(directory)/name
            if path.is_symlink() or getattr(path.lstat(),'st_file_attributes',0)&0x400:
                raise ValueError('Artifact links and reparse points are not allowed.')
        for name in sorted(files):
            path=Path(directory)/name;relative=path.relative_to(root).as_posix()
            if relative==NAME:continue
            folded=relative.casefold()
            if folded in seen:raise ValueError('Ambiguous case-insensitive artifact path.')
            seen.add(folded)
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
    root=checked_root(root)
    payload=inventory(root)
    raw=json.dumps(payload,indent=2).encode('utf-8')
    if len(raw)>MAX_MANIFEST:raise ValueError('Manifest exceeds size limit.')
    with (root/NAME).open('xb') as out:out.write(raw)
    return len(payload['files'])


def verify(root):
    root=checked_root(root);path=root/NAME
    if path.is_symlink() or getattr(path.lstat(),'st_file_attributes',0)&0x400:
        raise ValueError('Manifest must not be a link.')
    with path.open('rb') as source:raw=source.read(MAX_MANIFEST+1)
    if len(raw)>MAX_MANIFEST:raise ValueError('Manifest exceeds size limit.')
    try:expected=json.loads(raw,object_pairs_hook=unique_keys)
    except RecursionError as exc:raise ValueError('Invalid manifest nesting.') from exc
    if not isinstance(expected,dict) or set(expected)!={'format','files'} or expected['format']!='sc-copilot-artifact-v1' or not isinstance(expected['files'],dict) or not 1<=len(expected['files'])<=MAX_FILES:
        raise ValueError('Invalid artifact manifest schema.')
    import re
    for entry in expected['files'].values():
        if not isinstance(entry,dict) or set(entry)!={'size','sha256'} or type(entry['size']) is not int or not 0<=entry['size']<=MAX_BYTES or not isinstance(entry['sha256'],str) or not re.fullmatch(r'[0-9a-f]{64}',entry['sha256']):
            raise ValueError('Invalid artifact manifest file entry.')
    # Never dereference paths supplied by the manifest. Compare to independently
    # enumerated file paths and hashes; additions and omissions are rejected.
    observed=inventory(root)
    if expected!=observed:
        if isinstance(expected,dict) and isinstance(expected.get('files'),dict):
            old=expected['files'];new=observed['files']
            missing=set(old)-set(new);extra=set(new)-set(old)
            changed={k for k in old.keys() & new.keys() if old[k]!=new[k]}
            # Only counts; do not print untrusted manifest paths.
            raise ValueError(f'Artifact manifest mismatch: {len(missing)} missing, {len(extra)} extra, {len(changed)} changed files; metadata may also differ.')
        raise ValueError('Artifact manifest mismatch.')
    return len(observed['files'])


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('operation',choices=('create','verify'))
    parser.add_argument('root')
    args=parser.parse_args()
    count=(create if args.operation=='create' else verify)(args.root)
    print(f'{args.operation}: {count} artifact files. Hash integrity only; no publisher authentication.')
