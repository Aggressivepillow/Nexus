"""Stock snapshot hints for manual mission planning."""
from dataclasses import dataclass
import re
import sqlite3

from .gameplay import at, named, numeric


@dataclass(frozen=True)
class Stock:
    summary: str = 'No unique local ship match. Use the catalog name or enter details manually.'
    cargo: int | None = None
    suggestions: tuple = ()


def clean(value):
    return value.strip() if isinstance(value, str) and value.isprintable() and len(value) <= 120 else ''


def lookup(kb, ship):
    if kb is None:
        return Stock()
    try:
        row = named(kb, 'ships', ship)
    except (ValueError, TypeError, OSError, sqlite3.Error, RecursionError):
        return Stock()
    name = clean(at(row, 'name'))
    if not name:
        return Stock()
    version = clean(row.get('version')) or 'version unknown'
    role = clean(row.get('role'))
    parts = [f'Stock · {name} ({version})']
    if role:
        parts.append(role)

    def spec(path, label, unit=''):
        value = at(row, *path.split('.'))
        if type(value) in (float, int) and 0 <= value <= 10**12 and numeric(value):
            parts.append(f'{label} {value}{unit}')
            return value
        return None

    cargo = spec('cargo_capacity', 'Cargo', ' SCU')
    ore = spec('ore_capacity', 'Ore capacity')
    spec('quantum.quantum_fuel_capacity', 'Quantum fuel capacity')
    spec('speed.scm', 'SCM', ' m/s')
    spec('shield_hp', 'Shield HP')
    words = set(re.findall('[a-z]+', role.casefold()))
    suggestions = []
    if cargo or words & {'cargo', 'freight', 'hauling', 'hauler'}:
        suggestions.append('Hauling')
    if ore or 'mining' in words:
        suggestions.append('Mining')
    if words & {'fighter', 'combat', 'bomber', 'interceptor'}:
        suggestions.append('Combat')
    if words & {'exploration', 'explorer', 'pathfinder'}:
        suggestions.append('Exploration')
    capacity = int(cargo) if cargo is not None and int(cargo) == cargo else None
    return Stock(' · '.join(parts), capacity, tuple(suggestions))
