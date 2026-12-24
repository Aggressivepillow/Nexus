"""Load a stats file from the owner's separate add-on into the saved records.

The file ({'format': 'nexus-game-stats-v1', 'version', 'items', 'ships', and from newer readers 'gear' for what a
player carries or wears}) holds figures for one game version, in the shape
of the Wiki records. Nexus never opens the game's files itself. Each row becomes a new record for that version beside the
Wiki's older one, which is kept:
- names, shops, ports, sizes and texts come from the newest Wiki record with the same UUID; a row without one is skipped;
- a stat block whose stated figures all equal the older record's is kept whole;
- a changed block holds only the file's figures, so an old number never carries the new version;
- ship hull health and hull parts are not in the file and are left out; the older hull figure stays under 'older';
- a ship's gun totals, for the pilot and for the turrets, are added up again from the older record's list of guns with the new
  figures of those guns; missiles by their change in damage. Only when the factory guns (or missiles) are the same as before and
  every one of them has a new figure. Otherwise the total is left out.
"""
import copy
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
MAX_GEAR = 12000   # FPS weapons, attachments, armor and clothing have many colour variants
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


MEASURES = {'dps': 'dps_total', 'sustained_dps': 'sustained_dps_total', 'alpha': 'alpha_total'}


def figures(row):
    """{'dps', 'sustained_dps', 'alpha'} of a gun record or {'damage'} of a missile record, only what is stated and above zero."""
    gun = row.get('vehicle_weapon') if isinstance(row.get('vehicle_weapon'), dict) else {}
    hurt = gun.get('damage') if isinstance(gun.get('damage'), dict) else {}
    boom = row.get('missile') if isinstance(row.get('missile'), dict) else {}
    found = {'dps': hurt.get('burst'), 'sustained_dps': hurt.get('sustained_60s'), 'alpha': hurt.get('alpha_total'), 'damage': boom.get('damage_total')}
    return {k: v for k, v in found.items() if number(v) and v > 0}


def gains(row, old):
    """How much each figure of a gun or missile changed."""
    new, was = figures(row), figures(old)
    return {k: v / was[k] for k, v in new.items() if k in was}


def factor(names, changed, key):
    """How much one figure of all these guns or missiles changed, or None when there is no single answer."""
    found = [changed.get(n, {}).get(key) for n in names]
    return sum(found) / len(found) if found and None not in found and max(found) - min(found) <= .02 * max(found) else None


def total(guns, key, changed):
    """The new sum of one figure over the older record's list of guns, or None when a gun that had the figure has no new one."""
    out = 0
    for gun in guns:
        if number(gun.get(key)) and gun[key] > 0:
            by = changed.get(str(gun.get('class_name')).casefold(), {}).get(key)
            if not by:
                return None
            out += gun[key] * by
    return round(out, 1) or None


def listed(block):
    guns = block.get('weapons') if isinstance(block, dict) else None
    return [g for g in guns if isinstance(g, dict)] if isinstance(guns, list) else []


def armament(row, old, changed):
    """(weaponry, turrets) for the new version: the older record's lists of guns with the new figures of those guns."""
    had = old.get('weaponry') if isinstance(old.get('weaponry'), dict) else {}
    turrets = {k: [t for t in v if isinstance(t, dict)] for k, v in (old.get('turrets') if isinstance(old.get('turrets'), dict) else {}).items()
               if isinstance(v, list)}
    stock, factory = {}, row.get('factory') if isinstance(row.get('factory'), dict) else {}
    for key, kind in (('guns', 'WeaponGun'), ('missiles', 'Missile')):
        listed_names = factory.get(key) if isinstance(factory.get(key), list) else []
        names = sorted(n.casefold() for n in listed_names if isinstance(n, str))
        stock[key] = names if names == fitted(old, kind) else []
    pilot, crew = listed(had.get('fixed_weapons')), []
    for turret in (t for group in turrets.values() for t in group):
        (pilot if turret.get('is_pilot_slaveable') is True else crew).extend(listed(turret))
    # Each gun of the ship is in exactly one of the two lists, or the lists are not used.
    whole = bool(stock['guns']) and sorted(str(g.get('class_name')).casefold() for g in pilot + crew) == stock['guns']
    out = {}
    for side, guns in (('pilot', pilot), ('turret', crew)):
        for key in MEASURES:
            name = f'{side}_{key}'
            if not number(had.get(name)):
                continue
            adds_up = whole and abs(sum(g[key] for g in guns if number(g.get(key))) - had[name]) <= max(1, .01 * had[name])
            alike = factor(stock['guns'], changed, key)
            new = total(guns, key, changed) if adds_up else had[name] * alike if alike else None
            if new:
                out[name] = round(new, 1)
    for turret in (t for group in turrets.values() for t in group):
        guns = listed(turret)
        for key in ('weapons', *MEASURES.values()):
            turret.pop(key, None)
        if whole:
            turret.update({name: new for key, name in MEASURES.items() if (new := total(guns, key, changed))})
    rack, missiles = had.get('missiles'), factor(stock['missiles'], changed, 'damage')
    if missiles and isinstance(rack, dict):
        out['missiles'] = {'count': rack.get('count')}
        if number(had.get('total_missile_damage')):
            out['total_missile_damage'] = round(had['total_missile_damage'] * missiles, 1)
    return out if had else None, turrets


def merged(row, old, ship, changed=None):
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
        weaponry, turrets = armament(row, copy.deepcopy(old), changed or {})
        out.update({'weaponry': weaponry, **({'turrets': turrets} if 'turrets' in old else {})})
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
    for key, most in (('items', MAX_ROWS), ('ships', MAX_ROWS), ('gear', MAX_GEAR)):
        part = data.get(key, [] if key == 'gear' else None)
        if not isinstance(part, list) or len(part) > most:
            raise ValueError('The stats file is damaged.')
        for row in part:
            if not isinstance(row, dict) or not isinstance(row.get('uuid'), str) or row.get('version') != version \
                    or (key != 'ships' and not TYPE.fullmatch(str(row.get('type')))):
                raise ValueError('The stats file is damaged.')
            rows.append((key == 'ships', row))
    return version, rows


def load(kb, path):
    """Save the file's figures as records of its version. Returns the report for the player."""
    version, rows = read(path)
    groups, changed = {}, {}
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
                changed.update({str(old.get('class_name')).casefold(): gains(row, old) for row, old in known})
            new = [{**merged(row, old, category == 'ships', changed), 'stats_file': True} for row, old in known]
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
