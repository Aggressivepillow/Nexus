"""What the saved records say about the things on a 3D model, and what a build adds up to (no Qt).

A converted item is matched to a record by its id (the game's class name), else by its exact name. Figures come from those
records only; a thing without a record, or a figure a record lacks, is said and never filled in.
"""
from . import loadout_board as board
from .gameplay import at, numeric, patch, records
from .outfit import carry, piece_lines, space

# socket type -> the record categories a thing in it can be listed under
CATEGORIES = {'ship_gun': ('items_WeaponGun',), 'missile_rack': ('items_MissileLauncher',), 'rifle': ('items_WeaponPersonal',),
              'pistol': ('items_WeaponPersonal',), 'knife': ('items_WeaponPersonal', 'items_Knife'),
              'grenade': ('items_WeaponPersonal', 'items_Grenade'), 'magazine': ('items_WeaponAttachment',),
              'pen': ('items_FPS_Consumable',), 'flare': ('items_WeaponPersonal', 'items_Gadget'),
              'backpack': ('items_Char_Armor_Backpack',), 'helmet': ('items_Char_Armor_Helmet',),
              'torso': ('items_Char_Armor_Torso',), 'arms': ('items_Char_Armor_Arms',), 'legs': ('items_Char_Armor_Legs',),
              'undersuit': ('items_Char_Armor_Undersuit',)}
ARMOR = ('backpack', 'helmet', 'torso', 'arms', 'legs', 'undersuit')
NO_RECORD = 'No record for this in the saved knowledge.'


class Records:
    """Each category is read once. One record per class name and per name: the newest."""
    def __init__(self, kb):
        self.kb, self.categories = kb, {}

    def index(self, category):
        if category not in self.categories:
            found = {}
            for row in records(self.kb, category):
                for field in ('class_name', 'name'):
                    value = row.get(field)
                    if not isinstance(value, str) or not value.strip():
                        continue
                    key = (field, value.casefold())
                    if key not in found or patch(row.get('version')) >= patch(found[key].get('version')):
                        found[key] = row
            self.categories[category] = found
        return self.categories[category]

    def match(self, item):
        """The record of a converted item, or None."""
        for field, value in (('class_name', item['id']), ('name', item['name'])):
            for category in CATEGORIES.get(item['type'], ()):
                row = self.index(category).get((field, value.casefold()))
                if row is not None:
                    return row
        return None


def title(item, row):
    """The record's name; the converter's where there is no record."""
    name = (row or {}).get('name')
    return name if isinstance(name, str) and name.strip() else item['name']


def strength(row):
    """Damage per second where the record states one, for sorting strongest first; else 0."""
    modes = at(row, 'personal_weapon', 'modes')
    value = at(row, 'vehicle_weapon', 'damage', 'burst')
    if not numeric(value) and isinstance(modes, list) and modes:
        value = at(modes[0], 'damage_per_second')
    return value if numeric(value) else 0


def fps_line(row):
    gun = row.get('personal_weapon') if isinstance(row.get('personal_weapon'), dict) else {}
    modes = gun.get('modes') if isinstance(gun.get('modes'), list) else []
    dps = modes[0].get('damage_per_second') if modes and isinstance(modes[0], dict) else None
    out = []
    for value, text in ((dps, '{} DPS'), (gun.get('damage_per_shot'), '{} a shot'), (gun.get('rpm'), '{} rpm'),
                        (gun.get('capacity'), '{} rounds'), (gun.get('effective_range'), '{} m')):
        if numeric(value) and value:
            out.append(text.format(board.number_text(value)))
    return ' · '.join(out)


def short(item, row):
    """One line of figures for a list."""
    if row is None:
        return ''
    if item['type'] == 'ship_gun':
        return board.part_line(row)
    if item['type'] == 'missile_rack':
        ports = row.get('ports')
        count = len(ports) if isinstance(ports, list) else 0
        return f'{count} missile{"" if count == 1 else "s"}' if count else ''
    if item['type'] in ARMOR:
        return next(iter(piece_lines(row)), '') if row.get('description_data') else ''
    return fps_line(row)


def lines(item, row):
    """Everything worth showing about one thing."""
    if row is None:
        return [NO_RECORD]
    out = []
    if item['type'] in ARMOR:
        out += piece_lines(row)
    else:
        first = short(item, row)
        out += first.split(' · ') if first else []
    maker = at(row, 'manufacturer', 'name')
    if isinstance(maker, str) and maker.strip():
        out.append(f'Made by {maker.strip()[:60]}')
    if numeric(row.get('mass')):
        out.append(f'Weighs {row["mass"]:g} kg')
    if item['type'] not in ARMOR:
        price = board.price_line(row)
        out.append(price or 'No shop reports selling it')
    version = board.data_version(row)
    if version:
        out.append(f'Figures from game version {version}')
    return out


# (label, socket types, path in the record)
SUMS = (('Gun damage per second', ('ship_gun',), ('vehicle_weapon', 'damage', 'burst')),
        ('Gun sustained damage per second', ('ship_gun',), ('vehicle_weapon', 'damage', 'sustained_60s')),
        ('Gun alpha damage', ('ship_gun',), ('vehicle_weapon', 'damage', 'alpha_total')))


def added(fitted, kinds, path):
    """(sum, how many of those things lack the figure, how many things) over [(socket type, record or None)]."""
    total, missing, count = 0, 0, 0
    for kind, row in fitted:
        if kind in kinds:
            count += 1
            value = at(row, *path)
            if numeric(value):
                total += value
            else:
                missing += 1
    return total, missing, count


def totals(build, stock):
    """Lines of {'name','value','was','good','note'} for a build against what the model came with.
    Both are [(socket type, record or None)] for the filled sockets."""
    out = []
    for name, kinds, path in SUMS:
        now, missing, have = added(build, kinds, path)
        before, _, had = added(stock, kinds, path)
        if have or had:
            note = f'{missing} of {have} have no figure, so this is at least this much' if missing else ''
            out.append(board.row(name, None if have and missing == have else now, before, note=note))
    if not build and not stock:
        return out
    now, missing, have = added(build, tuple(CATEGORIES), ('mass',))
    if have > missing:
        note = f'{missing} of {have} have no figure' if missing else ''
        out.append(board.row('Weight of what is fitted', now, added(stock, tuple(CATEGORIES), ('mass',))[0], ' kg', False, note))
    priced = [board.quotes(row, 'price_buy')[0] for _, row in build if row is not None]
    if priced:
        unsold = sum(1 for p in priced if not p) + sum(1 for _, row in build if row is None)
        total = sum(p[0][0] for p in priced if p)
        out.append(board.row('Shop price of what is fitted', board.money(total) if total else None,
                             note=f'{unsold} with no shop reports' if unsold else ''))
    room = [c for c in (carry(row) for _, row in build if row is not None) if c is not None]
    if room:
        out.append(board.row('Carrying room', space(sum(room))))
    return out
