"""Bulk Galactapedia lore acquisition and offline lookup.

The Star Citizen Wiki API listing endpoint returns full English article text,
so the whole Galactapedia arrives in a few dozen paginated requests instead
of one request per article. Rows use the same shape as ``galactapedia_details``
records from ``provider_details.fetch_detail`` so coverage reports, the rolling
sync and full-text search keep working unchanged.

Galactapedia text is Cloud Imperium content mirrored by a community API. It is
cached locally for personal reference only and is never bundled or shared.
"""
from .superseded import CURRENT
import hashlib
import json
import re
import tempfile
import time
import urllib.request
from pathlib import Path
from urllib.parse import quote, urlencode
from .core import NoRedirect, strict_small_json
from .delta import fingerprint, LIMIT
from .exact_index import exact_filter
from .provider_retry import RetryBudget

CATEGORY = 'galactapedia_details'
BASE = 'https://api.star-citizen.wiki/api/galactapedia'
PROVIDER = 'Star Citizen Wiki API'
IDENT = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,127}')
MAX_PAGE_BYTES = 16 * 1024 * 1024
MAX_ARTICLE_BYTES = 1024 * 1024
MAX_ROWS = 20_000
RIGHTS = 'Galactapedia text (c) Cloud Imperium; cached locally for personal reference.'


def fetch_all(*, opener=None, max_pages=200, pause=.1, page_size=100):
    """Return every Galactapedia article with English text, or raise; never a partial list."""
    if type(page_size) is not int or not 1 <= page_size <= 200:
        raise ValueError('Invalid page size.')
    opener = opener or urllib.request.build_opener(NoRedirect(), urllib.request.ProxyHandler({}))
    retry = RetryBudget()
    rows = []; seen = set(); expected = None; transferred = 0
    stamp = int(time.time())
    for page in range(1, max_pages + 1):
        params = {'page[number]': page, 'page[size]': page_size, 'locale': 'en'}
        request = urllib.request.Request(BASE + '?' + urlencode(params),
                                         headers={'Accept': 'application/json', 'User-Agent': 'Nexus/0.8 (personal offline lore cache)'})
        raw = retry.read(opener, request, timeout=30, limit=MAX_PAGE_BYTES)
        transferred += len(raw)
        if len(raw) > MAX_PAGE_BYTES or transferred > LIMIT:
            raise ValueError('Galactapedia collection size limit exceeded.')
        payload = strict_small_json(raw.decode('utf-8'), max_depth=64)
        if not isinstance(payload, dict) or not isinstance(payload.get('data'), list) or not isinstance(payload.get('meta'), dict):
            raise ValueError('Unexpected Galactapedia response.')
        meta = payload['meta']; last, total = meta.get('last_page'), meta.get('total')
        if (type(last) is not int or not 1 <= last <= max_pages or type(total) is not int or not 0 < total <= MAX_ROWS
                or type(meta.get('current_page')) is not int or meta['current_page'] != page):
            raise ValueError('Invalid Galactapedia pagination; nothing collected.')
        if expected is not None and expected != (last, total):
            raise ValueError('Galactapedia pagination changed during collection.')
        expected = (last, total)
        if not payload['data']:
            raise ValueError('Empty Galactapedia page; incomplete collection.')
        for record in payload['data']:
            rows.append(row_from(record, stamp, seen))
        if len(rows) > total:
            raise ValueError('Galactapedia count mismatch.')
        if page == last:
            if len(rows) != total:
                raise ValueError('Galactapedia count mismatch.')
            return rows
        if pause:
            time.sleep(pause)
    raise ValueError('Galactapedia page limit reached.')


def row_from(record, stamp, seen):
    if not isinstance(record, dict):
        raise ValueError('Invalid Galactapedia record.')
    ident, title = record.get('id'), record.get('title')
    if not isinstance(ident, str) or not IDENT.fullmatch(ident) or ident in seen:
        raise ValueError('Missing or duplicate Galactapedia identity.')
    if not isinstance(title, str) or not title.strip() or len(title) > 300 or any(ord(c) < 32 for c in title):
        raise ValueError('Invalid Galactapedia title.')
    text = record.get('translations')
    if text is not None and not isinstance(text, (str, dict)):
        raise ValueError('Invalid Galactapedia text.')
    if len(json.dumps(record, ensure_ascii=False).encode('utf-8')) > MAX_ARTICLE_BYTES:
        raise ValueError('Galactapedia article exceeds size limit.')
    seen.add(ident)
    # Wrap the provider record as data; never render HTML or follow embedded links.
    return {'id': ident, 'title': title, 'provider': PROVIDER, 'api_url': BASE + '/' + quote(ident, safe=''),
            'retrieved_at': stamp, 'acquired_via': 'bulk listing (English)', 'rights': RIGHTS, 'detail': record}


def merge(existing, incoming):
    """Additive: keep every local article, replace only changed provider articles."""
    by_id = {}; order = []
    for row in existing:
        if not isinstance(row, dict) or type(row.get('id')) not in (str, int) or str(row['id']) in by_id:
            raise ValueError('Conflicting local Galactapedia identities; audit first.')
        by_id[str(row['id'])] = row; order.append(str(row['id']))
    changed = added = 0; received = set()
    for row in incoming:
        ident = str(row['id'])
        if ident in received:
            raise ValueError('Duplicate provider Galactapedia identity.')
        received.add(ident)
        old = by_id.get(ident)
        if old is None:
            order.append(ident); added += 1
        elif old.get('detail') == row['detail']:
            continue
        else:
            changed += 1
        by_id[ident] = row
    return [by_id[i] for i in order], {'added': added, 'changed': changed, 'retained': len(set(by_id) - received)}


def gate(old, rows):
    before = [str(r.get('id')) for r in old]; after = [str(r.get('id')) for r in rows]
    if len(set(before)) != len(before) or len(set(after)) != len(after) or not set(before) <= set(after):
        raise ValueError('Lore proposal discards or duplicates articles.')


def update(kb, *, fetcher=None):
    """Fetch the whole Galactapedia and commit it as one verified additive transaction."""
    from .knowledge_sync import apply_internal
    fetcher = fetcher or fetch_all
    with kb.connect() as db:
        db.execute('BEGIN')
        base = fingerprint(db, CATEGORY)
        existing = []; size = 0
        for body, in db.execute('SELECT body FROM records WHERE category=? ORDER BY rowid', (CATEGORY,)):
            size += len(body.encode('utf-8'))
            if size > LIMIT:
                raise ValueError('Existing lore exceeds delta limit.')
            existing.append(json.loads(body))
    rows, counts = merge(existing, fetcher())
    if rows == existing:
        return f'Galactapedia: {len(rows)} articles already current; no changes.'
    raw = json.dumps({'format': 'sc-copilot-category-delta-v1', 'categories': {CATEGORY: {'base_sha256': base, 'records': rows}}},
                     ensure_ascii=False, allow_nan=False).encode('utf-8')
    if len(raw) > LIMIT:
        raise ValueError('Lore update exceeds delta limit.')
    with tempfile.TemporaryDirectory(prefix='.nexus-lore-', dir=kb.path.parent) as folder:
        path = Path(folder) / 'lore.json'
        path.write_bytes(raw)
        result = apply_internal(kb, CATEGORY, path, gate)
    return (f"Galactapedia: {counts['added']} added, {counts['changed']} changed, {counts['retained']} retained; "
            f'{result} SHA-256 {hashlib.sha256(raw).hexdigest()}. English text; community mirror of CIG content.')


def article_text(row):
    detail = row.get('detail') if isinstance(row, dict) else None
    text = detail.get('translations') if isinstance(detail, dict) else None
    if isinstance(text, dict):
        text = text.get('en') or next((v for v in text.values() if isinstance(v, str) and v), '')
    return re.sub(r'[ \t]+', ' ', text).strip() if isinstance(text, str) else ''


def _exact(db, title):
    extra, params = exact_filter(CATEGORY, title.strip())
    rows = db.execute('SELECT body FROM records WHERE category=? AND lower(name)=lower(?)' + extra + ' ORDER BY rowid LIMIT 2',
                      (CATEGORY, title.strip(), *params)).fetchall()
    return json.loads(rows[0][0]) if len(rows) == 1 else None


def excerpt(kb, title, limit=600, *, db=None):
    """Short lore excerpt for an exact article title, or empty when absent or ambiguous."""
    if not isinstance(title, str) or not title.strip() or len(title) > 300:
        return ''
    if db is None:
        with kb.connect() as connection:
            return excerpt(kb, title, limit, db=connection)
    row = _exact(db, title)
    text = article_text(row) if row else ''
    return text[:limit] + (' …' if len(text) > limit else '')


NAMED = re.compile(r"\b(?:lore|history|backstory|background|story|legend)(?: \w+)? (?:on|of|about|behind|for) (?P<a>.+)$", re.I)
ASK = re.compile(r"^(?:tell (?:me|us) about|who (?:are|were|is|was)|what (?:are|is|was|were)) (?P<b>.+?)(?:'s)? ?(?P<lore>lore|history|backstory|background|story)?$", re.I)


def subject(question):
    """(topic, asked for lore by name) of "what's the lore on Stanton", or None. Pure."""
    if not isinstance(question, str) or len(question) > 300:
        return None
    text = ' '.join(question.replace('\u2019', "'").split()).strip(' ?.!')
    named = NAMED.search(text)   # first: "what is the lore on Stanton" also fits "what is ..."
    match = named or ASK.search(text)
    if match is None:
        return None
    topic = re.sub(r'^(?:the|a|an) (?=\w)', '', match['a'] if named else match['b'], flags=re.I).strip(" '\"")
    return (topic, bool(named or match['lore'])) if 0 < len(topic) <= 100 else None


# What players say -> the article's title.
KNOWN = {'uee': 'United Empire of Earth', 'the empire': 'United Empire of Earth', 'messer': 'Messer Era', 'messers': 'Messer Era', 'xian': "Xi'an",
         'ninetails': 'Nine Tails', 'xenothreat': 'XenoThreat', 'mobiglass': 'mobiGlas',
         'cdf': 'Civilian Defense Force', 'itg': 'Interstellar Transport Guild', 'cfp': 'Citizens for Prosperity', 'salamanders': 'Claw Salamanders'}
# Article titles that are everyday words: only an article match when written with a capital inside the sentence.
PLACE = re.compile(r"^(?:where(?:'s| is| are)?|how (?:do|can|would) i get to|which planet|what planet|what system)\b", re.I)
SMALL = frozenset('what whats is are was were the a an of in on at to and or for from with by about who whos where wheres when why how which many much does do did can could i my me you we '
                  'it its this that there tell explain behind story history lore get have has had be been'.split())


def _titles(db):
    extra, params = exact_filter(CATEGORY)
    return {re.sub(r'\s*\([^)]*\)$', '', name).casefold(): name for name, in
            db.execute("SELECT name FROM records WHERE category=?" + extra + " ORDER BY length(name) DESC LIMIT 20000", (CATEGORY, *params)) if isinstance(name, str)}


def named_article(db, question):
    """Title of the article the question names anywhere in it ("who founded Crusader Industries"), or None."""
    words = re.findall(r"[^\W_]+(?:[-'][^\W_]+)*", question.replace('\u2019', "'"))[:40]
    words = [re.sub(r"'s$", '', w) for w in words]
    titles = _titles(db)
    for size in range(min(6, len(words)), 0, -1):
        for start in range(len(words) - size + 1):
            part = words[start:start + size]; phrase = ' '.join(part).casefold()
            if phrase in SMALL or part[0].casefold() in SMALL and size > 1 or not any(w[:1].isupper() for w in part) and phrase not in KNOWN:
                continue
            if start == 0 and size == 1 and phrase not in KNOWN and phrase not in titles:
                continue
            for title in (phrase + ' system', phrase) if size == 1 and phrase + ' system' in titles else (KNOWN.get(phrase, phrase).casefold(),):
                if title in titles:
                    return titles[title]
    return None


def passage(text, question, limit=900):
    """The opening of an article plus the part of it that shares most words with the question."""
    if len(text) <= limit:
        return text
    want = {w for w in re.findall(r'[a-z0-9]{4,}', question.casefold())} - SMALL
    blocks = [b.strip() for b in re.split(r'\n+', text) if b.strip() and not b.startswith('#')]
    stem = [w.rstrip('s')[:7] for w in want]
    scored = [(sum(s in b.casefold() for s in stem), -i) for i, b in enumerate(blocks)]
    if not blocks or not scored or max(scored)[0] == 0 or -max(scored)[1] == 0:
        return text[:limit]
    return blocks[0][:limit // 2 - 5] + ' … ' + blocks[-max(scored)[1]][:limit // 2]


def place(db, question):
    """Evidence row for "where is Lorville": the location record in one plain line, or None."""
    if not PLACE.search(question):
        return None
    asked = question.casefold().replace('\u2019', "'"); best = None
    for name, body in db.execute("SELECT name,body FROM records WHERE category='locations' AND length(name)>2 AND instr(?,lower(name))>0 AND "+CURRENT+" ORDER BY length(name) DESC, rowid DESC LIMIT 20", (asked,)):
        if re.search(r'(?<!\w)' + re.escape(name.casefold()) + r'(?!\w)', asked):
            best = json.loads(body); break
    if not isinstance(best, dict):
        return None
    from .import_boundary import record_fields
    parent = best.get('parent'); parent = parent.get('name') if isinstance(parent, dict) else None
    kind = best.get('type'); kind = kind.get('name') if isinstance(kind, dict) else None
    text = best['name'] + (f' ({re.sub(r"(?<=[a-z])(?=[A-Z])", " ", kind).lower()})' if isinstance(kind, str) else '')
    text += (f' is at {parent}' if isinstance(parent, str) else ' is') + (f' in the {best["system"]}' if isinstance(best.get('system'), str) else '') + '.'
    if isinstance(best.get('description'), str):
        text += ' ' + ' '.join(best['description'].split())[:400]
    name, _, source, recorded = record_fields(best)
    return ('locations', name, text, source, recorded)


def picks(kb, question, *, version=None):
    """Evidence rows (as Knowledge.search returns them) that start with the article about the named topic, or None.

    Plain text search ranks "Stanton" articles by word counts and used to return Chris Roberts and Wikelo instead."""
    if not isinstance(question, str) or len(question) > 300:
        return None
    asked = subject(question)
    topic, by_name = asked or ('', False)
    topic = KNOWN.get(topic.casefold(), topic)
    with kb.connect() as db:
        here = place(db, question)
        row = (_exact(db, topic) or _exact(db, topic + ' System')) if topic else None
        if row is None:
            title = named_article(db, question)
            row = _exact(db, title) if title else None
            topic = title or topic
        if row is None or not article_text(row):
            return [here] if here else None
        if not by_name and db.execute("SELECT 1 FROM records WHERE category='ships' AND lower(name)=lower(?) LIMIT 1", (topic,)).fetchone():
            return None  # "what is a Carrack" is about the ship, not its article
    from .import_boundary import record_fields
    name, _, source, recorded = record_fields(row)
    first = (CATEGORY, name, re.sub(r'\[([^\]]+)\]\([^)]*\)', r'\1', passage(article_text(row), question, 2700))[:900], source, recorded)
    # Index rows are only links; and more than these do not fit beside a whole article at the smallest context.
    more = [hit for hit in kb.search(topic, limit=8, version=version) if hit[1] != name and hit[0] != 'galactapedia_index']
    return ([here] if here else []) + [first] + ([] if here else more[:1])


def lookup(kb, query):
    if not isinstance(query, str) or not query.strip() or len(query) > 200 or any(ord(c) < 32 for c in query):
        raise ValueError('Enter a lore topic or exact article title (maximum 200 characters).')
    with kb.connect() as db:
        row = _exact(db, query) or _exact(db, query.strip() + ' System')
    if row is not None:
        detail = row.get('detail') if isinstance(row.get('detail'), dict) else {}
        lines = [f"{row.get('title', query)} — Galactapedia (offline copy)"]
        for key in ('template', 'category', 'tag'):
            value = detail.get(key)
            if isinstance(value, str) and value:
                lines.append(f'{key.title()}: {value[:300]}')
        text = article_text(row)
        lines.append(text[:4000] + (' …' if len(text) > 4000 else '') if text else 'No article text stored; rerun knowledge acquisition.')
        url = detail.get('rsi_url')
        if isinstance(url, str) and url.startswith('https://'):
            lines.append('Source: ' + url[:300])
        lines.append(RIGHTS)
        return '\n'.join(lines)
    hits = kb.search(query, limit=8, category=CATEGORY)
    if not hits:
        return 'No matching local lore. Run "Acquire initial knowledge" in the Knowledge tab to download the Galactapedia.'
    lines = ['Lore matches (Galactapedia, offline). Use /lore with an exact title for the full article.']
    for _, name, snippet, _, _ in hits:
        lines.append(f'{name} — {snippet[:300]}')
    return '\n'.join(lines)
