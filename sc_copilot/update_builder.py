"""Offline CLI: compare trusted full snapshots and export a category update."""
import argparse
import json
import tempfile
from pathlib import Path
from .core import Knowledge
from .delta import generate_delta
from .release import import_verified_snapshot


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline'); parser.add_argument('baseline_sha256')
    parser.add_argument('updated'); parser.add_argument('updated_sha256'); parser.add_argument('output')
    args=parser.parse_args(argv)
    output=Path(args.output).resolve()
    if output in (Path(args.baseline).resolve(),Path(args.updated).resolve()):
        parser.error('Output cannot replace either input snapshot.')
    if output.exists(): parser.error('Output exists; choose a new filename.')
    with tempfile.TemporaryDirectory() as directory:
        base=Knowledge(Path(directory)/'base.sqlite'); updated=Knowledge(Path(directory)/'updated.sqlite')
        import_verified_snapshot(base,args.baseline,args.baseline_sha256)
        import_verified_snapshot(updated,args.updated,args.updated_sha256)
        result=generate_delta(base,updated,output)
    print(json.dumps(result or {'status':'no changes'},indent=2))
    return 0

if __name__=='__main__': raise SystemExit(main())
