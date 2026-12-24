"""One button: bring the Wiki knowledge up to date, run the owner's separate game file reader, load what it made, then put the new
figures into StarStrings. The records are saved in the database on disk; memory only ever holds a copy (ready_records).

The reader is its own program in its own repository; Nexus holds none of its code and still never opens the game's data
files. It runs only when the button is pressed, with the program the player picked, and it refuses to read while Star
Citizen is open.
"""
import json
import os
import subprocess
from pathlib import Path

from . import data_home, knowledge_autoupdate, safe_store, starstrings
from .stats_file import load

STATE, OUTPUT = 'game_reader.json', 'nexus-stats.json'
TIMEOUT = 900


def is_reader(path):
    name = Path(path).name.casefold()
    return name.startswith('nexus-rdr') and name.endswith('.exe') and Path(path).is_file()


def saved(data):
    """The program picked before, or None when none was or it is gone."""
    try:
        path = data_home.current(safe_store.read(Path(data) / STATE, limit=4096).get('program'))
    except OSError:
        return None
    return path if isinstance(path, str) and is_reader(path) else None


def remember(data, path):
    if not is_reader(path):
        raise ValueError('Choose the program Nexus-RDR.exe.')
    safe_store.write(Path(data) / STATE, json.dumps({'program': str(path)}), limit=4096)


def reason(target):
    """Why the reader saved nothing, from the note it leaves; '' when it left none."""
    try:
        with target.with_suffix('.error.txt').open('rb') as f:
            return ' '.join(f.read(600).decode('utf-8', 'replace').split())
    except OSError:
        return ''


def read(program, live, data, run=subprocess.run):
    """Run the reader on the LIVE folder. Returns the stats file it wrote; raises ValueError in the player's words."""
    target = Path(data) / OUTPUT
    target.unlink(missing_ok=True)   # an older file must never pass for this run's
    target.with_suffix('.error.txt').unlink(missing_ok=True)
    try:
        # The reader is packaged like Nexus and must unpack itself afresh, not reuse Nexus's own folder.
        done = run([str(program), str(live), str(target)], timeout=TIMEOUT, check=False, stdin=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env={**os.environ, 'PYINSTALLER_RESET_ENVIRONMENT': '1'})
    except subprocess.TimeoutExpired:
        raise ValueError('The reader took too long and was stopped.') from None
    except OSError as exc:
        raise ValueError(f'The reader could not be started ({type(exc).__name__}).') from None
    if done.returncode or not target.is_file():
        raise ValueError(reason(target) or 'The reader saved nothing. Close Star Citizen, or run Nexus-RDR.exe by itself to see why.')
    return target


def wiki(kb, progress, seen, result):
    """The launch check, run now: everything new on the Wiki, nothing that is already saved (owner request 2026-12-23).

    seen is what the window remembers from earlier checks; result receives the outcome for the window to remember.
    """
    from .refresh_coordination import coordinated

    def perform():
        result.update(knowledge_autoupdate.run(kb, progress=progress, **seen))
        return result['report']
    try:
        text = coordinated(kb, perform)
    except (OSError, ValueError) as exc:
        return f'Wiki download failed ({type(exc).__name__}). The saved records were kept.'
    return knowledge_autoupdate.summary(result) if result else text


def refresh(kb, data, program, download, extras=None, run=subprocess.run, live=None, install=starstrings.install_latest,
            progress=lambda line: None):
    """The whole chain. Returns the report for the player.

    extras is a function, called at the end, so StarStrings gets its figures from the records as they are then.
    """
    state = starstrings.load_state(data)
    live = live or starstrings.resolve_game_dir(state)[0]
    if not program:   # no reader chosen: the Wiki part still runs
        progress('Checking the Star Citizen Wiki for new knowledge…')
        return download(kb, progress) + '\nYour game files were not read, because Nexus-RDR.exe was not chosen.'
    if not live:
        return 'Star Citizen LIVE folder not found. Choose it with "Choose Star Citizen folder for StarStrings", then try again.'
    progress('Checking the Star Citizen Wiki for new knowledge…')
    report = download(kb, progress)   # first, so the game file figures land on the newest records
    progress('Reading your game files…')
    try:
        report += '\n' + load(kb, read(program, live, data, run))
    except ValueError as exc:
        return report + '\n' + str(exc)
    if not state.get('installed'):
        return report + '\nStarStrings was left alone, because Nexus has not installed it.'
    progress('Updating StarStrings…')
    return report + '\n' + install(data, force=True, extras=extras() if extras else None)
