"""Unattended application of internally acquired, non-destructive patch and lifeform records."""
import hashlib
import json
import tempfile
from collections import Counter
from pathlib import Path
from .delta import apply_delta,LIMIT
from .scheduled_refresh import AUTO,validate_batch
from .reconciliation import validate_scope,identity
from .wiki_refresh import matches_version


def scope(selection,version):
    targets=validate_batch(selection,version)
    for category,patch in targets:
        if category!='lifeforms':validate_scope(category,'validation' if patch==AUTO else patch)
    return targets


def canonical(row):
    return json.dumps(row,sort_keys=True,ensure_ascii=False,allow_nan=False)


def preflight(db,prepared,categories,version):
    if not set(prepared)<=set(categories):raise ValueError('Automatic update exceeds approved categories.')
    for category,(_,rows) in prepared.items():
        if not rows:raise ValueError('Automatic update cannot empty a category.')
        old=[json.loads(body) for body, in db.execute('SELECT body FROM records WHERE category=?',(category,))]
        before=Counter(canonical(r) for r in old)
        after=Counter(canonical(r) for r in rows)
        if category in ('creatures','npcs'):
            from .lifeform_index import archive_identity,additive_rows
            changed=[r for r in rows if archive_identity(r) is not None and after[canonical(r)]>before[canonical(r)]]
            if not changed or Counter(canonical(r) for r in additive_rows(category,old,changed))!=after:
                raise ValueError('Automatic archive update is not a non-destructive revision reconciliation.')
            continue
        replacement={}
        for row in rows:
            uid=identity(row)
            if matches_version(row,version) and uid:
                if uid in replacement:raise ValueError('Repeated target-patch identity.')
                replacement[uid]=row
            elif after[canonical(row)]>before[canonical(row)]:
                raise ValueError('Automatic update introduced an unverified patch or identity.')
        for row in old:
            key=canonical(row)
            if after[key]>=before[key]:continue
            uid=identity(row)
            new=replacement.get(uid) if matches_version(row,version) else None
            if new is None or not set(row)<=set(new):
                raise ValueError('Automatic update would discard existing records or fields.')
        for row in replacement.values():
            if category.startswith('items_') and row.get('type')!=category[6:]:
                raise ValueError('Automatic item category mismatch.')


def integrity_gate(db,prepared):
    if db.execute('PRAGMA quick_check').fetchall()!=[('ok',)]:
        raise ValueError('Database integrity verification failed; transaction rolled back.')
    db.execute("INSERT INTO records(records) VALUES('integrity-check')")
    for category,(_,rows) in prepared.items():
        count=db.execute('SELECT count(*) FROM records WHERE category=?',(category,)).fetchone()[0]
        if count!=len(rows):raise ValueError('Category count mismatch; transaction rolled back.')


def run(kb,selection,version,*,exporter=None,discover=None):
    targets=scope(selection,version)
    from .scheduled_refresh import export_batch,export as single_export
    from .lifeform_index import export_additive
    def individual(kb,category,patch,path):
        return export_additive(kb,path) if category=='lifeforms' else single_export(kb,category,patch,path)
    from .wiki_refresh import discover_default_version
    exporter=exporter or (lambda kb,selection,version,path:export_batch(kb,selection,version,path,exporter=individual))
    discover=discover or discover_default_version
    automatic=version.strip()==AUTO
    resolved=discover() if automatic else version.strip()
    categories=[c for c,_ in targets]
    for c in categories:
        if c!='lifeforms':validate_scope(c,resolved)
    approved=[key for c in categories for key in (('creatures','npcs') if c=='lifeforms' else (c,))]
    with tempfile.TemporaryDirectory(prefix='.copilot-auto-',dir=kb.path.parent) as folder:
        path=Path(folder)/'proposal.json'
        report=exporter(kb,','.join(categories),resolved,path)
        if automatic and discover()!=resolved:raise ValueError('Provider default changed during acquisition; no update applied.')
        if not path.exists():
            # The Wiki publishes data per game version and can lag a new patch by days; say what was compared.
            return (f'Automatic refresh [{resolved}]: no changes; local records already match the Star Citizen Wiki data for {resolved}, '
                    'the newest game version the Wiki has published. Nexus switches when the Wiki adds a newer one.') if resolved else \
                   'Automatic refresh [archive]: no changes.'
        with path.open('rb') as stream:raw=stream.read(LIMIT+1)
        if len(raw)>LIMIT:raise ValueError('Automatic proposal exceeds limit.')
        digest=hashlib.sha256(raw).hexdigest()
        count=apply_delta(kb,path,digest,preflight=lambda db,prepared:preflight(db,prepared,approved,resolved),precommit=integrity_gate)
    return f'Automatic refresh [{resolved or "archive"}]: {count} replacement rows committed after integrity checks. SHA-256: {digest}. Previous categories retained in bounded rollback history. Provider version is not confirmed player build.'
