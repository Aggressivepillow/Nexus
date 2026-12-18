"""Directed shopping estimates. Never infer connectivity from proximity."""
from collections import Counter, defaultdict
import sqlite3

from .gameplay import at, named, numeric, records
from .location_intelligence import records as locations, name
from .operations import exact_patch
from .planning import ports


def positive(value):
    return type(value) in (int, float) and 0 < value <= 10**12 and numeric(value)


def speeds(kb, hull):
    result = {'scm': at(hull, 'speed', 'scm')}
    speed = at(hull, 'quantum', 'speed_m_s')
    if not positive(speed):
        ids = [p.get('equipped_item_uuid') for p in ports(hull) if p.get('type') == 'QuantumDrive']
        if len(ids) == 1 and ids[0]:
            drives = [r for r in records(kb, 'items_QuantumDrive') if r.get('uuid') == ids[0]
                      and exact_patch(r) and r['version'] == hull['version']]
            if len(drives) == 1:
                jump = at(drives[0], 'quantum_drive', 'standard_jump')
                speed = at(jump, 'drive_speed_m_s')
                if speed is None and at(jump, 'drive_speed_unit') == 'm/s':
                    speed = at(jump, 'drive_speed')
    result['quantum'] = speed
    return {k:v for k,v in result.items() if positive(v)}


def estimates(kb, ship):
    hull = named(kb, 'ships', ship)
    if not exact_patch(hull):
        return {}
    version = hull['version']
    velocity = speeds(kb, hull)
    rows = locations(kb, version)
    counts = Counter(title.casefold() for title, _, _ in rows)
    places = {title:row for title,row,_ in rows if counts[title.casefold()] == 1
              and row.get('block_travel') in (None, False, 0) and title == row.get('name')}
    links = defaultdict(set)
    for origin, row in places.items():
        routes = row.get('routes')
        if not isinstance(routes, list):
            continue
        for link in routes[:2000]:
            dest = name(at(link, 'destination'))
            mode, km = at(link, 'mode'), at(link, 'distance_km')
            if dest in places and mode in ('scm','quantum') and positive(km) and not link.get('block_travel'):
                links[origin,dest].add((mode,km))
                if len(links) > 2000:
                    raise ValueError('Too many snapshot routes.')
    with kb.connect() as db:
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='plan_distances'").fetchone():
            for a,b,mode,km in db.execute('SELECT origin,destination,mode,km FROM plan_distances WHERE version=?',(version,)):
                if a in places and b in places and positive(km):
                    links[a,b] = {(mode,km)}
    result = {}
    for (a,b), values in links.items():
        if a == b or len(values) != 1:
            continue
        mode, km = next(iter(values))
        if mode not in velocity:
            continue
        first, second = (name(places[n].get('system')) for n in (a,b))
        if first and second and first != second:
            continue
        minutes = km * 1000 / velocity[mode] / 60
        if 0 < minutes <= 1440:
            result[a,b] = (max(0.01,round(minutes, 2)), f'estimated · stock {mode.upper()} · {km:g} km')
    return result


def network(kb, ship, manual):
    legs = {(a,b):t for a,b,t in manual}
    sources = {}
    if not callable(getattr(kb, 'connect', None)):
        return manual, sources
    with kb.connect() as db:
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='fuel_edges'").fetchone():
            for a,b,t in db.execute('SELECT origin,destination,minutes FROM fuel_edges LIMIT 1000'):
                if (a,b) not in legs and positive(t) and t <= 1440:
                    legs[a,b] = t
                    sources[a,b] = 'saved fuel route'
    try:
        calculated = estimates(kb, ship)
    except (ValueError, TypeError, AttributeError, sqlite3.Error, OSError, RecursionError, OverflowError):
        calculated = {}
    for key, (minutes, description) in calculated.items():
        if key not in legs:
            legs[key] = minutes
            sources[key] = description
    return [(a,b,t) for (a,b),t in legs.items()], sources
