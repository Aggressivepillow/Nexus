"""User-authorized, resumable-by-rerun first-run acquisition.

Each category is an independent validated additive transaction. No snapshot,
arbitrary URL, model download, or game access is required.
"""
from .automatic_refresh import run as refresh
from .wiki_refresh import discover_default_version
from .provider_retry import RateLimited

TARGETS = ('ships', 'locations', 'missions', 'items_Shield', 'items_WeaponGun',
           'items_PowerPlant', 'items_Cooler', 'items_QuantumDrive',
           'items_WeaponMining', 'lifeforms')

def acquire(kb, *, discover=discover_default_version, updater=refresh):
    version = discover()
    from .reconciliation import validate_scope
    validate_scope('ships', version)
    lines = [f'Knowledge acquisition: Wiki provider default {version}; not verified player build.']
    successes = failures = 0
    for target in TARGETS:
        try:
            result = updater(kb, target, '' if target == 'lifeforms' else version)
        except RateLimited:
            lines.append(f'{target}: provider rate limit; remaining targets deferred. Run again later.')
            failures += 1
            break
        except (ValueError, OSError) as exc:
            lines.append(f'{target}: failed ({type(exc).__name__}); previous records retained.')
            failures += 1
        else:
            successes += 1
            lines.append(f'{target}: {result}')
    with kb.connect() as db:
        counts = dict(db.execute('SELECT category, count(*) FROM records GROUP BY category'))
    lines.append(f'Completed {successes}/{len(TARGETS)} targets; {failures} failed or deferred; '
                 f'{len(TARGETS)-successes-failures} not attempted.')
    for target in TARGETS:
        for category in (('creatures', 'npcs') if target == 'lifeforms' else (target,)):
            lines.append(f'{category}: {counts.get(category, 0)} local rows (all versions).')
    lines.append('Coverage is partial: additional item types, market, lore, patch notes, and gameplay guidance '
                 'are not included in this bootstrap. Rerun to retry; successful categories are retained.')
    return '\n'.join(lines)
