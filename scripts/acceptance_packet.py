"""Create an unexecuted acceptance worksheet; never infer user or hardware acceptance."""
import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

EXPECTED={'Implemented':25,'Desktop equivalent':8,'Partial':54,'Gated / deferred':2,'Retired':6}
IDS=[f'F{i:03d}' for i in range(1,96)]

# Cross-cutting checks are separate from the original 95 feature IDs.
SYSTEM_GATES=(
    ('S01','Installed application and data preservation','Fresh install, startup, reinstall, upgrade and uninstall using a synthetic or backed-up profile; verify packaged hashes.','Actual Windows observations, artifact digest and backup verification.'),
    ('S02','Voice capture and recognition','Test microphone selection, quiet/gameplay training, wake positive and negative trials, cancellation and review; confirm no unintended submission.','Recognition errors, trial counts, latency and audio routing observations.'),
    ('S03','Local speech playback','Test Windows and configured Piper voices, rate, volume, stop, dialogue and shutdown.','Speaker observations and failure/recovery results.'),
    ('S04','Local model and prompt trust','Run synthetic quality/retrieval diagnostics and adversarial evidence cases using the actual installed model; verify unsupported data stays unknown.','Model name, configuration, diagnostic results and redacted failures.'),
    ('S05','Privacy and recovery','Use a synthetic profile to test private mode, new session, clear, backup and restore; confirm no stale answer is retained.','Before/after database counts, privacy state and restoration evidence.'),
    ('S06','Live provider acquisition','Verify permitted Wiki and UEX responses, patch scope, quotas, error handling, data rights and rollback with reviewed sources.','Dated source evidence, schema, attribution and rollback results.'),
    ('S07','Official game integration boundary','Confirm no game endpoint probe, background log monitor, overlay, keystroke or memory access. Telemetry connects only to 127.0.0.1:2942 with the in-memory passphrase; each game action needs a separate confirmation and blocked ids are refused.','Negative connection tests, a live official telemetry session and confirmed/refused action observations.'),
    ('S08','Personal-only isolation','Confirm peer modules, board exchange, identities and network listeners are absent. Old received rows cannot affect local planning.','Single-machine isolation and local record preservation evidence.'),
    ('S09','Dual GPU and performance','Follow DUAL-AMD-ACCEPTANCE.md; compare idle, Light and Balanced gameplay; verify server adapter mapping independently.','Measured FPS/frame time, RAM, adapter counters, model latency and residency.'),
    ('S10','Resource and shutdown behavior','Exercise bounded display, retention limits, pending maintenance, shutdown during active work and recovery using synthetic data.','Observed responsiveness, cleanup, timings and retained records.'),
    ('S11','Independent security and release trust','Review threat model and dependency report, exercise permitted adversarial tests and explicitly document unsigned publisher status.','Independent findings, unresolved risks and artifact provenance.'),
)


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
                        'acceptance_criterion':gate[0] if gate else ('Confirm the retired feature is absent from the supported runtime.' if status=='Retired' else 'Exercise the documented supported behavior on the intended Windows system; verify expected output and record limitations.'),
                        'required_evidence':gate[1] if gate and len(gate)==2 else 'Record actual observations and applicable blockers; do not exercise deferred game controls.',
                        'result':{'Gated / deferred':'deferred','Retired':'retired'}.get(status,'not_run'),
                        'observations':'','evidence_reference':''})
    return {'format':'sc-copilot-personal-acceptance-v1','scope_override':'Historical feature classifications are retained for traceability. Background log monitoring, overlays, keypress injection and multi-user sharing are retired from the personal-only release (status Retired). Game access is only through the official CIG telemetry API with confirmed actions. S07/S08 replace the corresponding historical acceptance exercises.','commit':commit,'workflow_run':run,
            'matrix_sha256':hashlib.sha256(matrix.encode('utf-8')).hexdigest(),
            'closure_sha256':hashlib.sha256(closure.encode('utf-8')).hexdigest(),
            'implementation_counts':dict(counts),'personal_acceptance_passed':0,
            'scope':'Unexecuted worksheet. Source classifications and CI success are not personal acceptance. Keep filled evidence private; redact account, player and log identifiers. Do not enable deferred game automation.',
            'requirements':entries,
            'system_acceptance':[{'id':ident,'area':area,'criterion':criterion,'required_evidence':evidence,
                                  'result':'not_run','observations':'','evidence_reference':''}
                                 for ident,area,criterion,evidence in SYSTEM_GATES]}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--commit',required=True);parser.add_argument('--run',required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();root=Path(__file__).resolve().parents[1]/'docs'
    packet=make_packet((root/'FEATURE-ACCEPTANCE.md').read_text(encoding='utf-8'),
                       (root/'FEATURE-CLOSURE.md').read_text(encoding='utf-8'),args.commit,args.run)
    with args.output.open('x',encoding='utf-8') as f:json.dump(packet,f,indent=2,ensure_ascii=False)
    results=Counter(r['result'] for r in packet['requirements'])
    print(f"Acceptance worksheet: 95 requirements; {results['not_run']} not run, {results['deferred']} deferred, {results['retired']} retired; 11 separate system checks not run; no personal passes claimed.")

if __name__=='__main__':main()
