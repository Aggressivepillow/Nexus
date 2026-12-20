"""Launch-time knowledge download and refresh (owner request 2026-12-20).

When the Diagnostics option is on (the default), Nexus checks its knowledge base each time it opens:
- core categories (ships, locations, missions) empty: run the full acquisition (bootstrap_knowledge.acquire);
- otherwise: ask the Star Citizen Wiki for its current game version and run the acquisition again only when that
  version changed or the last launch update is older than STALE.
It uses the same validated, additive, per-category transactions as Diagnostics > Acquire, so a failed category keeps
its previous records. Network use is visible (status lines in the app) and can be turned off in Diagnostics.
No game access, no credentials, no user data sent. Stores only a timestamp and the Wiki version string.
"""
import re
import time

STALE = 24 * 3600
CORE = ('ships', 'locations', 'missions')
_COMPLETED = re.compile(r'Completed (\d+)/(\d+) targets; (\d+) failed')


def missing_core(kb):
    """Core categories with no local rows (an empty or never-acquired knowledge base)."""
    with kb.connect() as db:
        have = {row[0] for row in db.execute(
            'SELECT DISTINCT category FROM records WHERE category IN (%s)' % ','.join('?' * len(CORE)), CORE)}
    return [c for c in CORE if c not in have]


def due(missing, version, last, last_version, now):
    """Why an update should run now, or '' when the local knowledge is current."""
    if missing:
        return 'missing ' + ', '.join(missing)
    if version and version != last_version:
        return f'Wiki game version {version}' + (f' (was {last_version})' if last_version else '')
    if not 0 < last <= now or now - last >= STALE:
        return 'last update over 24 hours ago'
    return ''


def completed(report):
    """(successes, total, failures) from an acquisition report, or None."""
    match = _COMPLETED.search(report or '')
    return tuple(int(n) for n in match.groups()) if match else None


def run(kb, *, last=0, last_version='', now=None, cancel=None, progress=None, discover=None, acquire=None):
    """Run the launch check. Returns dict(state, version, report).

    state: 'current' (nothing to do), 'updated' (every target succeeded), 'partial' (some targets failed),
    'failed' (nothing downloaded), 'stopped' (Nexus closed first). The window adds 'deferred' when the shared refresh
    lock or a provider cooldown (refresh_coordination.coordinated) skipped the run.
    """
    if discover is None:
        from .wiki_refresh import discover_default_version as discover
    if acquire is None:
        from .bootstrap_knowledge import acquire
    now = time.time() if now is None else now
    report = progress or (lambda line: None)
    missing = missing_core(kb)
    try:
        version = discover()
    except (ValueError, OSError) as exc:
        return dict(state='failed', version='', report=(
            f'Knowledge update skipped: could not reach the Star Citizen Wiki ({type(exc).__name__}). '
            'Existing knowledge kept; Nexus tries again next launch.'))
    reason = due(missing, version, last, last_version, now)
    if not reason:
        return dict(state='current', version=version, report=f'Knowledge base is current (Wiki game version {version}).')
    report(f'Updating knowledge base ({reason})…')
    text = acquire(kb, discover=lambda: version, progress=report, cancel=cancel)
    counts = completed(text)
    if cancel is not None and cancel.is_set():
        state = 'stopped'
    elif counts is None or counts[0] == 0:
        state = 'failed'
    elif counts[2]:
        state = 'partial'
    else:
        state = 'updated'
    return dict(state=state, version=version, report=f'Knowledge update ({reason}):\n' + text)


def summary(result):
    """One short line for the chat output."""
    state, version = result['state'], result['version']
    if state == 'current':
        return f'Knowledge base is up to date (Wiki game version {version}).'
    if state == 'updated':
        return f'Knowledge base updated to Wiki game version {version}. Details in Diagnostics.'
    if state == 'partial':
        counts = completed(result['report']) or (0, 0, 0)
        return (f'Knowledge base updated for Wiki game version {version}; {counts[2]} of {counts[1]} categories failed '
                'and kept their previous records. Details in Diagnostics.')
    if state == 'deferred':
        return 'Knowledge update deferred (another update is running or the Wiki asked to wait); Nexus tries again next launch.'
    if state == 'stopped':
        return 'Knowledge update stopped because Nexus is closing; it continues next launch.'
    return result['report'].splitlines()[0][:300] if result['report'].startswith('Knowledge update skipped') else \
        'Knowledge update failed; existing knowledge kept. Details in Diagnostics.'


def should_record(result):
    """Remember this launch as the last update (so the next launch skips) unless nothing was downloaded."""
    return result['state'] in ('current', 'updated', 'partial')
