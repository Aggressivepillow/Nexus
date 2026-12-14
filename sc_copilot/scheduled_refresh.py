"""Scheduled acquisition creates proposals, never applies them."""
import re

ARCHIVES={'lifeforms','galactapedia_index','comm_links_index'}
VERSIONED_INDEXES={'commodities_index'}


def validate(category,version):
    if not isinstance(category,str) or not isinstance(version,str):raise ValueError('Invalid category or version.')
    category,version=category.strip(),version.strip()
    if category in ARCHIVES:
        if version:raise ValueError('Archive data has no game patch; leave version blank.')
    elif category in VERSIONED_INDEXES or re.fullmatch(r'(?:ships|locations|missions|items_[A-Za-z0-9_]{1,80})',category):
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.\-]{0,79}',version):raise ValueError('Exact provider game version required.')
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
