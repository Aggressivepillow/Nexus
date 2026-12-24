"""The player's own ships added up: "tell me about my fleet", "what is my fleet worth", "what is my fleet missing".

Reads the hangar list (/hangar-add or a HangarXPLOR import) and the saved ship records. A figure a record lacks is left out
and counted, never filled in. Pledge prices are today's standard ones from the records, not what was paid. Read only.
"""
import re
import sqlite3

from .session_log import duration
from .ship_catalog import number,ships
from .ship_pick import newest_of

LEAD=r"(?:(?:hey |ok |okay )?(?:nexus|copilot|co-pilot)[, ]+)?(?:(?:please|can you|could you) )?(?:(?:tell me|show me|give me) )?"
FLEET=r"(?:my|the) (?:whole |entire )?(?:fleet|hangar)"
OWN=rf"(?:{FLEET}|my ships)"
ASK=tuple((kind,re.compile(f"{LEAD}(?:{said})")) for kind,said in (
    ('all',rf"(?:about )?{FLEET}(?: summary| overview| stats)?|(?:a )?(?:summary|overview|rundown) of {OWN}|(?:summari[sz]e|review|rate) {OWN}|"
           rf"(?:a )?(?:fleet|hangar) (?:summary|overview|report)|how (?:good |big )?is {FLEET}|how many ships (?:do i (?:have|own)|are in {FLEET})"),
    ('worth',rf"(?:what is|how much is|what's) {FLEET} worth(?: in (?:dollars|real money|pledge value))?|what are my ships worth|(?:what is )?the (?:pledge )?value of {OWN}"),
    ('cargo',rf"how much cargo (?:can|does|will) {OWN} (?:carry|hold|haul)|(?:what is )?(?:the )?total cargo (?:space |capacity )?(?:of|in|for|across) {OWN}|"
             rf"(?:which|what) (?:of my ships|ship in {FLEET}) (?:carries|holds|hauls|has) the most cargo"),
    ('missing',rf"(?:what is|what's) {FLEET} missing|what (?:roles|jobs) (?:am i|is {FLEET}) missing|what can(?:'t| not|not) (?:my fleet|my ships) do|"
               rf"(?:what|which) (?:roles|jobs) (?:does|can|do) {OWN} (?:cover|do)|(?:what|which) ship should i (?:add to|get for) {FLEET}")))
# (job as said, words the record's role must have). Cargo is by role too: a fighter's small box does not make it a hauler.
ROLES=(('combat',r'fighter|interceptor|gunship|gun ship|bomber|combat|anti-|destroyer|corvette|frigate|interdiction'),
       ('cargo',r'freight|cargo|transport'),('mining',r'mining'),('salvage',r'salvage'),('exploration',r'explor|pathfinder|expedition'),
       ('medical',r'medical'),('refueling',r'refuel'))


def parse(question):
    """'all', 'worth', 'cargo', 'missing' or None. Pure."""
    if not isinstance(question,str) or not 3<=len(question)<=120:return None
    t=re.sub(r'\s+',' ',question.casefold().replace('\u2019',"'")).strip().rstrip('?.! ')
    t=re.sub(r"\bwhat's\b",'what is',t);t=re.sub(r'(?: please| right now)$','',t)
    return next((kind for kind,pattern in ASK if pattern.fullmatch(t)),None)


def owned(kb):
    """Ship names on the hangar list, one per ship."""
    with kb.connect() as db:
        try:return [n for n, in db.execute('SELECT name FROM hangar ORDER BY id LIMIT 1000') if isinstance(n,str)]
        except sqlite3.OperationalError:return []      # no ship was ever added


def listed(names):
    counts={}
    for name in names:counts[name]=counts.get(name,0)+1
    words=[f'{n} x {name}' if n>1 else name for name,n in counts.items()]
    if len(words)>8:words=words[:8]+[f'{len(words)-8} more kinds']
    return words[0] if len(words)==1 else ', '.join(words[:-1])+' and '+words[-1]


def reply(kb,question):
    """The answer, or None when the question is not about the player's fleet."""
    kind=parse(question)
    if kind is None:return None
    names=owned(kb)
    if not names:return 'Your hangar list is empty. Add a ship with /hangar-add ship | location, or import a HangarXPLOR shiplist file, then ask again.'
    records={r['name'].casefold():r for r in newest_of(list(ships(kb,sorted(set(names)))))}
    missing_names=[n for n in names if n.casefold() not in records]
    if missing_names:   # saved names may differ in letter case from the records
        records={r['name'].casefold():r for r in newest_of(list(ships(kb)))}
        missing_names=[n for n in names if n.casefold() not in records]
    known=[records[n.casefold()] for n in names if n.casefold() in records]
    count=f"{len(names)} ship{'s' if len(names)!=1 else ''}"
    unknown=f' I have no record for {listed(missing_names)}, so that is left out.' if missing_names else ''
    if not known:return f'Your hangar list has {count}: {listed(names)}. I have no ship records for any of them yet, so update knowledge and ask again.'

    hauls=[r for r in known if number(r.get('cargo_capacity'))]
    cargo=sum(r['cargo_capacity'] for r in hauls)
    most=max(hauls,key=lambda r:r['cargo_capacity'],default=None)
    cargo_line=(f'Together they carry {cargo:,g} SCU; the most is the {most["name"]} with {most["cargo_capacity"]:,g}.' if most and len(known)>1
                else f'The {most["name"]} carries {most["cargo_capacity"]:,g} SCU.' if most else 'None of them has cargo space in my records.')
    priced=[r for r in known if number(r.get('msrp'))]
    worth_line=(f'Their standard pledge prices add up to ${sum(r["msrp"] for r in priced):,.0f}'+(f' for the {len(priced)} of {len(known)} that have one' if len(priced)<len(known) else '')
                +'. That is today\'s list price, not what you paid.') if priced else 'My records have no pledge price for them.'
    covered,gaps=[],[]
    for job,pattern in ROLES:
        fit=[r['name'] for r in known if re.search(pattern,str(r.get('role') or ''),re.I)]
        if fit:covered.append(f'{job} ({fit[0]}'+(f' and {len(set(fit))-1} more' if len(set(fit))>1 else '')+')')
        else:gaps.append(job)
    jobs_line=('Covered: '+', '.join(covered)+'.' if covered else 'None of them has one of the main jobs as its listed role.')
    gap_line=(f"Nothing listed for {', '.join(gaps[:-1])+' or '+gaps[-1] if len(gaps)>1 else gaps[0]}." if gaps else 'Every main job has at least one ship.')
    if kind=='cargo':return cargo_line+unknown
    if kind=='worth':return worth_line+unknown
    if kind=='missing':return f'{gap_line} {jobs_line}{unknown}\nJobs go by the role in each ship record, so a ship may still manage more than its role says.'
    waits=[(number(r.get('insurance',{}).get('claim_time')) if isinstance(r.get('insurance'),dict) else None,r['name']) for r in known]
    waits=[w for w in waits if w[0]]
    claim=f'\nThe longest insurance claim is the {max(waits)[1]}, about {duration(max(1,round(max(waits)[0]))*60,True)}.' if waits else ''
    return f'You have {count} on your list: {listed(names)}.{unknown}\n{cargo_line}\n{jobs_line} {gap_line}\n{worth_line}{claim}'
