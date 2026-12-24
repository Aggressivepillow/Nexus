"""How much of the knowledge is downloaded (owner request 2026-12-23).

The percentage covers the sets that "Update all knowledge" fetches, so pressing it can reach 100%. Article texts that only
the automatic sync collects, a few at a time, are counted on their own. It says what is saved, not that the Wiki is complete
or current. Counts only: nothing is read out of a record and nothing is sent anywhere.
"""
import time

from .bootstrap_knowledge import TARGETS
from .knowledge_autoupdate import WEEK

# Targets whose records are filed under another name. An item group ('group:...') is filed by item type, so it is known
# only from the note that it downloaded.
_FILED = {'lifeforms': ('creatures', 'npcs'), 'lore': ('galactapedia_details',)}
ARTICLES = (('comm_links', 'Comm-Link articles'), ('commodities', 'commodity details'))


def name(target):
    if target.startswith('group:'):
        return target[6:].replace('-', ' ')
    return {'lifeforms': 'creatures and characters', 'galactapedia_index': 'Galactapedia list', 'lore': 'Galactapedia articles',
            'blueprints_index': 'blueprints'}.get(target, target.removeprefix('items_').replace('_', ' '))


def measure(kb, succeeded=(), failed=()):
    """dict(percent, done, total, missing, articles) for the saved knowledge.

    succeeded: targets noted as downloaded; failed: those that failed last time (only matters for one with nothing saved).
    """
    with kb.connect() as db:
        counts = dict(db.execute('SELECT category, count(*) FROM records GROUP BY category'))
    have = []
    for target in TARGETS:
        if target.startswith('group:'):
            have.append(target in succeeded and bool(counts))
        else:
            have.append(any(counts.get(c) for c in _FILED.get(target, (target,))))
    done = sum(have)
    articles = []
    for key, label in ARTICLES:
        listed = counts.get(key + '_index', 0)
        if listed:
            articles.append((label, min(counts.get(key + '_details', 0), listed), listed))
    return dict(percent=100 * done // len(TARGETS), done=done, total=len(TARGETS),
                missing=tuple(name(t) for t, ok in zip(TARGETS, have) if not ok), articles=tuple(articles))


def describe(state, checked=0, now=None, automatic=True):
    """The lines under the bar."""
    now = time.time() if now is None else now
    lines = [f"Knowledge downloaded: {state['percent']}% ({state['done']} of {state['total']} sets)."]
    if state['missing']:
        more = len(state['missing']) - 6
        lines.append('Still missing: ' + ', '.join(state['missing'][:6]) + (f' and {more} more' if more > 0 else '') + '.')
    if state['articles']:
        lines.append('Extra article texts, filled in a few at a time: ' + ', '.join(
            f'{label} {100 * got // listed}% ({got:,} of {listed:,})' for label, got, listed in state['articles']) + '.')
    day = lambda stamp: time.strftime('%b %d', time.localtime(stamp))
    last = f'Last checked for new knowledge {day(checked)}.' if 0 < checked <= now else 'No check for new knowledge recorded yet.'
    if not automatic:
        last += ' Automatic updates are off.'
    elif 0 < checked <= now and checked + WEEK > now:
        last += f' Next automatic check from {day(checked + WEEK)}.'
    else:
        last += ' The next automatic check is due.'
    lines.append(last)
    return '\n'.join(lines)
