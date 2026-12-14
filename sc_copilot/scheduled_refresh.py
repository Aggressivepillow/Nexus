"""Scheduled acquisition creates proposals, never applies them."""
import re
import hashlib
import json
import os
import tempfile
from pathlib import Path
from .delta import LIMIT,read_delta,fingerprint

ARCHIVES={'lifeforms','galactapedia_index','comm_links_index'}
VERSIONED_INDEXES={'commodities_index'}


def validate(category,version):
    if not isinstance(category,str) or not isinstance(version,str):raise ValueError('Invalid category or version.')
    category,version=category.strip(),version.strip()
    if category in ARCHIVES:
        if version:raise ValueError('Archive data has no game patch; leave version blank.')
    elif category in VERSIONED_INDEXES or re.fullmatch(r'(?:ships|locations|missions|items_[A-Za-z0-9_]{1,80})',category):
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.\-]{0,79}',version) or version.casefold()=='unknown':raise ValueError('Exact provider game version required.')
    else:raise ValueError('Unsupported scheduled category.')
    return category,version


def export(kb,category,version,path):
    category,version=validate(category,version)
    if category=='lifeforms':
        from .lifeform_index import export as fetch
        return fetch(kb,path)
    if category in ARCHIVES or category in VERSIONED_INDEXES:
        from .index_refresh import export_index
        return export_index(kb,category,version,path)
    from .reconciliation import export as fetch
    return fetch(kb,[category],version,path)


def validate_batch(selection,version):
    """One shared exact patch for patch-scoped categories; archive targets use none."""
    if not isinstance(selection,str) or not isinstance(version,str) or len(selection)>1000:raise ValueError('Invalid acquisition selection.')
    names=[name.strip() for name in selection.split(',')]
    if not 1<=len(names)<=8 or len(set(names))!=len(names):raise ValueError('Choose 1–8 distinct acquisition targets.')
    if all(name in ARCHIVES for name in names) and version.strip():raise ValueError('Archive-only batch requires no patch.')
    return tuple(validate(name,'' if name in ARCHIVES else version) for name in names)


def export_batch(kb,selection,version,path,*,exporter=None):
    """Stage individual proposals; publish exactly one complete batch or no file."""
    targets=validate_batch(selection,version)
    destination=Path(path).resolve()
    if destination.exists() or destination==kb.path.resolve():raise ValueError('Choose a new proposal filename.')
    exporter=exporter or export
    changes={};reports=[];total=0
    with tempfile.TemporaryDirectory(prefix='.copilot-refresh-',dir=destination.parent) as folder:
        for index,(category,patch) in enumerate(targets):
            proposal=Path(folder)/f'part-{index}.json'
            reports.append(str(exporter(kb,category,patch,proposal)))
            if not proposal.exists():continue
            with proposal.open('rb') as stream:raw=stream.read(LIMIT+1)
            total+=len(raw)
            if total>LIMIT:raise ValueError('Combined proposal exceeds size limit; no batch published.')
            prepared=read_delta(proposal,hashlib.sha256(raw).hexdigest())
            expected={'creatures','npcs'} if category=='lifeforms' else {category}
            if not set(prepared)<=expected or set(prepared)&set(changes):raise ValueError('Unexpected or overlapping category in staged proposal.')
            for key,(base,rows) in prepared.items():
                changes[key]={'base_sha256':base,'records':rows}
        if not changes:return 'No changes requiring a combined proposal; no file written.'
        # Every constituent baseline must still match; application rechecks them.
        with kb.connect() as db:
            db.execute('BEGIN')
            for key,change in changes.items():
                if fingerprint(db,key)!=change['base_sha256']:raise ValueError('Local baseline changed during collection; no batch published.')
        raw=json.dumps({'format':'sc-copilot-category-delta-v1','categories':changes},ensure_ascii=False,allow_nan=False).encode('utf-8')
        if len(raw)>LIMIT:raise ValueError('Combined proposal exceeds size limit.')
        staged=Path(folder)/'combined.json'
        staged.write_bytes(raw)
        os.link(staged,destination)
    return f'Combined proposal: {len(changes)} categories, {sum(len(c["records"]) for c in changes.values())} replacement rows. SHA-256: {hashlib.sha256(raw).hexdigest()}. Review before applying; no database records changed.'
