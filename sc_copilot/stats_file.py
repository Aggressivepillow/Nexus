"""Load a stats file from the owner's separate add-on into the saved records.

The file ({'format': 'nexus-game-stats-v1', 'version', 'items', 'ships'}) holds figures for one game version, in the shape
of the Wiki records. Nexus never opens the game's files itself. Each row becomes a new record for that version beside the
Wiki's older one, which is kept:
- names, shops, ports, sizes and texts come from the newest Wiki record with the same UUID; a row without one is skipped;
- a stat block whose stated figures all equal the older record's is kept whole;
- a changed block holds only the file's figures, so an old number never carries the new version;
- ship hull health and hull parts are not in the file and are left out; the older hull figure stays under 'older';
- a ship's gun and missile totals are the older ones times the change in damage of what it carries: only when the factory guns
  (or missiles) are the same as before, and where the older record lists no single guns only when all changed by the same factor. Otherwise they are
  left out. Sustained figures assume that heat and capacitor behave as before, which the file does not state for every gun.
"""
import hashlib
import json
import re
import tempfile
from pathlib import Path

from .core import strict_small_json
from .delta import APPLY_LOCK, apply_delta
from .automatic_refresh import integrity_gate
from .reconciliation import export
from .ship_pick import patch

LIMIT = 32 * 1024 * 1024
MAX_ROWS = 5000
VERSION = re.compile(r'\d+\.\d+\.\d+-[A-Z]{2,8}\.\d{1,12}')
TYPE = re.compile(r'[A-Za-z0-9_]{1,80}')
# Figures no row of the file can confirm. They are dropped instead of being passed on under the new version.
ITEM_UNREAD = ('temperature', 'resource_network')
SHIP_UNREAD = ('health', 'damage_limits', 'parts', 'penetration_multiplier')
SHIP_DERIVED = ('emission', 'signature', 'cooling', 'power', 'afterburner', 'propulsion')
IDENTITY = ('uuid', 'name', 'game_name', 'class_name', 'version', 'type', 'sub_type', 'size', 'grade', 'manufacturer', 'size_class', 'factory')


def number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def close(new, old):
    return number(old) and abs(new - old) <= max(abs(old) * .006, .011)


def unchanged(new, old):
    """Every figure of `new` is in `old` with the same value (the Wiki rounds some)."""
    if isinstance(new, dict):
        return isinstance(old, dict) and all(unchanged(v, old.get(k)) for k, v in new.items())
    return close(new, old) if number(new) else new == old


def replaced(new, old):
    """`new`, plus the words (never a number or a list) that only the older block has."""
    out = {k: v for k, v in old.items() if isinstance(v, (str, bool))} if isinstance(old, dict) else {}
    for key, value in new.items():
        out[key] = replaced(value, old.get(key) if isinstance(old, dict) else None) if isinstance(value, dict) else value
    return out


def fitted(row, kind):
    """Class names of everything of one type in the ports of a Wiki ship record, sorted."""
    out, stack = [], [row.get('ports')]
    while stack:
        part = stack.pop()
        if isinstance(part, list):
            stack.extend(part)
        elif isinstance(part, dict):
            item = part.get('equipped_item')
            if isinstance(item, dict) and item.get('type') == kind and isinstance(item.get('class_name'), str):
                out.append(item['class_name'].casefold())
            stack.extend(v for v in (part.get('ports'), item.get('ports') if isinstance(item, dict) else None) if v)
    return sorted(out)


def factor(names, gains):
    """How much the damage of these guns or missiles changed, or None when there is no single answer."""
    found = [gains.get(n) for n in names]
    return sum(found) / len(found) if found and None not in found and max(found) - min(found) <= .02 * max(found) else None


def weaponry(row, old, gains):
    had = old.get('weaponry')
    if not isinstance(had, dict):
        return None
    out, stock = {}, {}
    for key, kind in (('guns', 'WeaponGun'), ('missiles', 'Missile')):
        names = sorted(n.casefold() for n in (row.get('factory') or {}).get(key, []) if isinstance(n, str))
        stock[key] = names if names == fitted(old, kind) else []
    fixed = had.get('fixed_weapons') if isinstance(had.get('fixed_weapons'), dict) else {}
    pilot = [g for g in fixed.get('weapons') or [] if isinstance(g, dict)]
    names, rest = [str(g.get('class_name')).casefold() for g in pilot], list(stock['guns'])
    for name in names:
        if name in rest:
            rest.remove(name)
    alike = factor(stock['guns'], gains)
    if alike:
        out.update({k: round(v * alike, 1) for k, v in had.items() if number(v) and re.fullmatch(r'(pilot|turret)_\w+', k)})
    elif stock['guns'] and len(rest) + len(names) == len(stock['guns']):   # the pilot's guns are listed one by one, a turret's are not
        for total, each in (('pilot_dps', 'dps'), ('pilot_sustained_dps', 'sustained_dps'), ('pilot_alpha', 'alpha')):
            if number(had.get(total)) and all(number(g.get(each)) and n in gains for g, n in zip(pilot, names)) \
                    and abs(sum(g[each] for g in pilot) - had[total]) <= max(1, .01 * had[total]):
                out[total] = round(sum(g[each] * gains[n] for g, n in zip(pilot, names)), 1)
        turret = factor(rest, gains)
        if turret:
            out.update({k: round(v * turret, 1) for k, v in had.items() if number(v) and k.startswith('turret_')})
    rack, missiles = had.get('missiles'), factor(stock['missiles'], gains)
    if missiles and isinstance(rack, dict):
        out['missiles'] = {'count': rack.get('count')}
        if number(had.get('total_missile_damage')):
            out['total_missile_damage'] = round(had['total_missile_damage'] * missiles, 1)
    return out


def damage(row):
    """(damage per shot or per missile, rounds a minute) of an item record."""
    gun = row.get('vehicle_weapon') if isinstance(row.get('vehicle_weapon'), dict) else {}
    boom = row.get('missile') if isinstance(row.get('missile'), dict) else {}
    return (gun.get('damage_per_shot'), gun.get('rpm')) if gun else (boom.get('damage_total'), 0)


def gain(row, old):
    (new, rate), (was, had) = damage(row), damage(old)
    usable = number(new) and number(was) and new > 0 and was > 0 and (rate == 0 or number(rate) and rate == had)
    return new / was if usable else None


def merged(row, old, ship, gains=None):
    """The record to save for one row of the file, from the older record with the same UUID."""
    out, same = dict(old), True
    out.pop('game_version', None)
    for key, value in row.items():
        if key in IDENTITY:
            continue
        if unchanged(value, old.get(key)):
            continue
        same = False
        out[key] = replaced(value, old.get(key)) if isinstance(value, dict) else value
    out['version'] = row['version']
    if ship:
        for key in SHIP_UNREAD:
            out.pop(key, None)
        if number(old.get('health')):
            out['older'] = {'version': str(old.get('version'))[:80], 'health': old['health']}
        out['weaponry'] = weaponry(row, old, gains or {})
        if not all(unchanged(row[k], old.get(k)) for k in ('speed', 'agility', 'fuel') if k in row):
            for key in SHIP_DERIVED:
                out.pop(key, None)
    elif not same:
        for key in ITEM_UNREAD:
            out.pop(key, None)
    return out


def read(path):
    with Path(path).open('rb') as f:
        raw = f.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError('The stats file is too large.')
    data = strict_small_json(raw.decode('utf-8'), max_depth=16)
    if not isinstance(data, dict) or data.get('format') != 'nexus-game-stats-v1':
        raise ValueError('This is not a stats file from the add-on.')
    version, rows = data.get('version'), []
    if not isinstance(version, str) or not VERSION.fullmatch(version):
        raise ValueError('The stats file has no usable game version.')
    for key in ('items', 'ships'):
        part = data.get(key)
        if not isinstance(part, list) or len(part) > MAX_ROWS:
            raise ValueError('The stats file is damaged.')
        for row in part:
            if not isinstance(row, dict) or not isinstance(row.get('uuid'), str) or row.get('version') != version \
                    or (key == 'items' and not TYPE.fullmatch(str(row.get('type')))):
                raise ValueError('The stats file is damaged.')
            rows.append((key == 'ships', row))
    return version, rows


def load(kb, path):
    """Save the file's figures as records of its version. Returns the report for the player."""
    version, rows = read(path)
    groups, gains = {}, {}
    for ship, row in rows:
        groups.setdefault('ships' if ship else 'items_' + row['type'], []).append(row)
    saved, skipped, newer = 0, 0, False
    for category, found in sorted(groups.items(), key=lambda g: (g[0] == 'ships', g[0])):   # ships last: their totals need the guns
        with APPLY_LOCK, tempfile.TemporaryDirectory() as folder:
            older = {}
            with kb.connect() as db:
                for (body,) in db.execute('SELECT body FROM records WHERE category=?', (category,)):
                    old = json.loads(body)
                    uid = old.get('uuid') if isinstance(old, dict) else None
                    if not isinstance(uid, str):
                        continue
                    if patch(old.get('version'))[:3] >= patch(version)[:3]:
                        # The Wiki (or an earlier load) already has this version or a later one; the Wiki's own rows are fuller.
                        if 'stats_file' not in old:
                            newer = True
                            older[uid] = None
                        continue
                    if uid not in older or older[uid] is not None and patch(old.get('version')) > patch(older[uid].get('version')):
                        older[uid] = old
            known = [(row, older[row['uuid']]) for row in found if older.get(row['uuid'])]
            if category != 'ships':
                gains.update({str(old.get('class_name')).casefold(): by for row, old in known if (by := gain(row, old))})
            new = [{**merged(row, old, category == 'ships', gains), 'stats_file': True} for row, old in known]
            skipped += len(found) - len(new)
            if not new:
                continue
            target = Path(folder) / 'stats.json'
            export(kb, [category], version, target, fetcher=lambda _category, _version, new=new: new)
            if target.exists():
                apply_delta(kb, target, hashlib.sha256(target.read_bytes()).hexdigest(), precommit=integrity_gate)
            saved += len(new)
    if not saved:
        return 'Nothing was loaded. ' + ('The Wiki records for this version are already here.' if newer else
                                         'Download the Wiki knowledge first, then load the stats file again.')
    return (f'Loaded stats for {saved} ships and parts, marked {version}. {skipped} entries without a matching Wiki record were left out. '
            'Older records are kept. Hull health is not in the file, so Nexus gives the older figure and says so.')
