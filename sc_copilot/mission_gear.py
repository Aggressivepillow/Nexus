"""User-declared mission blockers and local replacement candidates."""
from collections import Counter
import sqlite3

from .editor import editable_leaf
from .gameplay import named, records
from .operations import assess_records
from .planning import ports

PARTS = {'Mining laser': 'WeaponMining', 'Ship gun': 'WeaponGun', 'Quantum drive': 'QuantumDrive',
         'Shield': 'Shield', 'Power plant': 'PowerPlant', 'Cooler': 'Cooler',
         'Missile launcher': 'MissileLauncher', 'Other equipment': None}


def valid(value):
    return isinstance(value, str) and 0 < len(value) <= 120 and value.isprintable()


def alternatives(kb, ship, kind, installed):
    if kb is None or not kind:
        return []
    try:
        hull = named(kb, 'ships', ship)
        mounts = list(ports(hull))
        counts = Counter(str(p.get('name')).casefold() for p in mounts)
        mounts = [p for p in mounts if valid(p.get('name')) and counts[p['name'].casefold()] == 1
                  and editable_leaf(p)]
        if not mounts:
            return []
        items = records(kb, 'items_' + kind)
        names = Counter(str(item.get('name')).casefold() for item in items)
        choices = []
        for item in sorted(items, key=lambda row: str(row.get('name')).casefold()):
            name = item.get('name')
            if not valid(name) or names[name.casefold()] != 1 or item.get('ports'):
                continue
            if name.casefold() in installed:
                continue
            for port in mounts:
                reasons, unknown = assess_records(hull, port, kind, item)
                if not reasons and not unknown:
                    choices.append(f"{name} on {port['name']} ({hull['version']})")
                    break
            if len(choices) == 2:
                break
        return choices
    except (sqlite3.Error, OSError, ValueError, TypeError, AttributeError, RecursionError, OverflowError):
        return []


def review(kb, ship, supported, row, gaps):
    if not supported:
        return []
    if not row:
        return ['No installed loadout recorded. Verify equipment before departure.']
    lines = ['Loadout reported ' + row[0] + '. Check current equipment in game.']
    installed = {line.strip().casefold() for field in row[1:] for line in field.splitlines()}
    cache = {}
    for role in supported:
        part = gaps.get(role)
        if not part:
            continue
        if part not in cache:
            cache[part] = alternatives(kb, ship, PARTS[part], installed)
        choices = cache[part]
        detail = 'Snapshot candidates to verify · ' + ', '.join(choices) if choices else 'No verified local candidate.'
        lines.append(f'{role} excluded · missing {part}. {detail}')
    return lines
