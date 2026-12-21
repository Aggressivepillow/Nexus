"""Refuel stops in plain words: "where can I refuel?", "nearest gas station", "refuel stations in Pyro".

Answers from the saved Wiki location records only: orbital stations and rest stops whose description says they refuel
ships. The records carry no distances or routes, so stops are ordered by the planet they belong to and the reply says
so. Nothing is fetched, nothing is sent to the game, and no model is called.
"""
import json
import re

SPOKEN=2;TYPED=5
FUEL=r"(?:re-?fuel(?:ing|ling)?|fuel|gas|petrol|hydrogen)"
STOP=r"(?:stations?|stops?|places?|spots?|depots?|points?)"
ASK=(re.compile(r"\bwhere(?:'s| is| are| can| could| should| do| would)?\b(?: (?:i|we|you|to|the|a|an|some|get|find|buy|go|nearest|closest|next|place|station|stop|for|of|more))* "+FUEL+r"\b(?! (?:does|do|is|use|tank|gauge|level|port|intake))"),
     re.compile(r"\b(?:nearest|closest|next|nearby|any|find|show|list|good) (?:me )?(?:(?:the|a|an|my|some|nearest|closest|nearby) )*"+FUEL+r"(?: "+STOP+r"\b)"
                r"|\b(?:nearest|closest) (?:(?:the|a|an) )*"+FUEL+r"$"),
     re.compile(r"\b(?:nearest|closest|nearby|any|find|good) (?:me )?(?:(?:the|a|an|nearest|closest|nearby) )*"+STOP+r" (?:to|for|that can|where i can) (?:a |get )?"+FUEL+r"\b"),
     re.compile(r"^(?:refuel(?:ing|ling)?|fuel|gas) (?:stations?|stops?)\b"))
PLACE=re.compile(r"\b(?:near(?: to)?|close to|closest to|around|in|from|at|by) (?P<place>[a-z0-9][a-z0-9 '&\-]{1,59}?)(?=[?.!,]|$)")
HERE=frozenset(('here','me','us','this place','where i am','where we are','my location','this system','the area','this area'))
SERVICE=re.compile(r"\brefuel|\bstop by this station for fuel\b",re.I)
# Lagrange rest stops orbit the star in the records; their name says which planet they belong to.
LAGRANGE_NAME=re.compile(r'([a-z]{3})[- ]l[1-5]\b',re.I)
LAGRANGE={'hur':'hurston','cru':'crusader','arc':'arccorp','mic':'microtech'}


def key(value):
    return re.sub(r'[^a-z0-9]','',value.casefold()) if isinstance(value,str) else ''


def system_name(row):
    system=row.get('system')
    return re.sub(r'\s+system$','',system.strip(),flags=re.I) if isinstance(system,str) else ''


def parse(text):
    """{'place': str|None} for a refuel-stop question, else None. Pure."""
    if not isinstance(text,str) or not 3<=len(text.strip())<=160:return None
    t=re.sub(r'\s+',' ',text.casefold().replace('\u2019',"'").strip())
    t=re.sub(r'^(?:(?:hey |ok |okay )?(?:nexus|copilot|co-pilot)[, ]+)?(?:please |can you |could you |tell me |give me )*','',t,count=1).rstrip('?.! ')
    if not any(p.search(t) for p in ASK):return None
    place=None
    for match in PLACE.finditer(t):
        name=re.sub(r'^(?:the|my)\s+','',match['place'].strip(" '-"))
        name=re.sub(r'\s+(?:system|right now|now|please)$','',name)
        if name and name not in HERE and not re.search(FUEL,name):place=name
    return {'place':place}


def locations(kb):
    """Newest saved record per (name, system)."""
    newest={}
    with kb.connect() as db:
        for (body,) in db.execute("SELECT body FROM records WHERE category='locations'"):
            try:row=json.loads(body)
            except ValueError:continue
            if not isinstance(row,dict) or not isinstance(row.get('name'),str):continue
            spot=(key(row['name']),key(system_name(row)));old=newest.get(spot)
            if old is None or patch(row)>patch(old):newest[spot]=row
    return list(newest.values())


def patch(row):
    version=row.get('version')
    return [int(n) for n in re.findall(r'\d+',version if isinstance(version,str) else '')[:6]]


def child(row,field):
    value=row.get(field)
    return value.get('name') if isinstance(value,dict) and isinstance(value.get('name'),str) else ''


def stations(rows):
    """Stations a pilot can dock at whose description says they refuel; not asteroid fields, clinics or closed plants."""
    return [r for r in rows if child(r,'type').startswith('Manmade') and isinstance(r.get('description'),str)
            and SERVICE.search(r['description']) and r.get('hide_in_starmap') is not True]


def planet(row):
    """Folded name of the planet a station belongs to, or '' when it only belongs to the system."""
    match=LAGRANGE_NAME.match(row['name'])
    return LAGRANGE.get(match[1].casefold(),'') if match else key(child(row,'parent'))


def area(rows,place):
    """(names from system to place) for a typed place, None when unknown, 'ambiguous' when it is in several systems."""
    want=key(place)
    if any(key(system_name(r))==want for r in rows):return [place]
    found=[r for r in rows if key(r['name'])==want]
    if not found:return None
    if len({key(system_name(r)) for r in found})>1:return 'ambiguous'
    names=[found[0]['name']];row=found[0];system=system_name(row)
    for _ in range(4):
        above=child(row,'parent')
        if not above or key(above)==key(system):break
        names.insert(0,above)
        row=next((r for r in rows if key(r['name'])==key(above) and system_name(r)==system),None)
        if row is None:break
    return [system]+names


def tier(row,names):
    """0 at the station, 1 same planet, 2 same system, None elsewhere. names run from the system to the place."""
    folded=[key(re.sub(r'\s+system$','',n,flags=re.I)) for n in names]
    if len(folded)>1 and key(row['name'])==folded[-1] and key(system_name(row))==folded[0]:return 0
    if key(system_name(row))!=folded[0]:return None
    return 1 if planet(row) and planet(row) in folded[1:] else 2


def spot(row):
    match=LAGRANGE_NAME.match(row['name']);above=child(row,'parent')
    if match or not above or key(above)==key(system_name(row)):return row['name']
    return f"{row['name']} (at {above})"


def reply(kb,ask,values=None,*,spoken=False):
    """Plain-language answer. values: latest fresh telemetry ({} when not connected)."""
    rows=locations(kb);stops=stations(rows)
    if not stops:return 'I have no refuel stations in my records yet. Acquire location knowledge in the Knowledge tab, then ask again.'
    if ask.get('place'):
        names=area(rows,ask['place'])
        if names is None:return f"I don't know a place called {ask['place'].title()}. Try a planet, station or system, for example: where can I refuel near Hurston."
        if names=='ambiguous':return f"There is more than one {ask['place'].title()}. Add the system by asking, for example: refuel stations in Pyro."
    else:
        live=(values or {}).get('location_names')
        if not (isinstance(live,tuple) and live and all(isinstance(n,str) and n.strip() for n in live)):
            return 'I do not know where you are yet. Connect game telemetry, or name a place: where can I refuel near Hurston.'
        names=[n.strip() for n in live][:8]
    ranked=sorted(((t,bool(LAGRANGE_NAME.match(r['name'])),r['name'],r) for r in stops if (t:=tier(r,names)) is not None),key=lambda e:e[:3])   # in orbit first
    where=names[-1] if ask.get('place') is None or len(names)>1 else names[0].title()
    if not ranked:return f'None of the stations in my records near {where} mention refueling. Check the starmap in game.'
    if ranked[0][0]==0:
        return f"You can refuel right here: the {ranked[0][3]['name']} record lists refueling." if not ask.get('place') else f"{ranked[0][3]['name']} itself lists refueling."
    best=ranked[0][0];same=[r for t,_,_,r in ranked if t==best];shown=[spot(r) for r in same[:SPOKEN if spoken else TYPED]]
    listed=shown[0] if len(shown)==1 else ', '.join(shown[:-1])+' or '+shown[-1]
    body=next((n for n in names[1:] if key(n)==planet(same[0])),where)
    text=f'Refuel stops around {body}: {listed}.' if best==1 else f'Refuel stops in the {system_name(same[0])} system: {listed}.'
    if len(same)>len(shown):text+=f' {len(same)-len(shown)} more in my records.'
    return text+' I have no distances, so check the starmap for the closest.'
