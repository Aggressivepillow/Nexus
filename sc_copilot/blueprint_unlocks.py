"""Which missions unlock each crafting blueprint (owner request 2026-12-20).

The Wiki's blueprint list only says how many missions unlock a blueprint (unlocking_missions_count); the missions
themselves are on each blueprint's own page (/api/blueprints/<uuid>), which the Wiki builds from the game files: mission
title, reward type and the chance the reward pool drops this blueprint. attach() reads those pages for blueprints that
have unlocks, after the list download, and reuses the answer already stored for the same blueprint and game version, so
only the first download of a game version pays for the extra pages (about 730 for 4.10.3, several minutes).
Faction, standing and systems are not stored here; report time joins them from the local missions download by mission id.
A page that fails leaves that blueprint's unlocks unknown, never empty.
"""
import math
import re
import time
import urllib.request
from urllib.parse import urlencode

from .core import NoRedirect, strict_small_json
from .location_intelligence import text
from .provider_retry import RateLimited, RetryBudget

API = 'https://api.star-citizen.wiki/api/blueprints/'
UUID = re.compile(r'[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}')
MISSION_URL = re.compile(r'https://api\.star-citizen\.wiki/(?:api/)?missions/(' + UUID.pattern + r')\Z')
MAX_MISSIONS = 100          # per blueprint
MAX_PAGES = 3000
MAX_BYTES = 64 * 1024 * 1024
GIVE_UP_AFTER = 5           # consecutive failed pages: the provider is down, stop asking


def clean(raw):
    """Validated unlock entries from a blueprint page's unlocking_missions list, or None when the shape is wrong."""
    if not isinstance(raw, list) or len(raw) > 500:
        return None
    out = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        title = text(item.get('title')) or text(item.get('name'))
        if not title:
            continue
        entry = {'mission': {'name': title}}
        chance = item.get('chance')
        if type(chance) in (int, float) and math.isfinite(chance) and 0 <= chance <= 1:
            entry['chance'] = chance
        scope = text(item.get('reward_scope'))
        if scope:
            entry['scope'] = scope
        found = MISSION_URL.match(item.get('web_url') or '') if isinstance(item.get('web_url'), str) else None
        if found:
            entry['mission_uuid'] = found.group(1).lower()
        out.append(entry)
        if len(out) >= MAX_MISSIONS:
            break
    return out


def fetch(uuid, version, *, opener, retry):
    """The cleaned unlock list on one blueprint page, checked against the requested uuid and game version."""
    if not UUID.fullmatch(uuid):
        raise ValueError('Unexpected blueprint id.')
    url = API + uuid.lower() + '?' + urlencode({'version': version})
    req = urllib.request.Request(url, headers={'Accept': 'application/json', 'User-Agent': 'SC-CoPilot/preview'})
    raw = retry.read(opener, req, timeout=30, limit=2 * 1024 * 1024)
    payload = strict_small_json(raw.decode('utf-8'), max_depth=64)
    data = payload.get('data') if isinstance(payload, dict) else None
    if not isinstance(data, dict) or str(data.get('uuid', '')).lower() != uuid.lower():
        raise ValueError('Blueprint page does not match the requested blueprint.')
    tag = data.get('game_version') or data.get('version')
    if tag is not None and tag != version:
        raise ValueError('Blueprint page is for another game version.')
    unlocks = clean(data.get('unlocking_missions'))
    if unlocks is None:
        raise ValueError('Unexpected unlocking missions shape.')
    return unlocks, len(raw)


def attach(rows, version, existing=(), *, opener=None, pause=.25, budget_s=1800, clock=time.monotonic, progress=None):
    """Add 'unlocking_missions' to blueprint index rows in place. Returns a one-line summary.

    rows: fresh index rows (requested_version == version). existing: rows already stored, whose unlocks are reused for
    the same blueprint and version. Rows the list marks with no unlocks get []; rows whose page could not be read keep no
    field, so they stay unknown."""
    stored = {}
    for row in existing:
        if isinstance(row, dict) and isinstance(row.get('unlocking_missions'), list) and row.get('requested_version') == version:
            stored[str(row.get('uuid'))] = row['unlocking_missions']
    opener = opener or urllib.request.build_opener(NoRedirect(), urllib.request.ProxyHandler({}))
    retry = RetryBudget()
    fetched = reused = none = failed = skipped = 0
    streak = total = 0
    start = clock()
    wanted = [r for r in rows if not (type(r.get('unlocking_missions_count')) is int and r['unlocking_missions_count'] == 0)]
    for row in rows:
        if type(row.get('unlocking_missions_count')) is int and row['unlocking_missions_count'] == 0:
            row['unlocking_missions'] = []
            none += 1
    for i, row in enumerate(wanted[:MAX_PAGES]):
        uuid = str(row.get('uuid'))
        if uuid in stored:
            row['unlocking_missions'] = stored[uuid]
            reused += 1
            continue
        if streak >= GIVE_UP_AFTER or clock() - start > budget_s or total > MAX_BYTES:
            skipped += 1
            continue
        try:
            row['unlocking_missions'], size = fetch(uuid, version, opener=opener, retry=retry)
            total += size
            fetched += 1
            streak = 0
        except RateLimited:                             # the Wiki asked us to wait: stop for this download
            failed += 1
            streak = GIVE_UP_AFTER
        except (OSError, ValueError, StopIteration):   # one bad page leaves this blueprint unknown
            failed += 1
            streak += 1
        if progress is not None and fetched and fetched % 50 == 0:
            progress(f'Blueprint unlocks: {fetched} pages read ({i + 1} of {len(wanted)} checked)…')
        if pause:
            time.sleep(pause)
    skipped += max(0, len(wanted) - MAX_PAGES)
    line = f'Blueprint unlocks: {fetched} read, {reused} kept from the last download, {none} need no mission'
    if failed or skipped:
        line += f', {failed + skipped} unknown (provider pages failed or time ran out; they are retried next download)'
    return line + '.'


def missions_by_id(kb, version):
    """{mission uuid: local mission record} for the stored game version, to name faction, standing and systems."""
    import json
    out = {}
    if kb is None:
        return out
    with kb.connect() as db:
        for body, in db.execute("SELECT body FROM records WHERE category='missions' AND version=? LIMIT 20000", (version,)):
            try:
                row = json.loads(body)
            except ValueError:
                continue
            if isinstance(row, dict) and isinstance(row.get('uuid'), str):
                out[row['uuid'].lower()] = row
    return out


def line(entry, missions=None):
    """'Tactical Strike Group Needed (Assassination; InterSec, Contractor standing; Stanton): 100% chance'."""
    if not isinstance(entry, dict):
        return 'unnamed mission'
    title = text((entry.get('mission') or {}).get('name')) if isinstance(entry.get('mission'), dict) else ''
    parts = [text(entry.get('scope'))]
    record = (missions or {}).get(entry.get('mission_uuid')) if isinstance(entry.get('mission_uuid'), str) else None
    if isinstance(record, dict):
        faction = record.get('faction')
        giver = text(faction.get('name')) if isinstance(faction, dict) else text(record.get('mission_giver'))
        standing = text(record.get('min_standing_name'))
        if not standing and isinstance(record.get('min_standing'), dict):
            standing = text(record['min_standing'].get('name'))
        who = giver + (f', {standing} standing' if standing and giver else standing and f'{standing} standing')
        parts.append(who)
        systems = record.get('star_systems')
        if isinstance(systems, list):
            parts.append(', '.join(s for s in (text(v) for v in systems[:6]) if s))
    detail = '; '.join(p for p in parts if p)
    out = (title or 'unnamed mission') + (f' ({detail})' if detail else '')
    chance = entry.get('chance')
    if type(chance) in (int, float) and math.isfinite(chance) and 0 <= chance <= 1:
        out += f': {chance * 100:.0f}% chance' if chance < 1 else ': guaranteed'
    return out
