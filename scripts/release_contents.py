"""Release gate: stop when a file of a user, or a secret, is about to be packed into the public installer.

`python scripts/release_contents.py dist/Nexus`. The build starts from a clean checkout, so nothing of the kind should ever be there; this checks it.
"""
import re
import sys
from pathlib import Path

NAMES=re.compile(r'(?i)(.*\.sqlite[^/]*|\.env(\..+)?|.*\.(log|pid|pfx|p12|key)|desktop-settings\.json|memory\.json|money_log\.json|session_(log|memory)\.json|own_phrases\.json|sun_sightings\.json'
                 r'|chatgpt-signin\.json|knowledge-sync\.ini|release-check\.ini|window\.ini|hangar_inventory\.json|custom_keybinds\.json|reputation\.json|claim_timers\.json|sc_absolute_complete_kb\.json|nexus\.lock)')
FOLDERS={'portraits','own_voices','sounds','reports'}      # data folders of Nexus; a library's own folder of that name is deeper down
SECRETS=re.compile(rb'gh[pousr]_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{60}|sk-(?:proj-)?[A-Za-z0-9_-]{40}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----\s+[A-Za-z0-9+/=]{40}')
HOMES=re.compile(rb'(?i)[a-z]:[\\/]users[\\/]([a-z0-9 ._-]{1,40})[\\/]')
CHUNK=8*1024*1024
OVERLAP=4096


def scan(path):
    """(has a secret, user folder names mentioned) of one file."""
    secret=False;homes=set();tail=b''
    with path.open('rb') as source:
        while chunk:=source.read(CHUNK):
            block=tail+chunk;secret=secret or bool(SECRETS.search(block));homes.update(m.decode().lower() for m in HOMES.findall(block));tail=block[-OVERLAP:]
    return secret,homes


def review(root):
    root=Path(root);problems=[];homes={}
    for path in sorted(p for p in root.rglob('*') if p.is_file()):
        name=path.relative_to(root);parts=name.parts
        if NAMES.fullmatch(path.name) or len(parts)>1 and parts[0].casefold() in FOLDERS:problems.append(f'{name.as_posix()}: looks like user data')
        secret,found=scan(path)
        if secret:problems.append(f'{name.as_posix()}: contains something that looks like a secret')
        for home in found:homes.setdefault(home,name.as_posix())
    return problems,homes


def main(argv):
    if len(argv)!=1 or not Path(argv[0]).is_dir():raise SystemExit('Usage: release_contents.py <folder>')
    problems,homes=review(argv[0])
    for line in problems:print(line)
    print('Windows user folders mentioned in the files:',', '.join(f'{home} ({name})' for home,name in sorted(homes.items())) or 'none')
    print(f'Release contents: {len(problems)} problems.')
    return 1 if problems else 0


if __name__=='__main__':raise SystemExit(main(sys.argv[1:]))
