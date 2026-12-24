"""Launch-time knowledge download and refresh (owner request 2026-12-20).

When the Diagnostics option is on (the default), Nexus checks its knowledge base each time it opens and fetches only
the parts that can have changed (owner request 2026-12-20: "update new info only so it's quicker"; 2026-12-23: nothing
saved is downloaded again only because time passed; 2026-12-23: the automatic check runs at most once every 7 days, so a
new game version can wait up to a week unless the player presses "Update all knowledge", which checks at once; empty core
categories, failed ones and missing item types are still fetched at the next launch):
- core categories (ships, locations, missions) empty: the full acquisition (bootstrap_knowledge.acquire);
- game data (ships, locations, missions, item groups): only when the Star Citizen Wiki reports a new game version
  (corrections the Wiki makes within a version wait for the next one, or for the manual refresh);
- a game-data category that failed last time: again at the next launch;
- lore archive (creatures/NPCs, Galactapedia): when the last archive update is older than ARCHIVE_STALE (it does not
  follow game versions);
- crafting blueprints (game data, owner request 2026-12-20) and the item types outside the Wiki's item groups (salvage
  heads, ship modules ...): with the game data, and at once when none are stored yet, so an install from before they
  were added gets them on its next launch; the ships again when none has its turret and tool-arm contents yet
  (ship_ports.unread);
- otherwise nothing but the one version request.
Progress lines carry "(total N% complete)" for the Diagnostics progress bar (owner request 2026-12-20).
Each category is still a validated, additive transaction that commits only added or changed rows (unchanged
categories report "no changes"), so a failed category keeps its previous records. The Wiki API offers no
"changed since" query that this code relies on, so a category that is due is downloaded whole and compared locally.
Network use is visible (status lines in the app) and can be turned off in the Knowledge tab. No game access, no
credentials, no user data sent. Stores only timestamps and the Wiki version string.
"""
import re
import time

from .bootstrap_knowledge import TARGETS, ARCHIVE_TARGETS, BLUEPRINT_TARGETS, total_note
from .wiki_refresh import UNGROUPED_ITEMS

DAY = 24 * 3600
WEEK = 7 * DAY             # owner request 2026-12-23: automatic checks at most this often
ARCHIVE_STALE = 30 * DAY   # owner request 2026-12-23: a full lore refresh monthly, in case articles were rewritten
CORE = ('ships', 'locations', 'missions')
GAME = tuple(t for t in TARGETS if t not in ARCHIVE_TARGETS)
ARCHIVE = ARCHIVE_TARGETS
LATER = UNGROUPED_ITEMS + BLUEPRINT_TARGETS   # added after first installs
_COMPLETED = re.compile(r'Completed (\d+)/(\d+) targets; (\d+) failed')
_TOTAL = re.compile(r'\(total (\d{1,3})% complete\)')


def total_percent(line):
    """The run's total % complete from a progress line, or None (drives the Diagnostics progress bar)."""
    match = _TOTAL.search(str(line or ''))
    return min(100, int(match.group(1))) if match else None


def missing_core(kb):
    """Core categories with no local rows (an empty or never-acquired knowledge base)."""
    with kb.connect() as db:
        have = {row[0] for row in db.execute(
            'SELECT DISTINCT category FROM records WHERE category IN (%s)' % ','.join('?' * len(CORE)), CORE)}
    return [c for c in CORE if c not in have]


def missing_extra(kb):
    """Game-data targets added after first installs (LATER: blueprints, salvage heads ...) that have no local rows yet."""
    from .ship_ports import unread
    again = ('ships',) if unread(kb) else ()   # ships stored before their turrets, racks and tool arms were read
    with kb.connect() as db:
        return again + tuple(t for t in LATER
                     if not db.execute('SELECT 1 FROM records WHERE category=? LIMIT 1', (t,)).fetchone())


def _old(last, now, limit):
    return not 0 < last <= now or now - last >= limit


def plan(missing, version, now, *, last_version='', archive_last=0, extra=(), failed=()):
    """(targets, reason): which acquisition targets are due now; ((), '') when the local knowledge is current.
    extra: targets with no local rows (missing_extra) that run even when the rest of the game data is current.
    failed: game-data targets that failed last time."""
    if missing:
        return TARGETS, 'missing ' + ', '.join(missing)
    parts, reasons = [], []
    if version and version != last_version:
        parts.append(GAME); reasons.append(f'Wiki game version {version}' + (f', was {last_version}' if last_version else ''))
    else:
        absent = tuple(t for t in extra if t in GAME)
        if absent:
            parts.append(absent); reasons.append(' and '.join(name for name, group in (('blueprints', BLUEPRINT_TARGETS), ('some item types', UNGROUPED_ITEMS), ('ship turret and tool-arm details', ('ships',))) if set(group) & set(absent)) + ' missing')
        retry = tuple(t for t in failed if t in GAME and t not in absent)
        if retry:
            parts.append(retry); reasons.append(f'{len(retry)} categories that failed last time')
    if _old(archive_last, now, ARCHIVE_STALE):
        parts.append(ARCHIVE); reasons.append('lore over 30 days old')
    chosen = {t for part in parts for t in part}
    return tuple(t for t in TARGETS if t in chosen), '; '.join(reasons)


def scope(targets):
    """Which launch timestamps a successful run refreshes: game, archive or both. A catch-up of LATER targets
    (missing_extra) refreshes neither, so it does not postpone the next full game-data check."""
    chosen = set(targets)
    return dict(game=set(CORE) <= chosen, archive=bool(chosen & set(ARCHIVE)),
                blueprints=bool(chosen & set(BLUEPRINT_TARGETS)), items=bool(chosen & {'ships', *UNGROUPED_ITEMS}))


def completed(report):
    """(successes, total, failures) from an acquisition report, or None."""
    match = _COMPLETED.search(report or '')
    return tuple(int(n) for n in match.groups()) if match else None


def run(kb, *, last_version='', archive_last=0, failed=(), have=None, now=None, cancel=None, progress=None, discover=None,
        acquire=None, checked=0):
    """Run the launch check. Returns dict(state, version, report, game, archive).

    checked: when the last check ran (the automatic launch check passes it; the manual button doesn't).
    state: 'recent' (checked within WEEK, no network), 'current' (nothing to do), 'updated' (every due target succeeded), 'partial' (some targets failed),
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
    extra = missing_extra(kb)
    failed = tuple(t for t in failed if t)
    recent = not missing and not _old(checked, now, WEEK)
    if recent and not extra and not set(failed) & set(GAME):
        report('Knowledge was checked less than 7 days ago; nothing to download.' + total_note(1, 1))
        return dict(state='recent', version=last_version, game=False, archive=False, blueprints=False,
                    report='Knowledge was checked less than 7 days ago.')
    report('Checking the Star Citizen Wiki for a new game version…' + total_note(0, 1))
    try:
        version = discover()
    except (ValueError, OSError) as exc:
        return dict(state='failed', version='', game=False, archive=False, blueprints=False, report=(
            f'Knowledge update skipped: could not reach the Star Citizen Wiki ({type(exc).__name__}). '
            'Existing knowledge kept; Nexus tries again next launch.'))
    new_version = version != last_version
    if recent:   # only finish what is incomplete; a new game version and the lore wait for the weekly check
        targets, reason = plan(missing, version, now, last_version=version, archive_last=now, extra=extra, failed=failed)
    else:
        targets, reason = plan(missing, version, now, last_version=last_version, archive_last=archive_last, extra=extra, failed=failed)
    if not missing:   # what the automatic sync already saved for this game version isn't fetched again
        targets = tuple(t for t in targets if (have or {}).get(t) != version or t in extra)
    if not targets:
        report(f'Knowledge base is current (Wiki game version {version}).' + total_note(1, 1))
        return dict(state='current', version=version, game=False, archive=False, blueprints=False, checked=not recent,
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
    done = succeeded(text, targets)
    parts = scope(targets)
    if recent and new_version:
        parts['game'] = False   # the rest of the game data is still from the older version
    return dict(state=state, version=version, report=f'Knowledge update ({reason}):\n' + text, checked=not recent,
                done=done, failed=tuple(t for t in targets if t not in done), **parts)


def succeeded(report, targets):
    """The targets an acquisition report names as finished; a failed, deferred or not attempted one isn't."""
    lines = (report or '').splitlines()
    return tuple(t for t in targets if any(
        line.startswith(f'{t}: ') and not line.startswith((f'{t}: failed (', f'{t}: provider rate limit')) for line in lines))


def _parts(result):
    return ' and '.join(n for n, on in (('game data', result.get('game')),
                                        ('blueprints', result.get('blueprints') and not result.get('game')),
                                        ('missing ship and item details', result.get('items') and not result.get('game')),
                                        ('lore', result.get('archive'))) if on) or 'knowledge'


def summary(result):
    """One short line for the chat output."""
    state, version = result['state'], result['version']
    if state == 'recent':
        return ('Knowledge was checked less than 7 days ago, so nothing was downloaded. To check now, press '
                '"Update all knowledge" on the Knowledge tab.')
    if state == 'current':
        return (f'Knowledge base is up to date with the Star Citizen Wiki (game data {version}, the newest version the Wiki '
                'has published; it can lag a new patch by days and Nexus updates when it changes).')
    if state == 'updated':
        return f'Knowledge base checked: {_parts(result)} refreshed for Wiki game version {version}; only new or changed entries were written. Details in the Knowledge tab.'
    if state == 'partial':
        counts = completed(result['report']) or (0, 0, 0)
        return (f'Knowledge base: {_parts(result)} refreshed for Wiki game version {version}; {counts[2]} of {counts[1]} '
                'categories failed and kept their previous records. Details in the Knowledge tab.')
    if state == 'deferred':
        return 'Knowledge update deferred (another update is running or the Wiki asked to wait); Nexus tries again next launch.'
    if state == 'stopped':
        return 'Knowledge update stopped because Nexus is closing; it continues next launch.'
    return result['report'].splitlines()[0][:300] if result['report'].startswith('Knowledge update skipped') else \
        'Knowledge update failed; existing knowledge kept. Details in the Knowledge tab.'


def records(result, now):
    """Settings to save after a run: timestamps (and the Wiki version) for the parts that downloaded something.
    Nothing for 'failed', 'stopped' or 'deferred', so those are tried again next launch. A completed check also notes
    its time, which spaces the automatic checks."""
    if result['state'] not in ('current', 'updated', 'partial'):
        return {}
    saved = {'knowledge_checked': int(now)} if result.get('checked') else {}
    if result['state'] == 'current':
        return saved
    if result.get('game'):
        saved.update(launch_last=int(now), launch_version=str(result.get('version', ''))[:80])
    if result.get('archive'):
        saved['launch_archive_last'] = int(now)
    if 'done' in result:
        saved['launch_failed'] = ','.join(t for t in result['failed'] if t in GAME)
        for target in result['done']:
            if target in GAME:   # the automatic sync then leaves it alone for this game version
                saved.update({'success/' + target: int(now), 'success_scope/' + target: result['version']})
    return saved
