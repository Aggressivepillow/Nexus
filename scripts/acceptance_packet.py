"""Create an unexecuted acceptance worksheet; never infer user or hardware acceptance."""
import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

EXPECTED={'Implemented':27,'Desktop equivalent':9,'Partial':53,'Gated / deferred':6}
IDS=[f'F{i:03d}' for i in range(1,96)]

def rows(text):
    return [line.strip().strip('|').split('|') for line in text.splitlines()
            if re.match(r'^\| F\d{3} \|',line)]

def make_packet(matrix,closure,commit,run):
    if not re.fullmatch(r'[0-9a-f]{40}',commit) or not re.fullmatch(r'[1-9][0-9]{0,19}',run):
        raise ValueError('Expected full build commit SHA and workflow run ID.')
    requirements=[[v.strip() for v in row] for row in rows(matrix)]
    if any(len(row)!=4 or not all(row) for row in requirements) or [r[0] for r in requirements]!=IDS:
        raise ValueError('Expected all 95 original requirements in order, with nonempty fields.')
    counts=Counter(r[2] for r in requirements)
    if counts!=EXPECTED:raise ValueError('Unexpected status totals; review classification changes explicitly.')
    gates={}
    for row in rows(closure):
        fields=[v.strip() for v in row]
        if len(fields) not in (2,3) or not all(fields) or fields[0] in gates:raise ValueError('Invalid or duplicate closure row.')
        gates[fields[0]]=fields[1:]
    if set(gates)!={r[0] for r in requirements if r[2] in ('Partial','Gated / deferred')}:
        raise ValueError('Closure criteria do not match open requirement IDs.')
    entries=[]
    for ident,requirement,status,evidence in requirements:
        gate=gates.get(ident)
        entries.append({'id':ident,'requirement':requirement,'implementation_status':status,
                        'source_evidence_and_limits':evidence,
                        'acceptance_criterion':gate[0] if gate else 'Exercise the documented supported behavior on the intended Windows system; verify expected output and record limitations.',
                        'required_evidence':gate[1] if gate and len(gate)==2 else 'Record actual observations and applicable blockers; do not exercise deferred game controls.',
                        'result':'deferred' if status=='Gated / deferred' else 'not_run',
                        'observations':'','evidence_reference':''})
    return {'format':'sc-copilot-personal-acceptance-v1','commit':commit,'workflow_run':run,
            'matrix_sha256':hashlib.sha256(matrix.encode('utf-8')).hexdigest(),
            'closure_sha256':hashlib.sha256(closure.encode('utf-8')).hexdigest(),
            'implementation_counts':dict(counts),'personal_acceptance_passed':0,
            'scope':'Unexecuted worksheet. Source classifications and CI success are not personal acceptance. Keep filled evidence private; redact account, player and log identifiers. Do not enable deferred game automation.',
            'requirements':entries}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--commit',required=True);parser.add_argument('--run',required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();root=Path(__file__).resolve().parents[1]/'docs'
    packet=make_packet((root/'FEATURE-ACCEPTANCE.md').read_text(encoding='utf-8'),
                       (root/'FEATURE-CLOSURE.md').read_text(encoding='utf-8'),args.commit,args.run)
    with args.output.open('x',encoding='utf-8') as f:json.dump(packet,f,indent=2,ensure_ascii=False)
    print('Acceptance worksheet: 95 requirements; 89 not run, 6 deferred; no personal passes claimed.')

if __name__=='__main__':main()
