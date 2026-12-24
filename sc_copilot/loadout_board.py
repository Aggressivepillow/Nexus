"""The Loadout page's figures: one ship, its hardpoints, the parts that fit each one and what changes (no Qt).

Everything comes from the saved records: the Wiki's download and any stats file loaded from the owner's add-on. Totals are
added up from the fitted parts' own figures, for the factory loadout and for the chosen one, so the two compare like with
like. A part without a figure is counted and said, never guessed. Nothing here talks to the game or the network.
Chosen parts are saved in DATA/loadouts.json.
"""
import json
import os
import re
from pathlib import Path

from .gameplay import at, numeric, patch, records
from .item_value import money, quotes, source_line, where
from .ship_catalog import ships
from .ship_pick import hull_of, newest_of

SHIPS_FILE = 'loadouts.json'
LIMIT = 1024 * 1024
MAX_DEPTH = 5
MAX_SHIPS = 500

# item type -> the group its hardpoint is listed under
GROUPS = {'WeaponGun': 'Weapons', 'Turret': 'Weapons', 'TurretBase': 'Turrets', 'MissileLauncher': 'Missiles', 'BombLauncher': 'Missiles',
          'Missile': 'Missiles', 'Bomb': 'Missiles', 'Shield': 'Shields', 'PowerPlant': 'Power', 'Cooler': 'Cooling',
          'QuantumDrive': 'Quantum drive', 'JumpDrive': 'Quantum drive', 'WeaponMining': 'Mining and salvage', 'SalvageHead': 'Mining and salvage',
          'UtilityTurret': 'Mining and salvage', 'ToolArm': 'Mining and salvage', 'TractorBeam': 'Mining and salvage', 'Radar': 'Sensors'}
ORDER = ('Weapons', 'Turrets', 'Missiles', 'Shields', 'Power', 'Cooling', 'Quantum drive', 'Mining and salvage', 'Sensors')

# part figures: (label, path in the item record, unit, whether more is better: True, False or None for neither)
FIGURES = {
    'WeaponGun': (('DPS', ('vehicle_weapon', 'damage', 'burst'), '', True), ('sustained', ('vehicle_weapon', 'damage', 'sustained_60s'), '', True),
                  ('alpha', ('vehicle_weapon', 'damage', 'alpha_total'), '', True), ('range', ('vehicle_weapon', 'range'), ' m', True)),
    'Missile': (('damage', ('missile', 'damage_total'), '', True), ('lock', ('missile', 'lock_time'), ' s', False), ('speed', ('missile', 'speed'), ' m/s', True)),
    'Shield': (('HP', ('shield', 'max_health'), '', True), ('regen', ('shield', 'regen_rate'), '/s', True)),
    'PowerPlant': (('power', ('power_plant', 'power_segment_generation'), '', True),),
    'Cooler': (('coolant', ('cooler', 'coolant_segment_generation'), '', True),),
    'QuantumDrive': (('speed', ('quantum_drive', 'standard_jump', 'drive_speed'), ' m/s', True), ('spool', ('quantum_drive', 'standard_jump', 'spool_up_time'), ' s', False),
                     ('fuel use', ('quantum_drive', 'quantum_fuel_requirement'), '', False)),
    'WeaponMining': (('laser power', ('mining_laser', 'laser_power', 'max'), '', True), ('range', ('vehicle_weapon', 'range'), ' m', True)),
}


# ---- records ------------------------------------------------------------------------------------------------------------

def fleet(kb):
    """{ship name: its newest ordinary record}."""
    return {row['name']: row for row in sorted(newest_of(list(ships(kb))), key=lambda r: r['name'].casefold())}


def kinds_of(port):
    """{type: allowed sub types (empty = any)} of a hardpoint."""
    out = {}
    for spec in port.get('compatible_types') or ():
        if isinstance(spec, dict) and isinstance(spec.get('type'), str):
            out[spec['type']] = tuple(s for s in spec.get('sub_types') or () if isinstance(s, str))
    if not out and isinstance(port.get('type'), str) and port['type']:
        out[port['type']] = ()
    return out


class Parts:
    """The saved parts, read once per type. One record per part: the newest."""
    def __init__(self, kb):
        self.kb, self.types, self.ids = kb, {}, {}

    def of(self, kind):
        if kind not in self.types:
            newest = {}
            for row in records(self.kb, 'items_' + kind) if re.fullmatch(r'[A-Za-z0-9_]{1,80}', kind) else ():
                key, name = row.get('uuid'), row.get('name')
                if not isinstance(key, str) or not isinstance(name, str) or not name.strip() or 'PLACEHOLDER' in name:
                    continue
                if key not in newest or patch(row.get('version')) >= patch(newest[key].get('version')):
                    newest[key] = row
            self.types[kind] = sorted(newest.values(), key=lambda r: r['name'].casefold())
            self.ids.update(newest)
        return self.types[kind]

    def get(self, ident, equipped=None):
        """The record with this id; `equipped` (a ship record's short note on a fitted part) says which type to read."""
        if ident not in self.ids and isinstance(equipped, dict) and isinstance(equipped.get('type'), str):
            self.of(equipped['type'])
        return self.ids.get(ident)


def tags(value):
    return {t.lstrip('$@').casefold() for t in value or () if isinstance(t, str)}


def fits(item, port, ship_tags=()):
    """Type, sub type, size and both sides' required tags, as the records state them."""
    kinds, size, sizes = kinds_of(port), item.get('size'), port.get('sizes') or {}
    kind = item.get('type')
    # Quantum drives and others are recorded with the sub type 'UNDEFINED', whatever the hardpoint asks for.
    if kind not in kinds or kinds[kind] and item.get('sub_type') not in (*kinds[kind], 'UNDEFINED', None, ''):
        return False
    low, high = sizes.get('min'), sizes.get('max')
    if not (numeric(size) and numeric(low) and numeric(high) and low <= size <= high):
        return False
    return tags(item.get('required_tags')) <= tags(port.get('port_tags')) | tags(ship_tags) and tags(port.get('required_tags')) <= tags(item.get('tags'))


def choices(parts, port, ship):
    """Every part the records say fits this hardpoint, strongest first, one per name."""
    best = {}
    for kind in kinds_of(port):
        if kind not in GROUPS:
            continue
        for row in parts.of(kind):
            if not fits(row, port, ship.get('port_tags')):
                continue
            old = best.get(row['name'].casefold())
            if old is None or (patch(row.get('version')), -len(str(row.get('class_name')))) > (patch(old.get('version')), -len(str(old.get('class_name')))):
                best[row['name'].casefold()] = row
    def strength(row):
        first = FIGURES.get(row.get('type'))
        return at(row, *first[0][1]) if first else None
    return sorted(best.values(), key=lambda r: (-(r.get('size') or 0), str(r.get('type')), -(strength(r) or 0), r['name'].casefold()))


# ---- hardpoints ---------------------------------------------------------------------------------------------------------

def label(name):
    """'hardpoint_gun_left_wing' -> 'Gun left wing'."""
    words = re.sub(r'(?i)\b(?:hardpoint|turret_weapon|attach)\b', ' ', re.sub(r'[_\s]+', ' ', str(name))).split()
    text = re.sub(r'\bmissilerack\b', 'missile rack', ' '.join(words).casefold())
    text = re.sub(r'^class \d+$', 'gun', re.sub(r'\b0+(?=\d)', '', text))
    return (text[:1].upper() + text[1:]) or 'Hardpoint'


def crew_turrets(ship):
    """Outer port names whose guns a second seat fires (the rest fire with the pilot's trigger)."""
    found = set()
    for group in (ship.get('turrets') or {}).values() if isinstance(ship.get('turrets'), dict) else ():
        for turret in group if isinstance(group, list) else ():
            if isinstance(turret, dict) and turret.get('is_pilot_slaveable') is not True:
                found.add(str(turret.get('hardpoint_name')).casefold())
    return found


def carried(ports, fitted):
    """A newly chosen mount or rack keeps the factory guns or missiles, port for port, where they fit."""
    had = [p.get('equipped_item') for p in fitted or () if isinstance(p, dict) and isinstance(p.get('equipped_item'), dict)]
    return [{**p, 'equipped_item': had[i] if i < len(had) else p.get('equipped_item')} for i, p in enumerate(q for q in ports or () if isinstance(q, dict))]


def slots(parts, ship, chosen=None):
    """The hardpoints of a ship with what is fitted: factory parts, or the ids in `chosen` ({path: id, '' = empty}).

    Each slot: path, label, group, depth, port, part (record or None), name, factory (id), changed, editable, crew.
    """
    chosen, out = chosen or {}, []
    seated = crew_turrets(ship)

    def walk(ports, prefix, depth, crew, group):
        seen = {}
        for port in ports or ():
            if not isinstance(port, dict) or not isinstance(port.get('name'), str) or depth > MAX_DEPTH:
                continue
            name = port['name']
            seen[name] = seen.get(name, 0) + 1
            path = prefix + name + (f'#{seen[name]}' if seen[name] > 1 else '')
            equipped = port.get('equipped_item') if isinstance(port.get('equipped_item'), dict) else None
            factory = (equipped or {}).get('uuid') or port.get('equipped_item_uuid') or ''
            kinds = kinds_of(port)
            shown = [k for k in kinds if k in GROUPS]
            seat = crew or (depth == 0 and (name.casefold() in seated or 'TurretBase' in kinds))
            mine = group or (GROUPS[shown[0]] if shown else None)
            if seat and mine in (None, 'Weapons'):
                mine = 'Turrets'
            # A crew turret is fixed while the guns in it can be swapped, so each port's own flag counts.
            editable = port.get('editable') is True
            ident = chosen[path] if path in chosen and editable else factory
            part = parts.get(ident, equipped) if ident else None
            if ident != factory and part is not None and not fits(part, port, ship.get('port_tags')):
                ident, part = factory, parts.get(factory, equipped) if factory else None
            changed = ident != factory
            inner = port.get('ports')
            if changed:
                inner = carried((part or {}).get('ports'), inner)
            if shown:
                shown_name = part['name'] if part else (equipped or {}).get('name') if ident else ''
                out.append({'path': path, 'label': label(name), 'group': mine, 'depth': depth, 'port': port, 'part': part,
                            'kind': (part or equipped or {}).get('type') or shown[0], 'id': ident, 'name': shown_name or '', 'factory': factory,
                            'factory_name': (equipped or {}).get('name') or '', 'changed': changed, 'editable': editable, 'crew': seat})
            # Ports inside a gun, a shield or a cooler are barrel and paint slots, not hardpoints.
            if (part or equipped or {}).get('type') not in ('WeaponGun', 'Missile', 'Shield', 'Cooler', 'PowerPlant', 'QuantumDrive', 'Radar'):
                walk(inner, path + '/', depth + 1 if shown else depth, seat, mine)

    walk(ship.get('ports'), '', 0, False, None)
    # By group, and inside a group as the ship lists them, so a mount stays above its guns.
    out.sort(key=lambda s: ORDER.index(s['group']) if s['group'] in ORDER else len(ORDER))
    return out


# ---- figures ------------------------------------------------------------------------------------------------------------

def number_text(value):
    if not numeric(value):
        return '—'
    if abs(value) >= 1e6:
        return f'{value / 1e6:,.1f} million'
    return f'{value:,.0f}' if abs(value) >= 100 or value == int(value) else f'{value:,.3g}'


def part_line(part):
    """'S3 · 546 DPS · 279 sustained · ...' from the record; missing figures are left out."""
    if not part:
        return ''
    bits = [f"S{part['size']:g}"] if numeric(part.get('size')) else []
    for name, path, unit, _ in FIGURES.get(part.get('type'), ()):
        value = at(part, *path)
        if numeric(value):
            bits.append(f'{number_text(value)}{unit} {name}')
    return ' · '.join(bits)


def price_line(part):
    buys, _ = quotes(part, 'price_buy') if part else ([], None)
    return f'From {money(buys[0][0])} at {where(buys[0][1], buys[0][2])}' if buys else ''


def shopping(fitted):
    """What the changed hardpoints mean buying: {'stops': [(shop, [(part, count, price each)])], 'total', 'parts', 'unpriced', 'source'}.

    Each part is listed at the cheapest shop that reports it, so the total is the lowest one reported, not the shortest trip.
    """
    wanted = {}
    for slot in fitted:
        if slot['changed'] and slot['id']:
            name = slot['name'] or 'Part with no record'
            wanted[name] = (slot['part'], wanted.get(name, (None, 0))[1] + 1)
    stops, unpriced, total, newest = {}, [], 0, None
    for name, (part, count) in sorted(wanted.items(), key=lambda w: w[0].casefold()):
        buys, info = quotes(part, 'price_buy') if part else ([], None)
        if not buys:
            unpriced.append((name, count))
            continue
        price, terminal, system = buys[0]
        stops.setdefault(where(terminal, system), []).append((name, count, price))
        total += price * count
        if info and (newest is None or (patch(info[0]), info[1] or '') > (patch(newest[0]), newest[1] or '')):
            newest = info
    return {'stops': sorted(stops.items(), key=lambda s: (-len(s[1]), s[0])), 'total': total,
            'parts': sum(count for _, count in wanted.values()), 'unpriced': unpriced, 'source': source_line(newest)}


def shopping_lines(found):
    """[(heading or '', line)] for the card and the clipboard: a heading per shop, then its parts, then the total."""
    if not found['parts']:
        return []
    def bought(name, count, price=None):
        text = f'{count} x {name}' if count > 1 else name
        return text if price is None else f'{text}, {money(price)}' + (' each' if count > 1 else '')
    lines = []
    for shop, items in found['stops']:
        lines.append((shop, ''))
        lines += [('', bought(*item)) for item in items]
    if found['unpriced']:
        lines.append(('No shop price recorded', ''))
        lines += [('', bought(*item)) for item in found['unpriced']]
    if found['stops']:
        lines.append(('', f"Total {money(found['total'])}" + (' for the parts with a price' if found['unpriced'] else '')))
    return lines


def data_version(row):
    return str((row or {}).get('version') or '').split('-')[0][:20]


def added(found, kinds, path, crew=None):
    """(sum, how many parts should have had the figure but don't, how many parts)."""
    total, missing, count = 0, 0, 0
    for slot in found:
        if slot['kind'] not in kinds or not slot['id'] or crew is not None and slot['crew'] is not crew:
            continue
        count += 1
        value = at(slot['part'], *path)
        if numeric(value):
            total += value
        else:
            missing += 1
    return total, missing, count


# (label, part types, path, crew seat or None, unit, more is better)
TOTALS = (
    ('Pilot damage per second', ('WeaponGun',), ('vehicle_weapon', 'damage', 'burst'), False, '', True),
    ('Pilot sustained damage per second', ('WeaponGun',), ('vehicle_weapon', 'damage', 'sustained_60s'), False, '', True),
    ('Pilot alpha damage', ('WeaponGun',), ('vehicle_weapon', 'damage', 'alpha_total'), False, '', True),
    ('Turret damage per second', ('WeaponGun',), ('vehicle_weapon', 'damage', 'burst'), True, '', True),
    ('Turret sustained damage per second', ('WeaponGun',), ('vehicle_weapon', 'damage', 'sustained_60s'), True, '', True),
    ('Missile damage carried', ('Missile',), ('missile', 'damage_total'), None, '', True),
    ('Shield HP, all generators', ('Shield',), ('shield', 'max_health'), None, '', True),
    ('Shield regeneration, all generators', ('Shield',), ('shield', 'regen_rate'), None, '/s', True),
    ('Power made (segments)', ('PowerPlant',), ('power_plant', 'power_segment_generation'), None, '', True),
    ('Coolant made (segments)', ('Cooler',), ('cooler', 'coolant_segment_generation'), None, '', True),
)


def row(name, value, factory=None, unit='', better=True, note=''):
    """One line of figures: {'name','value','was','good','note'}; 'was' and 'good' only when the value differs from the factory one."""
    was, good = '', None
    if numeric(value) and numeric(factory) and abs(value - factory) > max(abs(factory) * .001, .001):
        was = number_text(factory) + unit
        good = None if better is None else (value > factory) is better
    return {'name': name, 'value': number_text(value) + unit if numeric(value) else str(value or '—'), 'was': was, 'good': good, 'note': note}


def totals(stock, fitted):
    out = []
    for name, kinds, path, crew, unit, better in TOTALS:
        before, _, had = added(stock, kinds, path, crew)
        after, missing, have = added(fitted, kinds, path, crew)
        if not had and not have:
            continue
        note = f'{missing} of {have} fitted parts have no figure, so this is at least this much' if missing else ''
        value = None if missing and missing == have else after
        out.append(row(name, value, before, unit, better, note))
    count = added(fitted, ('Missile',), ('missile', 'damage_total'))[2], added(stock, ('Missile',), ('missile', 'damage_total'))[2]
    if any(count):
        out.append(row('Missiles carried', count[0], count[1]))
    mass = [sum(s['part']['mass'] for s in found if s['part'] and numeric(s['part'].get('mass'))) for found in (stock, fitted)]
    if mass[0] != mass[1]:
        out.append(row('Weight of fitted parts', mass[1], mass[0], ' kg', False))
    return out


def drive(found):
    return next((s['part'] for s in found if s['kind'] == 'QuantumDrive' and s['part']), None)


# (card, ((label, path in the ship record, unit), ...))
SHIP = (
    ('Ship', (('Maker', ('manufacturer', 'name'), ''), ('Role', ('role',), ''), ('Career', ('career',), ''), ('Smallest crew', ('crew', 'min'), ''),
              ('Length', ('sizes', 'length'), ' m'), ('Width', ('sizes', 'beam'), ' m'), ('Height', ('sizes', 'height'), ' m'),
              ('Weight', ('mass_total',), ' kg'), ('Cargo', ('cargo_capacity',), ' SCU'), ('Ore', ('ore_capacity',), ''),
              ('Pledge price', ('msrp',), ' USD'), ('Insurance claim (minutes)', ('insurance', 'claim_time'), ''))),
    ('Flight', (('SCM speed', ('speed', 'scm'), ' m/s'), ('Top speed', ('speed', 'max'), ' m/s'), ('Boost forward', ('speed', 'boost_forward'), ' m/s'),
                ('Boost backward', ('speed', 'boost_backward'), ' m/s'), ('Time to SCM', ('speed', 'zero_to_scm'), ' s'),
                ('Time to top speed', ('speed', 'zero_to_max'), ' s'), ('Pitch', ('agility', 'pitch'), '°/s'), ('Yaw', ('agility', 'yaw'), '°/s'),
                ('Roll', ('agility', 'roll'), '°/s'), ('Pitch boosted', ('agility', 'pitch_boosted'), '°/s'),
                ('Yaw boosted', ('agility', 'yaw_boosted'), '°/s'), ('Roll boosted', ('agility', 'roll_boosted'), '°/s'))),
    ('Signature and fuel', (('Infrared', ('emission', 'ir'), ''), ('Electromagnetic, idle', ('emission', 'em_idle'), ''),
                            ('Electromagnetic, most', ('emission', 'em_max'), ''), ('Cross section', ('cross_section_max',), ''),
                            ('Hydrogen fuel', ('fuel', 'capacity'), ''), ('Quantum fuel', ('quantum', 'quantum_fuel_capacity'), ''))),
)
# What the chosen parts would change but the records can't recompute.
FACTORY_ONLY = 'Weight and signature are for the factory parts.'


def quantum_rows(ship, stock, fitted):
    old, new = drive(stock), drive(fitted)
    reach = at(ship, 'quantum', 'quantum_range')
    out = []
    before, after = (at(d, 'quantum_drive', 'quantum_fuel_requirement') for d in (old, new))
    if numeric(reach):
        value = reach if before == after else reach * before / after if numeric(before) and numeric(after) and after else None
        out.append(row('Quantum range (million km)', None if value is None else value / 1e9, reach / 1e9))
    for name, key, unit, better in (('Quantum speed (km/s)', 'drive_speed', '', True), ('Spool time', 'spool_up_time', ' s', False),
                                    ('Cooldown', 'cooldown_time', ' s', False)):
        was, now = (at(d, 'quantum_drive', 'standard_jump', key) for d in (old, new))
        if key == 'drive_speed':
            was, now = (v / 1000 if numeric(v) else None for v in (was, now))
        if numeric(now) or numeric(was):
            out.append(row(name, now, was, unit, better))
    return out


def sheet(ship, stock, fitted):
    """[(card title, [rows])] for the ship: the loadout totals, then everything the ship record states."""
    cards = [('Weapons, shields and power', totals(stock, fitted))]
    hull, older = hull_of(ship)
    armor = ship.get('armor') if isinstance(ship.get('armor'), dict) else {}
    defence = [row('Hull HP', hull, note=f'From version {older}; the newer stats file has none' if older else ''),
               row('Armor HP', armor.get('health'))]
    for kind in ('physical', 'energy', 'distortion'):
        taken = at(armor, 'damage_multiplier', kind)
        if numeric(taken):
            defence.append({'name': f'Armor lets through, {kind}', 'value': f'{taken * 100:.0f}%', 'was': '', 'good': None, 'note': ''})
    cards.append(('Hull and armor', defence))
    cards.append(('Quantum travel', quantum_rows(ship, stock, fitted)))
    for title, fields in SHIP:
        lines = []
        for name, path, unit in fields:
            value = at(ship, *path)
            if isinstance(value, str) and value.strip():
                lines.append({'name': name, 'value': value.strip()[:80], 'was': '', 'good': None, 'note': ''})
            elif numeric(value):
                lines.append(row(name, value, unit=unit))
            else:
                lines.append(row(name, None))
        cards.append((title, lines))
    return [(title, lines) for title, lines in cards if lines]


def note(ship, fitted):
    """Which game version the figures on screen come from."""
    ours = data_version(ship) or 'unknown'
    older = sum(1 for s in fitted if s['part'] and patch(s['part'].get('version'))[:3] < patch(ship.get('version'))[:3])
    text = f'Ship figures: game version {ours}.'
    if older:
        text += f' {older} fitted part{"s have" if older != 1 else " has"} only older figures (marked).'
    if ship.get('stats_file'):
        text += ' Loaded from your stats file; hull HP is older.' if hull_of(ship)[1] else ' Loaded from your stats file.'
    return text


# ---- saved loadouts -----------------------------------------------------------------------------------------------------

def read(folder):
    """{'last': ship name, 'ships': {name: {path: id}}}; anything unreadable is left out."""
    out = {'last': '', 'ships': {}}
    try:
        with (Path(folder) / SHIPS_FILE).open('rb') as f:
            raw = f.read(LIMIT + 1)
        data = json.loads(raw.decode('utf-8')) if len(raw) <= LIMIT else None
    except (OSError, ValueError, RecursionError):
        return out
    if isinstance(data, dict):
        if isinstance(data.get('last'), str):
            out['last'] = data['last'][:200]
        saved = data.get('ships') if isinstance(data.get('ships'), dict) else {}
        for name, picks in list(saved.items())[:MAX_SHIPS]:
            if isinstance(picks, dict):
                out['ships'][name] = {k: v for k, v in picks.items() if isinstance(v, str) and len(k) <= 500 and len(v) <= 80}
    return out


def write(folder, data):
    path = Path(folder) / SHIPS_FILE
    raw = json.dumps(data, ensure_ascii=False, indent=1).encode('utf-8')
    if len(raw) > LIMIT:
        raise ValueError('Too many saved loadouts.')
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp')
    temp.write_bytes(raw)
    os.replace(temp, path)
