"""Bounded, explicit Wiki detail acquisition; reviewed deltas only.
No automatic bulk harvest, external media downloads or modification of source archives.
"""
import hashlib
import json
import re
import time
import urllib.request
from pathlib import Path
from urllib.parse import quote, urlencode
from .core import NoRedirect, strict_small_json
from .delta import fingerprint, LIMIT
from .provider_retry import RetryBudget

DETAILS = {
    'commodities_details': ('commodities', 'uuid', 'name', True),
    'galactapedia_details': ('galactapedia', 'id', 'title', False),
    'comm_links_details': ('comm-links', 'id', 'title', False),
}
BASE = 'https://api.star-citizen.wiki/api/'
MAX_DETAIL = 4 * 1024 * 1024
MAX_BATCH = 20
MAX_INDEX_ROWS = 50_000
# A streaming scan of local articles is independent of the 64 MiB transfer limit.
MAX_ARCHIVE_BYTES = 512 * 1024 * 1024


def check_version(version):
    if not isinstance(version, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.\-]{0,79}', version):
        raise ValueError('Exact Wiki version required.')


def fetch_detail(category, identifier, version='', *, opener=None, retry=None):
    if category not in DETAILS:
        raise ValueError('Unsupported detail category.')
    endpoint, key, title, versioned = DETAILS[category]
    if not isinstance(identifier, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,127}', identifier):
        raise ValueError('Use a provider record identifier, not a URL.')
    if category == 'comm_links_details' and (not identifier.isascii() or not identifier.isdigit()):
        raise ValueError('Comm-Link identifier must be numeric.')
    if versioned:
        check_version(version)
    elif version:
        raise ValueError('Archive records do not have a game patch.')
    url = BASE + endpoint + '/' + quote(identifier, safe='')
    if versioned:
        url += '?' + urlencode({'version': version})
    opener = opener or urllib.request.build_opener(NoRedirect(),urllib.request.ProxyHandler({}))
    request = urllib.request.Request(url, headers={'Accept': 'application/json', 'User-Agent': 'SC-CoPilot/0.8'})
    raw = (retry or RetryBudget()).read(opener,request,timeout=20,limit=MAX_DETAIL)
    if len(raw) > MAX_DETAIL:
        raise ValueError('Detail response exceeds limit.')
    obj = strict_small_json(raw.decode('utf-8'),max_depth=64)
    if not isinstance(obj, dict) or not isinstance(obj.get('data'), dict):
        raise ValueError('Unexpected detail response.')
    record = obj['data']
    ident = record.get(key)
    if type(ident) not in (str, int) or str(ident) != identifier:
        raise ValueError('Returned identifier does not match requested identifier. Use the exact index ID.')
    if not isinstance(record.get(title), str) or not record[title].strip():
        raise ValueError('Missing record title.')
    tags=[record[k] for k in ('version','game_version') if k in record and record[k] is not None]
    if versioned and any(t!=version for t in tags):
        raise ValueError('Returned version differs from requested patch or conflicts.')
    actual=tags[0] if tags else None
    # Wrap the raw data; never execute HTML, fetch embedded URLs or infer observed version.
    row = {key: ident, title: record[title], 'provider': 'Star Citizen Wiki API',
           'api_url': url, 'retrieved_at': int(time.time()), 'detail': record}
    if versioned:
        row['requested_version'] = version
        if actual:
            row['version'] = actual
    return row


def export_details(kb, category, identifiers, version, destination, *, opener=None, pause=1.1):
    if category not in DETAILS:
        raise ValueError('Unsupported detail category.')
    ids = list(identifiers)
    if not 1 <= len(ids) <= MAX_BATCH or any(not isinstance(i, str) for i in ids) or len(set(ids)) != len(ids):
        raise ValueError('Choose 1–20 distinct provider IDs per batch.')
    key = DETAILS[category][1]
    versioned = DETAILS[category][3]
    destination = Path(destination)
    if destination.exists():
        raise FileExistsError('Choose a new output filename.')
    # Keep previous batches and other requested versions. Concurrent changes invalidate delta baseline.
    with kb.connect() as db:
        db.execute('BEGIN')
        baseline = fingerprint(db, category)
        existing = []
        size = 0
        for body, in db.execute('SELECT body FROM records WHERE category=? ORDER BY body', (category,)):
            size += len(body.encode("utf-8"))
            if size > LIMIT:
                raise ValueError("Existing detail collection exceeds delta limit.")
            existing.append(json.loads(body))
    def identity(r):
        return (str(r[key]), r.get('requested_version', '') if versioned else '')
    merged = {}
    for row in existing:
        if not isinstance(row, dict) or key not in row or identity(row) in merged:
            raise ValueError('Existing detail collection has conflicting identities; audit first.')
        merged[identity(row)] = row
    # Validate all input before making any network requests.
    for ident in ids:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}", ident) or (category == "comm_links_details" and not ident.isdigit()):
            raise ValueError("Invalid provider identifier.")
    if versioned:
        check_version(version)
    elif version:
        raise ValueError("Archive records do not have a game patch.")
    merged_size = sum(len(json.dumps(v, ensure_ascii=False).encode("utf-8")) for v in merged.values())
    retry=RetryBudget()
    for i, ident in enumerate(ids):
        if i and pause:
            time.sleep(pause)
        row = fetch_detail(category, ident, version, opener=opener,retry=retry)
        ident_key = identity(row)
        previous = merged.get(ident_key)
        if previous is not None:
            merged_size -= len(json.dumps(previous, ensure_ascii=False).encode("utf-8"))
        merged_size += len(json.dumps(row, ensure_ascii=False).encode("utf-8"))
        merged[ident_key] = row
        if merged_size > LIMIT:
            raise ValueError("Detail update exceeds category delta limit.")
    raw = json.dumps({'format': 'sc-copilot-category-delta-v1', 'categories': {
        category: {'base_sha256': baseline, 'records': list(merged.values())}}}, ensure_ascii=False, allow_nan=False).encode('utf-8')
    if len(raw) > LIMIT:
        raise ValueError('Detail update exceeds category delta limit.')
    with destination.open('xb') as out:
        try:
            out.write(raw)
        except OSError:
            out.close()
            destination.unlink(missing_ok=True)
            raise
    return (f'Fetched {len(ids)} selected details; {len(merged)} retained records in {category}. '
            f'SHA-256: {hashlib.sha256(raw).hexdigest()}. Review before applying. Original archives unchanged; completeness not established.')


def probe_providers(commodity, *, wiki=None, market=None):
    """Explicit network probe, no database writes, raw response logging or secret collection."""
    from .wiki_refresh import discover_default_version
    from .market import fetch_prices
    from .gameplay import numeric
    wiki = wiki or discover_default_version
    market = market or fetch_prices
    lines = ['Provider connectivity and response-shape check; not a full integration test.']
    try:
        version = wiki()
        check_version(version)
        lines.append(f'Wiki: valid default version response ({version}); not necessarily your local build.')
    except (OSError, ValueError, TypeError, KeyError) as exc:
        lines.append(f'Wiki: unavailable or invalid response ({type(exc).__name__}).')
    try:
        rows = market(commodity)
        if not isinstance(rows, list):
            raise ValueError('Expected quote list.')
        matching = [r for r in rows if isinstance(r, dict) and isinstance(r.get('commodity_name'), str)
                    and r['commodity_name'].casefold() == commodity.casefold()
                    and isinstance(r.get('terminal_name'), str) and r['terminal_name'].strip()
                    and isinstance(r.get('game_version'), str) and r['game_version'].strip()
                    and any(numeric(r.get(f)) and r[f] > 0 for f in ('price_buy', 'price_sell'))]
        if not matching:
            lines.append('UEX: response received; no matching usable versioned quotes. Market coverage not validated.')
        else:
            lines.append(f'UEX: {len(matching)} matching versioned quotes with positive price; source age and route feasibility not established.')
    except (OSError, ValueError, TypeError, KeyError) as exc:
        lines.append(f'UEX: unavailable or invalid response ({type(exc).__name__}).')
    return '\n'.join(lines)


def detail_coverage(kb, category, version='', *, db=None, offset=0):
    """Compare exact index identities with reviewed detail records, without network or writes."""
    if category not in DETAILS:
        raise ValueError('Unsupported detail category.')
    _, key, _, versioned = DETAILS[category]
    if versioned:
        check_version(version)
    elif version:
        raise ValueError('Archive records do not have a game patch.')
    index = category.removesuffix('_details') + '_index'
    def identities(db, cat):
        found = set();confirmed=set();scanned=0
        scan_limit=MAX_ARCHIVE_BYTES if cat=='comm_links_details' else LIMIT
        for n, (body,stored_version) in enumerate(db.execute('SELECT body,version FROM records WHERE category=?', (cat,)), 1):
            if n > MAX_INDEX_ROWS:
                raise ValueError('Coverage scan exceeds record limit.')
            scanned+=len(body.encode('utf-8'))
            if scanned>scan_limit:raise ValueError('Coverage scan exceeds byte limit.')
            row = strict_small_json(body,max_depth=64)
            if not isinstance(row,dict):raise ValueError('Invalid indexed row.')
            if versioned and row.get('requested_version') != version:
                continue
            ident = row.get(key)
            if type(ident) not in (str, int) or not str(ident).strip() or str(ident) in found:
                raise ValueError('Invalid or duplicate indexed identity; audit first.')
            found.add(str(ident))
            if cat==category:
                detail=row.get('detail')
                if not isinstance(detail,dict) or type(detail.get(key)) not in (int,str) or str(detail[key])!=str(ident):
                    raise ValueError('Detail identity metadata mismatch; audit first.')
                if versioned:
                    tags=[detail[k] for k in ('version','game_version') if k in detail and detail[k] is not None]
                    outer=[row[k] for k in ('version','game_version') if k in row and row[k] is not None]
                    if any(t!=version for t in tags+outer) or bool(tags)!=bool(outer) or (tags and stored_version!=version) or (not tags and stored_version not in ('Unknown','',None)):
                        raise ValueError('Detail version metadata mismatch; audit first.')
                    if tags:confirmed.add(str(ident))
        return found,confirmed
    if db is None:
        with kb.connect() as connection:
            connection.execute('BEGIN')
            indexed,_=identities(connection,index)
            acquired,confirmed=identities(connection,category)
    else:
        indexed,_=identities(db,index)
        acquired,confirmed=identities(db,category)
    missing = sorted(indexed - acquired)
    if type(offset) is not int or offset<0:raise ValueError('Invalid detail rotation offset.')
    if missing:
        start=offset%len(missing)
        rotated=missing[start:]+missing[:start]
    else:rotated=[]
    return {'indexed': len(indexed), 'covered': len(indexed & acquired), 'outside_index': len(acquired - indexed),
            'missing': len(missing), 'next_ids': rotated[:MAX_BATCH],
            'confirmed':len(indexed & confirmed) if versioned else None,
            'requested_only':len((indexed & acquired)-confirmed) if versioned else None}


def coverage_text(kb, category, version=''):
    c = detail_coverage(kb, category, version)
    if not c['indexed']:
        return 'No matching reviewed metadata index. Export and apply the index first; completeness unknown.'
    return (f'{category}: {c["covered"]}/{c["indexed"]} indexed IDs have reviewed details; '
            f'{c["missing"]} missing; {c["outside_index"]} details outside this index. '
            'Coverage is against this local index, not the entire game. Next missing IDs: '
            + (', '.join(c['next_ids']) or 'none')
            + (f". Returned exact-version tags: {c['confirmed']}; requested-version only (unverified): {c['requested_only']}." if c['confirmed'] is not None else ''))


def export_next_details(kb, category, version, destination, *, opener=None, pause=1.1):
    """Resume a reviewed acquisition at the first unacquired indexed identities."""
    coverage = detail_coverage(kb, category, version)
    if not coverage['indexed']:
        raise ValueError('Acquire the matching provider index first.')
    if not coverage['next_ids']:
        return 'No indexed detail identities are missing; content correctness and provider coverage remain unverified.'
    return export_details(kb, category, coverage['next_ids'], version, destination, opener=opener, pause=pause)
