"""User-declared mission blockers and local replacement candidates."""
from collections import Counter
import re
import sqlite3

from . import eastern
from .editor import editable_leaf
from .gameplay import category_query, named, records
from .operations import assess_records
from .planning import ports
from .mission_shopping import budget, candidate

PARTS = {'Mining laser': 'WeaponMining', 'Ship gun': 'WeaponGun', 'Quantum drive': 'QuantumDrive',
         'Shield': 'Shield', 'Power plant': 'PowerPlant', 'Cooler': 'Cooler',
         'Missile launcher': 'MissileLauncher', 'Other equipment': None}


def valid(value):
    return isinstance(value, str) and 0 < len(value) <= 120 and value.isprintable()


def alternatives(kb, ship, kind, installed, limit=2):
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
        for item in items:
            name = item.get('name')
            if not valid(name) or names[name.casefold()] != 1 or item.get('ports'):
                continue
            if normalize(name) in installed:
                continue
            for port in mounts:
                reasons, unknown = assess_records(hull, port, kind, item)
                if not reasons and not unknown:
                    choices.append(candidate(item, port))
                    break
        return sorted(choices, key=lambda choice: choice.order())[:limit]
    except (sqlite3.Error, OSError, ValueError, TypeError, AttributeError, RecursionError, OverflowError):
        return []


# These are planning prompts. Individual contracts can use different equipment.
CHECKS = {
    'Mining': ('Mining laser',),
    'Combat': ('Ship gun', 'Missile launcher'),
    'Hauling': ('Quantum drive',),
    'Exploration': ('Quantum drive',),
}
LABELS = {
    'Mining laser': ('mining laser', 'mining head'),
    'Ship gun': ('ship gun', 'laser cannon', 'laser repeater', 'ballistic cannon', 'ballistic gatling'),
    'Missile launcher': ('missile launcher', 'missile rack'),
    'Quantum drive': ('quantum drive', 'qt drive'),
}


def normalize(text):
    return ' '.join(text.casefold().split())


def entries(row):
    names = set()
    for field in row[1:]:
        for line in field.splitlines():
            name = re.sub(r'^[1-9][0-9]*\s*[x×]\s*', '', normalize(line))
            if name:
                names.add(name)
    return names


def recognized(kb, names):
    found = {part for part, labels in LABELS.items()
             if any(label in names or label + 's' in names for label in labels)}
    if kb is None:
        return found
    # Only read names, never the item payloads, for this classification pass.
    matches = {}
    try:
        with kb.connect() as db:
            for part in LABELS:
                category = 'items_' + PARTS[part]
                for (name,) in db.execute('SELECT name FROM records WHERE records MATCH ? AND category=?',
                                          (category_query(category), category)):
                    if valid(name) and normalize(name) in names:
                        matches.setdefault(normalize(name), set()).add(part)
    except (OSError, sqlite3.Error, AttributeError, TypeError):
        return found
    for kinds in matches.values():
        if len(kinds) == 1:
            found.update(kinds)
    return found


def analyze(kb, supported, row, gaps):
    if not row or not any(field.strip() for field in row[1:]):
        return {}
    roles = [role for role in supported if role in CHECKS and role not in gaps]
    if not roles:
        return {}
    found = recognized(kb, entries(row))
    hints = {}
    for role in roles:
        parts = CHECKS[role]
        if not found.intersection(parts):
            requirement = ' or '.join(parts)
            qualifier = ' for quantum travel' if role in ('Hauling', 'Exploration') else ''
            hints[role] = f'{role} · check {requirement}{qualifier}. No matching loadout entry recognized.'
    return hints


def review(kb, ship, supported, row, gaps):
    if not supported:
        return []
    if not row:
        return ['No installed loadout recorded. Verify equipment before departure.']
    lines = ['Loadout reported ' + eastern.shown(row[0]) + '. Check current equipment in game.']
    installed = entries(row)
    hints = analyze(kb, supported, row, gaps)
    cache = {}
    for role in supported:
        part = gaps.get(role)
        if role in hints:
            part = CHECKS[role][0]
        if not part:
            continue
        if part not in cache:
            cache[part] = alternatives(kb, ship, PARTS[part], installed)
        choices = cache[part]
        detail = 'Snapshot candidates to verify · ' + ' | '.join(choice.display() for choice in choices) if choices else 'No verified local candidate.'
        if role in hints:
            lines.append(hints[role] + (' ' + detail if choices else ''))
        else:
            lines.append(f'{role} excluded · missing {part}. {detail}')
    reported = {gaps[role] for role in supported if role in gaps}
    lines.extend(budget(cache, reported))
    return lines
