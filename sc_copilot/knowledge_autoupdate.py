"""Launch-time knowledge download and refresh (owner request 2026-12-20).

When the Diagnostics option is on (the default), Nexus checks its knowledge base each time it opens and fetches only
the parts that can have changed (owner request 2026-12-20: "update new info only so it's quicker"):
- core categories (ships, locations, missions) empty: the full acquisition (bootstrap_knowledge.acquire);
- game data (ships, locations, missions, item groups): when the Star Citizen Wiki reports a new game version, or the
  last game-data update is older than GAME_STALE;
- lore archive (creatures/NPCs, Galactapedia): when the last archive update is older than ARCHIVE_STALE (it does not
  follow game versions);
- otherwise nothing but the one version request.
Each category is still a validated, additive transaction that commits only added or changed rows (unchanged
categories report "no changes"), so a failed category keeps its previous records. The Wiki API offers no
"changed since" query that this code relies on, so a category that is due is downloaded whole and compared locally.
Network use is visible (status lines in the app) and can be turned off in Diagnostics. No game access, no
credentials, no user data sent. Stores only timestamps and the Wiki version string.
"""
import re
import time

from .bootstrap_knowledge import TARGETS, ARCHIVE_TARGETS

DAY = 24 * 3600
GAME_STALE = 7 * DAY
ARCHIVE_STALE = 7 * DAY
CORE = ('ships', 'locations', 'missions')
GAME = tuple(t for t in TARGETS if t not in ARCHIVE_TARGETS)
ARCHIVE = ARCHIVE_TARGETS
_COMPLETED = re.compile(r'Completed (\d+)/(\d+) targets; (\d+) failed')


def missing_core(kb):
    """Core categories with no local rows (an empty or never-acquired knowledge base)."""
    with kb.connect() as db:
        have = {row[0] for row in db.execute(
            'SELECT DISTINCT category FROM records WHERE category IN (%s)' % ','.join('?' * len(CORE)), CORE)}
    return [c for c in CORE if c not in have]


def _old(last, now, limit):
    return not 0 < last <= now or now - last >= limit


def plan(missing, version, now, *, last=0, last_version='', archive_last=0):
    """(targets, reason): which acquisition targets are due now; ((), '') when the local knowledge is current."""
    if missing:
        return TARGETS, 'missing ' + ', '.join(missing)
    parts, reasons = [], []
    if version and version != last_version:
        parts.append(GAME); reasons.append(f'Wiki game version {version}' + (f', was {last_version}' if last_version else ''))
    elif _old(last, now, GAME_STALE):
        parts.append(GAME); reasons.append('game data over 7 days old')
    if _old(archive_last, now, ARCHIVE_STALE):
        parts.append(ARCHIVE); reasons.append('lore over 7 days old')
    return tuple(t for part in parts for t in part), '; '.join(reasons)


def scope(targets):
    """Which launch timestamps a successful run refreshes: game, archive or both."""
    chosen = set(targets)
    return dict(game=bool(chosen & set(GAME)), archive=bool(chosen & set(ARCHIVE)))


def completed(report):
    """(successes, total, failures) from an acquisition report, or None."""
    match = _COMPLETED.search(report or '')
    return tuple(int(n) for n in match.groups()) if match else None


def run(kb, *, last=0, last_version='', archive_last=0, now=None, cancel=None, progress=None, discover=None,
        acquire=None):
    """Run the launch check. Returns dict(state, version, report, game, archive).

    state: 'current' (nothing to do), 'updated' (every due target succeeded), 'partial' (some targets failed),
    'failed' (nothing downloaded), 'stopped' (Nexus closed first). The window adds 'deferred' when the shared refresh
    lock or a provider cooldown (refresh_coordination.coordinated) skipped the run. game/archive say which parts ran.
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
        return dict(state='failed', version='', game=False, archive=False, report=(
            f'Knowledge update skipped: could not reach the Star Citizen Wiki ({type(exc).__name__}). '
            'Existing knowledge kept; Nexus tries again next launch.'))
    targets, reason = plan(missing, version, now, last=last, last_version=last_version, archive_last=archive_last)
    if not targets:
        return dict(state='current', version=version, game=False, archive=False,
                    report=f'Knowledge base is current (Wiki game version {version}).')
    report(f'Updating knowledge base ({reason}): {len(targets)} of {len(TARGETS)} categories…')
    text = acquire(kb, discover=lambda: version, progress=report, cancel=cancel, targets=targets)
    counts = completed(text)
    if cancel is not None and cancel.is_set():
        state = 'stopped'
    elif counts is None or counts[0] == 0:
        state = 'failed'
    elif counts[2]:
        state = 'partial'
    else:
        state = 'updated'
    return dict(state=state, version=version, report=f'Knowledge update ({reason}):\n' + text, **scope(targets))


def _parts(result):
    return ' and '.join(n for n, on in (('game data', result.get('game')), ('lore', result.get('archive'))) if on) or 'knowledge'


def summary(result):
    """One short line for the chat output."""
    state, version = result['state'], result['version']
    if state == 'current':
        return (f'Knowledge base is up to date with the Star Citizen Wiki (game data {version}, the newest version the Wiki '
                'has published; it can lag a new patch by days and Nexus updates when it changes).')
    if state == 'updated':
        return f'Knowledge base checked: {_parts(result)} refreshed for Wiki game version {version}; only new or changed entries were written. Details in Diagnostics.'
    if state == 'partial':
        counts = completed(result['report']) or (0, 0, 0)
        return (f'Knowledge base: {_parts(result)} refreshed for Wiki game version {version}; {counts[2]} of {counts[1]} '
                'categories failed and kept their previous records. Details in Diagnostics.')
    if state == 'deferred':
        return 'Knowledge update deferred (another update is running or the Wiki asked to wait); Nexus tries again next launch.'
    if state == 'stopped':
        return 'Knowledge update stopped because Nexus is closing; it continues next launch.'
    return result['report'].splitlines()[0][:300] if result['report'].startswith('Knowledge update skipped') else \
        'Knowledge update failed; existing knowledge kept. Details in Diagnostics.'


def records(result, now):
    """Settings to save after a run: timestamps (and the Wiki version) for the parts that downloaded something.
    Nothing for 'current', 'failed', 'stopped' or 'deferred', so those parts are tried again next launch."""
    if result['state'] not in ('updated', 'partial'):
        return {}
    saved = {}
    if result.get('game'):
        saved.update(launch_last=int(now), launch_version=str(result.get('version', ''))[:80])
    if result.get('archive'):
        saved['launch_archive_last'] = int(now)
    return saved
