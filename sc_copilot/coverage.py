"""Local snapshot coverage evidence. Counts do not establish source completeness."""
from .operations import label


def coverage(kb, version):
    version=label(version)
    if version.casefold()=='unknown':raise ValueError('Enter an explicit known snapshot version.')
    with kb.connect() as db:
        rows=db.execute('''SELECT category,count(*),
            sum(CASE WHEN version=? THEN 1 ELSE 0 END),
            sum(CASE WHEN version IS NULL OR trim(version)='' OR lower(version)='unknown' THEN 1 ELSE 0 END)
            FROM records GROUP BY category ORDER BY category''',(version,)).fetchall()
    total=sum(r[1] for r in rows);exact=sum(r[2] for r in rows);unknown=sum(r[3] for r in rows)
    lines=[f'Local coverage for exact version {version}: {total} records across {len(rows)} categories; {exact} exact, {unknown} unversioned, {total-exact-unknown} other versions.', 'Imported baseline row targets (not unique entities or upstream completeness):']
    by_cat={r[0]:r for r in rows}
    for cat,target in [('ships',311),('locations',2034),('missions',1832)]:
        _,count,match,unversioned=by_cat.get(cat,(cat,0,0,0))
        lines.append(f'{cat}: {count}/{target} supplied baseline rows; {match} exact version; {unversioned} unversioned.')
    lines.append('Per-category counts (first 256 categories):')
    lines.extend(f'{c}: {n} total, {e} exact, {u} unversioned, {n-e-u} other' for c,n,e,u in rows[:256])
    if len(rows)>256:lines.append('Additional categories omitted.')
    lines.append('No network request. Record counts and version tags do not establish accuracy, currentness, rights or coverage of every game entity.')
    return '\n'.join(lines)
