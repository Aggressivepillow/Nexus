"""User-authorized, resumable-by-rerun first-run acquisition.

Each target is an independent validated additive transaction. No snapshot,
arbitrary URL, model download, or game access is required.

Coverage: ships, game locations, missions, every player-relevant item group
(bucketed into items_TYPE categories) and the item types in no group
(salvage heads, ship modules ...), creatures and characters from the
community wiki, and the full English Galactapedia (lore), and crafting blueprints (recipes: ingredients, craft time, unlocking missions).
"""
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from contextvars import copy_context
import sqlite3

from .automatic_refresh import run as refresh
from .wiki_refresh import discover_default_version, ITEM_GROUPS, UNGROUPED_ITEMS
from .provider_retry import RateLimited

CORE_TARGETS = ('ships', 'locations', 'missions')
ITEM_TARGETS = tuple('group:' + g for g in ITEM_GROUPS) + UNGROUPED_ITEMS
BLUEPRINT_TARGETS = ('blueprints_index',)   # owner request 2026-12-20: crafting blueprints in the knowledge base
ARCHIVE_TARGETS = ('lifeforms', 'galactapedia_index', 'lore')
TARGETS = CORE_TARGETS + ITEM_TARGETS + BLUEPRINT_TARGETS + ARCHIVE_TARGETS
ARCHIVES = frozenset(ARCHIVE_TARGETS)


def percent(done, total):
    """Whole-number share of the run finished, 0-100 (owner request 2026-12-20: a total % in Diagnostics)."""
    return 100 if total <= 0 else max(0, min(100, round(100 * done / total)))


def total_note(done, total):
    return f' (total {percent(done, total)}% complete)'


def update(kb, target, version):
    """Route one bootstrap target to its existing verified acquisition path."""
    if target.startswith('group:'):
        from .knowledge_sync import group_update
        return group_update(kb, target[6:], version)
    if target == 'galactapedia_index':
        from .knowledge_sync import index_update
        return index_update(kb, target, '')
    if target in BLUEPRINT_TARGETS:
        from .knowledge_sync import index_update
        return index_update(kb, target, version)
    if target == 'lore':
        from .lore import update as lore_update
        return lore_update(kb)
    return refresh(kb, target, version)


WORKERS = 3   # categories downloaded at once (owner request 2026-12-20: faster downloads); the Wiki is paced per request


def acquire(kb, *, discover=discover_default_version, updater=update, progress=None, cancel=None, targets=TARGETS,
            workers=WORKERS):
    """Run every target; progress(line), when given, receives each line as it is produced (always on this thread).

    cancel (a threading.Event), when set, stops before the next target; finished targets are kept.
    targets, when given, is a subset of TARGETS to run (the launch update skips parts that cannot have changed).
    workers: how many targets download at once (1 runs them one by one). Each target keeps its own validated
    transaction; writes are serialized (delta.APPLY_LOCK). A provider rate limit stops new targets from starting and the
    shared cooldown (refresh_coordination) stops the ones in flight at their next request. The report lists targets in
    TARGETS order whatever order they finish in."""
    targets = tuple(t for t in TARGETS if t in targets)
    if not targets:
        raise ValueError('No knowledge targets selected.')
    if type(workers) is not int or not 1 <= workers <= 4:
        raise ValueError('Choose 1-4 parallel knowledge downloads.')
    def report(line):
        if progress is not None:
            progress(line)
    report('Contacting the Star Citizen Wiki for its current game version…')
    version = discover()
    from .reconciliation import validate_scope
    validate_scope('ships', version)
    lines = [f'Knowledge acquisition: Wiki provider default {version}; not verified player build.']
    report(lines[0])
    total = len(targets)
    outcome = {}   # target -> (ok, line)
    stop = []      # first reason no further target starts: 'cancel' or 'rate'
    position = {t: i for i, t in enumerate(targets, 1)}
    def finish(target, future):
        try:
            result = future.result()
        except RateLimited:
            outcome[target] = (False, f'{target}: provider rate limit; remaining targets deferred. Run again later.')
            stop.append('rate')
        except (ValueError, OSError, sqlite3.OperationalError) as exc:
            outcome[target] = (False, f'{target}: failed ({type(exc).__name__}); previous records retained.')
        else:
            outcome[target] = (True, f'{target}: {result}')
        report(f'[{position[target]}/{total}] ' + outcome[target][1].splitlines()[0][:300] + total_note(len(outcome), total))
    pending = list(targets)
    running = {}
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix='knowledge') as pool:
        while pending or running:
            while pending and len(running) < workers and not stop:
                if cancel is not None and cancel.is_set():
                    stop.append('cancel'); break
                target = pending.pop(0)
                report(f'[{position[target]}/{total}] {target}: downloading…' + total_note(len(outcome), total))
                # Each task gets its own copy of this thread's context (provider cooldown and Wiki page cache state).
                running[pool.submit(copy_context().run, updater, kb, target, '' if target in ARCHIVES else version)] = target
            if not running:
                break
            done, _ = wait(running, return_when=FIRST_COMPLETED)
            for future in sorted(done, key=lambda f: position[running[f]]):
                finish(running.pop(future), future)
    successes = sum(ok for ok, _ in outcome.values())
    failures = len(outcome) - successes
    lines.extend(outcome[t][1] for t in targets if t in outcome)
    if pending and stop and stop[0] == 'cancel':
        lines.append('Stopped before ' + pending[0] + '; remaining targets deferred. Run again to continue.')
        report(lines[-1])
    with kb.connect() as db:
        counts = dict(db.execute('SELECT category, count(*) FROM records GROUP BY category'))
    lines.append(f'Completed {successes}/{len(targets)} targets; {failures} failed or deferred; '
                 f'{len(targets)-successes-failures} not attempted.')
    for category in CORE_TARGETS + ('creatures', 'npcs'):
        lines.append(f'{category}: {counts.get(category, 0)} local rows (all versions).')
    item_types = {k: v for k, v in counts.items() if k.startswith('items_')}
    lines.append(f'items: {sum(item_types.values())} local rows across {len(item_types)} item types (all versions).')
    lines.append(f"blueprints: {counts.get('blueprints_index', 0)} local crafting blueprints (all versions).")
    lines.append(f"lore: {counts.get('galactapedia_details', 0)} Galactapedia articles with text; "
                 f"{counts.get('galactapedia_index', 0)} indexed.")
    lines.append('Community sources (Star Citizen Wiki API, starcitizen.tools) can lag a patch or omit entries; '
                 'counts do not prove completeness. Market prices, Comm-Link bodies and patch notes are separate '
                 'opt-in syncs. Rerun to retry; successful targets are retained.')
    return '\n'.join(lines)
