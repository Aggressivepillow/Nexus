"""Vocabulary hints, not acoustic training or live game evidence."""
import re

BASE=('Star Citizen','Gladius','Polaris','Carrack','Orison','MicroTech','Pyro','quantum drive','hydrogen fuel','shield regeneration','RMC','VTOL')
MAX_TERMS=24
MAX_CHARS=360

def valid_term(term):
    return isinstance(term,str) and 2<=len(term)<=64 and bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 .'-]*",term)) and any(c.isalpha() for c in term)

def hint_list(terms):
    """The words a recognizer is told to expect: valid, no repeats, capped. Used on this PC and by the online services."""
    result=[];seen=set()
    for term in terms:
        if not valid_term(term) or term.casefold() in seen:continue
        if len(result)>=MAX_TERMS or len(', '.join(result+[term]))>MAX_CHARS:break
        result.append(term);seen.add(term.casefold())
    return result

def hint_text(terms):return ', '.join(hint_list(terms))

def candidates(kb,query):
    query=query.strip()
    if not valid_term(query):raise ValueError('Enter 2–64 letters, numbers or ordinary name punctuation.')
    # Parameterized literal substring search; do not expose descriptions or player records.
    with kb.connect() as db:
        rows=db.execute("""SELECT substr(name,1,65) FROM records
            WHERE (category IN ('ships','locations','manufacturers','creatures','npcs') OR substr(category,1,6)='items_')
            AND instr(lower(name),lower(?))>0 AND length(name) BETWEEN 2 AND 64
            GROUP BY name COLLATE NOCASE
            ORDER BY CASE WHEN lower(name)=lower(?) THEN 0 ELSE 1 END,length(name),name COLLATE NOCASE LIMIT 40""",(query,query)).fetchall()
    return tuple(name for name, in rows if valid_term(name))[:20]
