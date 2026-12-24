"""The Outfit page's facts: what can be worn in each place, what a chosen outfit adds up to, saved outfits and pictures (no Qt).

Owner request 2026-12-23: an outfit tool of Nexus's own, after trying Hangar Works' FashionWorks. Everything comes from the saved
item records; a figure the records don't state is left out and said, never worked out from something else. Pictures are the ones the
Star Citizen Wiki's records link to (media.starcitizen.tools). They are fetched when the page shows them, kept in
DATA/item_pictures and never shipped with Nexus. Saved outfits are in DATA/outfits.json. Nothing here touches the game.
"""
import hashlib
import json
import os
import re
import tempfile
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from .core import NoRedirect
from .gameplay import patch, records
from .item_value import money, quotes, where

# (place on the body, record type)
SLOTS = (('Helmet', 'Char_Armor_Helmet'), ('Core', 'Char_Armor_Torso'), ('Arms', 'Char_Armor_Arms'), ('Legs', 'Char_Armor_Legs'),
         ('Backpack', 'Char_Armor_Backpack'), ('Undersuit', 'Char_Armor_Undersuit'), ('Hat', 'Char_Clothing_Hat'),
         ('Jacket', 'Char_Clothing_Torso_1'), ('Shirt', 'Char_Clothing_Torso_0'), ('Trousers', 'Char_Clothing_Legs'),
         ('Gloves', 'Char_Clothing_Hands'), ('Shoes', 'Char_Clothing_Feet'))
KINDS = dict(SLOTS)
WEIGHTS = ('Light', 'Medium', 'Heavy')
OUTFITS_FILE = 'outfits.json'
FORMAT = 'nexus-outfits-v1'
LIMIT = 256 * 1024
MAX_OUTFITS = 100
PICTURE_HOST = 'media.starcitizen.tools'
PICTURE_LIMIT = 3 * 1024 * 1024
CACHE_LIMIT = 300 * 1024 * 1024


# ---- records ------------------------------------------------------------------------------------------------------------

def stated(row):
    """{name: value} of the record's description figures."""
    return {d['name']: d['value'] for d in row.get('description_data') or () if isinstance(d, dict)
            and isinstance(d.get('name'), str) and isinstance(d.get('value'), str)}


def picture_url(row):
    """The record's small picture, only from the Wiki's picture server over HTTPS; else ''."""
    for image in row.get('images') or () if isinstance(row.get('images'), list) else ():
        if not isinstance(image, dict):
            continue
        for key in ('thumbnail_url', 'original_url'):
            url = image.get(key)
            if allowed(url):
                return url
    return ''


def allowed(url):
    if not isinstance(url, str) or not 1 <= len(url) <= 2048 or any(ord(c) <= 32 or ord(c) >= 127 for c in url) or '\\' in url:
        return False
    try:
        parts = urlsplit(url)
        return parts.scheme == 'https' and parts.netloc == PICTURE_HOST
    except ValueError:
        return False


def pieces(kb, slot):
    """The things for one place, one per name (newest patch), sorted. An older record lends its picture to a newer one without."""
    newest, pictures = {}, {}
    for row in records(kb, 'items_' + KINDS[slot]):
        name = row.get('name')
        if not isinstance(name, str) or not name.strip() or 'PLACEHOLDER' in name.upper():
            continue
        key, version = name.casefold(), patch(row.get('version'))
        url = picture_url(row)
        if url and (key not in pictures or version >= pictures[key][0]):
            pictures[key] = (version, url)
        if key not in newest or version >= patch(newest[key].get('version')):
            newest[key] = row
    return [{**newest[k], '_picture': pictures.get(k, (None, ''))[1]} for k in sorted(newest)]


def weight(row):
    """'Light', 'Medium', 'Heavy' or ''."""
    kind = stated(row).get('Item Type', '').split()
    return kind[0] if kind and kind[0] in WEIGHTS else ''


def matching(rows, words='', kind=''):
    wanted = words.casefold().split()
    return [r for r in rows if all(w in r['name'].casefold() for w in wanted) and (not kind or weight(r) == kind)]


def carry(row):
    """Stated carrying space in µSCU, or None."""
    found = re.fullmatch(r'(\d{1,7}(?:\.\d{1,3})?)(K?) ?µSCU', stated(row).get('Carrying Capacity', '').strip())
    return float(found[1]) * (1000 if found[2] else 1) if found else None


def cheapest(row):
    """(price, place) of the cheapest reported shop, or None."""
    buys, _ = quotes(row, 'price_buy')
    return (buys[0][0], where(buys[0][1], buys[0][2])) if buys else None


def space(value):
    return f'{value / 1000:g}K µSCU' if value >= 1000 else f'{value:g} µSCU'


def piece_lines(row):
    """What the records state about one thing, as short lines."""
    said, lines = stated(row), []
    kind, cut = said.get('Item Type'), said.get('Damage Reduction')
    if kind or cut:
        lines.append(' · '.join(filter(None, (kind, f'takes {cut} off damage' if cut else ''))))
    if said.get('Temp. Rating'):
        lines.append('Temperature ' + said['Temp. Rating'])
    if said.get('Radiation Protection'):
        lines.append('Radiation ' + said['Radiation Protection'])
    if said.get('Carrying Capacity'):
        lines.append('Carries ' + said['Carrying Capacity'])
    low = cheapest(row)
    lines.append(f'{money(low[0])} at {low[1]}' if low else 'No shop reports selling it')
    return lines


def summary(worn):
    """Totals for {slot: row}. Protection and temperature differ by body part, so those stay on each piece."""
    if not worn:
        return ['Nothing picked yet. Choose a place on the left, then click a picture.']
    lines = []
    prices = [cheapest(r) for r in worn.values()]
    sold = [p for p in prices if p]
    if sold:
        missing = len(prices) - len(sold)
        lines.append(f'Shop price {money(sum(p[0] for p in sold))}' + (f', plus {missing} no shop reports selling' if missing else ''))
    else:
        lines.append('No shop reports selling any of it')
    carries = [c for c in (carry(r) for r in worn.values()) if c is not None]
    if carries:
        lines.append(f'Carries {space(sum(carries))}')
    masses = [r.get('mass') for r in worn.values()]
    if all(isinstance(m, (int, float)) and not isinstance(m, bool) and m >= 0 for m in masses):
        lines.append(f'Weighs {sum(masses):g} kg')
    return lines


def shopping(worn):
    """[(place, [(slot, name, price)])] so the player knows where to go; things no shop reports come last under ''."""
    stops = {}
    for slot, row in worn.items():
        low = cheapest(row)
        stops.setdefault(low[1] if low else '', []).append((slot, row['name'], low[0] if low else None))
    return sorted(stops.items(), key=lambda s: (not s[0], -len(s[1]), s[0]))


# ---- saved outfits ------------------------------------------------------------------------------------------------------

def _worn(value):
    return {s: n for s, n in value.items() if s in KINDS and isinstance(n, str) and 0 < len(n) <= 200} if isinstance(value, dict) else {}


def read(folder):
    """{'now': {slot: name}, 'saved': {outfit name: {slot: name}}, 'pictures': bool}. A damaged file gives an empty one."""
    empty = {'now': {}, 'saved': {}, 'pictures': True}
    try:
        with (Path(folder) / OUTFITS_FILE).open('rb') as f:
            raw = f.read(LIMIT + 1)
        data = json.loads(raw.decode('utf-8')) if len(raw) <= LIMIT else None
    except (OSError, ValueError, RecursionError):
        return empty
    if not isinstance(data, dict) or data.get('format') != FORMAT:
        return empty
    saved = data.get('saved') if isinstance(data.get('saved'), dict) else {}
    return {'now': _worn(data.get('now')), 'pictures': data.get('pictures') is not False,
            'saved': {n: _worn(v) for n, v in list(saved.items())[:MAX_OUTFITS] if isinstance(n, str) and 0 < len(n) <= 60}}


def write(folder, data):
    body = json.dumps({'format': FORMAT, **data}, ensure_ascii=False, indent=1).encode('utf-8')
    if len(body) > LIMIT:
        raise ValueError('Too many saved outfits.')
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    handle, temp = tempfile.mkstemp(dir=folder, suffix='.part')
    try:
        with os.fdopen(handle, 'wb') as f:
            f.write(body)
        os.replace(temp, folder / OUTFITS_FILE)
    finally:
        Path(temp).unlink(missing_ok=True)


# ---- pictures -----------------------------------------------------------------------------------------------------------

def cached(folder, url):
    return Path(folder) / 'item_pictures' / (hashlib.sha256(url.encode('utf-8')).hexdigest()[:40] + '.img')


def looks_like_picture(data):
    return data[:3] == b'\xff\xd8\xff' or data[:8] == b'\x89PNG\r\n\x1a\n' or data[:4] == b'RIFF' and data[8:12] == b'WEBP'


def fetch(folder, url, opener=None):
    """Download one picture into the cache and return its path. Raises ValueError or OSError."""
    target = cached(folder, url)
    if target.is_file():
        return target
    if not allowed(url):
        raise ValueError('Not a Wiki picture address.')
    opener = opener or urllib.request.build_opener(NoRedirect(), urllib.request.ProxyHandler({}))
    request = urllib.request.Request(url, headers={'User-Agent': 'SC-CoPilot/preview'})
    with opener.open(request, timeout=15) as response:
        data = response.read(PICTURE_LIMIT + 1)
    if len(data) > PICTURE_LIMIT or not looks_like_picture(data):
        raise ValueError('The Wiki did not send a usable picture.')
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, temp = tempfile.mkstemp(dir=target.parent, suffix='.part')
    try:
        with os.fdopen(handle, 'wb') as f:
            f.write(data)
        os.replace(temp, target)
    finally:
        Path(temp).unlink(missing_ok=True)
    return target


def trim(folder, limit=CACHE_LIMIT):
    """Drop the oldest pictures (and left-over part files) once the cache is over its limit."""
    try:
        files = sorted(((p.stat().st_mtime, p.stat().st_size, p) for p in (Path(folder) / 'item_pictures').iterdir()), reverse=True)
        total = 0
        for _, size, path in files:
            total += size
            if total > limit or path.suffix == '.part':
                path.unlink(missing_ok=True)
    except OSError:
        pass
