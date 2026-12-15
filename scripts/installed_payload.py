"""CI integrity gate before launching a freshly installed executable.

Checks every packaged file, rejects links and reparse points in either tree.
Additional installer-managed or historical files are not authenticated by this check.
"""
import argparse
from .artifact_manifest import inventory

def verify_payload(package,installed):
    expected=inventory(package)['files']
    observed=inventory(installed)['files']
    missing=set(expected)-set(observed)
    changed={name for name in expected.keys() & observed.keys() if expected[name]!=observed[name]}
    if missing or changed:
        raise ValueError(f'Installed payload mismatch: {len(missing)} missing, {len(changed)} changed files.')
    return len(expected)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('package')
    p.add_argument('installed')
    args=p.parse_args()
    print(f'Installed payload: {verify_payload(args.package,args.installed)} packaged files matched.')
