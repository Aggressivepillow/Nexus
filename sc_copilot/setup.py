"""Read-only first-run readiness; no download, game access or audio capture."""
from pathlib import Path


def readiness(kb, model, performance, whisper_path, monitor_active):
    with kb.connect() as db:
        count=db.execute('SELECT count(*) FROM records').fetchone()[0]
    from .core import validate_local_model
    from .intelligence import preferences
    p=preferences(kb)
    try:validate_local_model(model);valid_model=True
    except ValueError:valid_model=False
    workload=p.get('workload','manual')
    if workload in ('gameplay','desktop'):
        policy=('Managed '+workload+'; verify the detected adapter, local Ollama configuration and installed model inventory. '
                'GPU-binding declaration: '+('present (not independently verified)' if p.get('gpu_bound')=='on' else 'not confirmed')+'.')
    else:policy='Manual selection; configured model must be installed for inference.'
    whisper_ready=bool(whisper_path) and all((Path(whisper_path).expanduser()/name).is_file() for name in ('model.bin','config.json','tokenizer.json','preprocessor_config.json'))
    return [('Knowledge', f'{count:,} local records' if count else 'Import a trusted snapshot in Diagnostics; offline answers are limited until imported.'),
            ('AI mode', 'Offline advisors selected' if performance=='offline' else ('Model identifier valid; use Check selected local model to verify installation.' if valid_model else 'Invalid model identifier; correct Settings.')),
            ('Saved model policy',policy),
            ('Local inference verification','No model loaded by this checklist. Confirm Ollama cloud is disabled, then run local diagnostics outside gameplay.'),
            ('Whisper (optional)', 'Required local files present; microphone and inference not tested.' if whisper_ready else 'No complete local model folder selected; text input still works.'),
            ('Game monitoring (optional)', 'Monitor enabled; observed log markers only.' if monitor_active else 'Disabled; use Find game log or Select log only if desired.'),
            ('Privacy', 'No automatic downloads, audio capture, game controls or cloud AI during setup.')]
