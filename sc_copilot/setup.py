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
    whisper_status=voice_files(whisper_path)
    return [('Knowledge', f'{count:,} local records' if count else 'Use Diagnostics > Acquire initial knowledge / refresh (internet), or Import a trusted snapshot. Offline answers are limited until populated.'),
            ('AI mode', 'Offline advisors selected' if performance=='offline' else ('Model identifier valid; use Check selected local model to verify installation.' if valid_model else 'Invalid model identifier; correct Settings.')),
            ('Saved model policy',policy),
            ('Local inference verification','No model loaded by this checklist. Confirm Ollama cloud is disabled, then run local diagnostics outside gameplay.'),
            ('Whisper (optional)', whisper_status),
            ('Game monitoring (optional)', 'Monitor enabled; observed log markers only.' if monitor_active else 'Disabled pending authorization; manual context and offline replay available.'),
            ('Privacy', 'No automatic downloads, audio capture, game controls or cloud AI during setup.')]


# preprocessor_config.json is optional: faster-whisper uses its 80-mel defaults without it (base/small ship none).
WHISPER_FILES=('model.bin','config.json','tokenizer.json')

def voice_files(path):
    if not path:return 'No local model folder selected; text input still works.'
    try:
        root=Path(path).expanduser()
        if not root.is_dir():return 'Selected model folder is unavailable; choose a local folder in Settings.'
        missing=[n for n in WHISPER_FILES if not (root/n).is_file() or (root/n).stat().st_size==0]
    except (OSError,ValueError,RuntimeError):return 'Cannot inspect selected model folder; verify local access.'
    if missing:return 'Missing or empty required files: '+', '.join(missing)+'. Text input still works.'
    return 'Required nonempty local files present; microphone and inference not tested.'


def setup_steps(kb,model,performance,whisper_path,monitor_active):
    rows=readiness(kb,model,performance,whisper_path,monitor_active)
    steps=[('1. Installation and trust','Use the newest successful Windows artifact; verify SHA-256 against the trusted run. Preview is unsigned; keep Windows protections enabled.'),
           ('2. Knowledge and recovery','Use Diagnostics > Acquire initial knowledge / refresh for additive acquisition. Or back up existing data before full import and use Import verified knowledge update with trusted SHA-256. Review exact patch coverage, then run database integrity diagnostics. Full imports invalidate category rollback history.'),
           ('3. Local AI','Offline mode needs no Ollama. Otherwise install Ollama separately, disable cloud features, save Settings, check installed model and run a local inference diagnostic outside gameplay.'),
           ('4. Dual GPU (optional)','For the intended RX 9070 XT game / RX 6700 XT AI configuration, prepare GPU settings using sampled adapter identity. Independently confirm Ollama placement, then save. Start Light or Balanced with 16 GiB RAM and 2 GiB VRAM reserve; these are starting assumptions, not FPS guarantees.'),
           ('5. Voice (optional)','Select complete local Whisper files, refresh microphones, select input and save. Test push-to-talk with review, then Test voice; verify playback separately before enabling wake or alerts.'),
           ('6. Game and crew (optional)','Live game integration is blocked pending authorization. Use manual context, offline replay and independent signed crew connections.'),
           ('7. Personal acceptance','Use the build-bound worksheet. Record actual observations, failures and blockers; CI success is not physical acceptance.')]
    return rows+steps
