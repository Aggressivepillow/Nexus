"""Portable paths for archived prototype; not imported by supported desktop app."""
import os
from pathlib import Path


def legacy_path(name=None):
    scripts = Path(__file__).resolve().parent
    if not name or str(name).endswith('.py'):
        return str(scripts / name) if name else str(scripts)
    data = Path(os.environ.get('SC_COPILOT_DATA', Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'SC-CoPilot')) / 'legacy'
    data.mkdir(parents=True, exist_ok=True)
    return str(data / name)
