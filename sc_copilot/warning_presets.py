"""Editable app defaults for confirmed HUD readings, keyed by ship nickname."""
import json
from .manual_awareness import DEFAULT_LIMITS, MIN_LIMITS, load_limits


def thresholds(shield, hull, hydrogen, quantum):
    return dict(shield_pct=shield, hull_pct=hull, hydrogen_fuel_pct=hydrogen,
                quantum_fuel_pct=quantum)


PRESETS = {
    'Everyday flight': DEFAULT_LIMITS.copy(),
    'Combat': thresholds(50, 75, 30, 25),
    'Mining': thresholds(35, 65, 35, 25),
    'Hauling': thresholds(40, 70, 25, 35),
    'Exploration': thresholds(30, 60, 40, 45),
}
SHARED = 'Use shared limits'
PREFIX = 'shipWarnings/'


def preset_name(limits):
    return next((name for name, values in PRESETS.items() if values == limits), 'Custom')


def ship_key(ship):
    # QSettings interprets slashes in keys as group separators.
    name = ' '.join(ship.split())
    if not 1 <= len(name) <= 64 or not name.isprintable():
        raise ValueError('Invalid ship nickname.')
    return PREFIX + name.casefold().encode('utf-8').hex()


def read_entry(settings, key):
    raw = settings.value(key)
    if not isinstance(raw, str) or len(raw) > 2048:
        return None
    try:
        data = json.loads(raw)
        name, limits = data['ship'], data['limits']
        if (isinstance(name, str) and ship_key(name) == key and isinstance(limits, dict)
                and limits.keys() == DEFAULT_LIMITS.keys()
                and all(type(v) is int and MIN_LIMITS[k] <= v <= 100 for k,v in limits.items())):
            return name, limits
    except (KeyError, ValueError, TypeError, RecursionError):
        pass
    return None


def ships(settings):
    return [entry[0] for key in settings.allKeys() if key.startswith(PREFIX)
            if (entry := read_entry(settings, key))]


def selected(settings, ship):
    if settings is None:
        return None
    entry = read_entry(settings, ship_key(ship)) if ship else None
    return entry[1] if entry else None


def save(settings, ship, limits, inherit=False):
    if ship:
        key = ship_key(ship)
        if inherit:
            settings.remove(key)
            limits = load_limits(settings)
        else:
            settings.setValue(key, json.dumps({'ship': ship, 'limits': limits}))
    else:
        for key, value in limits.items():
            settings.setValue('warnings/'+key, value)
    settings.sync()
    return limits
