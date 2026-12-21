"""What is mounted inside a ship's turrets, racks and tool arms (found 2026-12-21).

The Wiki's ship list names only a ship's outer ports. The guns in a turret, the missiles in a rack, and the mining laser
or salvage head on a tool arm (with its module slots) are on each ship's own page (/api/vehicles/<uuid>). Without them
"My tool fits" and the missile and weapon advisors have nothing to read. attach() reads those pages after the list
download, keeps only the weapon, missile and tool branches in a short form, and reuses what is stored for the same ship
and game version, so only the first download of a game version pays for the extra pages (one per ship, a few minutes).
A page that fails leaves that ship's inner ports unknown (null, as in the list); they are retried at the next download.
"""
import time
import urllib.request
from urllib.parse import urlencode

from .blueprint_unlocks import UUID, GIVE_UP_AFTER
from .core import NoRedirect, strict_small_json
from .provider_retry import RateLimited, RetryBudget

API = 'https://api.star-citizen.wiki/api/vehicles/'
MARK = 'inner_ports'        # True on a ship record whose inner ports were read
KEEP = frozenset(('WeaponGun', 'Missile', 'MissileLauncher', 'BombLauncher', 'Turret', 'TurretBase', 'UtilityTurret',
                  'ToolArm', 'WeaponMining', 'MiningModifier', 'SalvageHead', 'SalvageModifier', 'TractorBeam', 'JumpDrive'))
PORT = ('name', 'class_name', 'editable', 'editable_children', 'equipped_item_uuid', 'type', 'sub_type', 'sizes',
        'compatible_types', 'max_missiles', 'required_tags', 'port_tags')
ITEM = ('uuid', 'name', 'class_name', 'type', 'sub_type', 'size', 'grade')
MAX_DEPTH = 8
MAX_PORTS = 512             # kept per ship
MAX_SHIPS = 1000
MAX_BYTES = 512 * 1024 * 1024


def kinds(port):
    out = {port.get('type')} if isinstance(port.get('type'), str) else set()
    return out | {t['type'] for t in port.get('compatible_types') or () if isinstance(t, dict) and isinstance(t.get('type'), str)}


def trim(ports, depth=0, budget=None):
    """Weapon, missile and tool branches of a nested port list, in the short form that is stored."""
    budget = [MAX_PORTS] if budget is None else budget
    out = []
    if depth > MAX_DEPTH or not isinstance(ports, list):
        return out
    for port in ports:
        if not isinstance(port, dict) or not isinstance(port.get('name'), str) or budget[0] <= 0:
            continue
        inner = trim(port.get('ports'), depth + 1, budget)
        if not inner and not kinds(port) & KEEP:
            continue
        budget[0] -= 1
        short = {k: port[k] for k in PORT if port.get(k) not in (None, [], '')}
        item = port.get('equipped_item')
        short['equipped_item'] = {k: item[k] for k in ITEM if item.get(k) is not None} if isinstance(item, dict) else None
        if inner:
            short['ports'] = inner
        elif not port.get('ports'):
            short['ports'] = None            # a real leaf; when inner ports were dropped the key stays absent (unknown)
        out.append(short)
    return out


def fetch(uuid, version, *, opener, retry):
    """({outer port name: its inner ports}, bytes) from one ship's page, checked against the requested ship and version."""
    if not isinstance(uuid, str) or not UUID.fullmatch(uuid):
        raise ValueError('Unexpected ship id.')
    url = API + uuid.lower() + '?' + urlencode({'version': version, 'include': 'ports'})
    req = urllib.request.Request(url, headers={'Accept': 'application/json', 'User-Agent': 'SC-CoPilot/preview'})
    raw = retry.read(opener, req, timeout=30, limit=8 * 1024 * 1024)
    payload = strict_small_json(raw.decode('utf-8'), max_depth=64)
    data = payload.get('data') if isinstance(payload, dict) else None
    if not isinstance(data, dict) or str(data.get('uuid', '')).lower() != uuid.lower() or not isinstance(data.get('ports'), list):
        raise ValueError('Ship page does not match the requested ship.')
    tag = data.get('version') or data.get('game_version')
    if tag is not None and tag != version:
        raise ValueError('Ship page is for another game version.')
    found, budget = {}, [MAX_PORTS]
    for port in data['ports']:
        if isinstance(port, dict) and isinstance(port.get('name'), str):
            inner = trim(port.get('ports'), 1, budget)
            if inner:
                found[port['name']] = inner
    return found, len(raw)


def graft(row, found):
    """Put inner ports into a ship record's own outer ports (by name) and mark it as read."""
    for port in row.get('ports') or ():
        if isinstance(port, dict) and not port.get('ports') and port.get('name') in found:
            port['ports'] = found[port['name']]
    row[MARK] = True


def attach(rows, version, existing=(), *, opener=None, pause=.1, budget_s=1800, clock=time.monotonic):
    """Fill the inner ports of freshly downloaded ship records in place. Returns a one-line summary."""
    stored = {}
    for row in existing:
        if isinstance(row, dict) and row.get(MARK) is True and (row.get('version') or row.get('game_version')) == version:
            stored[str(row.get('uuid'))] = {p['name']: p['ports'] for p in row.get('ports') or ()
                                            if isinstance(p, dict) and isinstance(p.get('name'), str) and p.get('ports')}
    opener = opener or urllib.request.build_opener(NoRedirect(), urllib.request.ProxyHandler({}))
    retry = RetryBudget()
    read = reused = failed = streak = total = 0
    start = clock()
    for index, row in enumerate(rows):
        uuid = str(row.get('uuid'))
        if uuid in stored:
            graft(row, stored[uuid])
            reused += 1
            continue
        if index >= MAX_SHIPS or streak >= GIVE_UP_AFTER or clock() - start > budget_s or total > MAX_BYTES:
            failed += 1
            continue
        try:
            found, size = fetch(uuid, version, opener=opener, retry=retry)
            graft(row, found)
            total += size
            read += 1
            streak = 0
        except RateLimited:                             # the Wiki asked us to wait: stop for this download
            failed += 1
            streak = GIVE_UP_AFTER
        except (OSError, ValueError, StopIteration):    # one bad page leaves this ship's inner ports unknown
            failed += 1
            streak += 1
        if pause:
            time.sleep(pause)
    line = f'Ship turrets, racks and tool arms: {read} ships read, {reused} kept from the last download'
    return line + (f', {failed} unknown (pages failed or time ran out; they are retried at the next download).' if failed else '.')


def unread(kb):
    """True when ships are stored but none has its inner ports, as in installs from before 0.9.5."""
    with kb.connect() as db:
        ships = db.execute("SELECT body FROM records WHERE category='ships' ORDER BY rowid DESC LIMIT 2000")
        any_ship = False
        for body, in ships:
            any_ship = True
            if f'"{MARK}": true' in body or f'"{MARK}":true' in body:
                return False
    return any_ship
