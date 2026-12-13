"""Read-only first-run readiness; no download, game access or audio capture."""
from pathlib import Path
import re


def readiness(kb, model, performance, whisper_path, monitor_active):
    with kb.connect() as db:
        count=db.execute('SELECT count(*) FROM records').fetchone()[0]
    valid_model=bool(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}',model))
    whisper_ready=bool(whisper_path) and all((Path(whisper_path).expanduser()/name).is_file() for name in ('model.bin','config.json','tokenizer.json','preprocessor_config.json'))
    return [('Knowledge', f'{count:,} local records' if count else 'Import a trusted snapshot in Diagnostics; offline answers are limited until imported.'),
            ('AI mode', 'Offline advisors selected' if performance=='offline' else ('Model identifier valid; use Check selected local model to verify installation.' if valid_model else 'Invalid model identifier; correct Settings.')),
            ('Whisper (optional)', 'Required local files present; microphone and inference not tested.' if whisper_ready else 'No complete local model folder selected; text input still works.'),
            ('Game monitoring (optional)', 'Monitor enabled; observed log markers only.' if monitor_active else 'Disabled; use Find game log or Select log only if desired.'),
            ('Privacy', 'No automatic downloads, audio capture, game controls or cloud AI during setup.')]
