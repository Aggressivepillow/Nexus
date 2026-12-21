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
NEAREST_TO=re.compile(r"\b(?:nearest|closest)\b.{1,40}? to (?P<place>[a-z0-9][a-z0-9 '&\-]{1,59})$")
BETWEEN=(re.compile(r"\bbetween (?P<start>[a-z0-9][a-z0-9 '&\-]{1,59}?) and (?P<end>[a-z0-9][a-z0-9 '&\-]{1,59})$"),
         re.compile(r"\b(?:on (?:the|my|our) way|en route|along the way|on (?:the|a|my) (?:trip|route))(?: from (?P<start>[a-z0-9][a-z0-9 '&\-]{1,59}?))? to (?P<end>[a-z0-9][a-z0-9 '&\-]{1,59})$"))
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


def place_in(t,words):
    """The place named in a folded question ("near Lorville", "nearest clinic to Area18"), or None for here."""
    place=None
    for pattern in (NEAREST_TO,PLACE):
        for match in pattern.finditer(t):
            name=re.sub(r'^(?:the|my)\s+','',match['place'].strip(" '-"))
            name=re.sub(r'\s+(?:system|right now|now|please)$','',name)
            if name and name not in HERE and not re.search(words,name):place=name
    return place


def parse(text):
    """{'place': str|None} for a refuel-stop question, with 'start' (None: from here) and place as the end when it names a
    trip ("on the way to Area18", "between Hurston and microTech"), else None. Pure."""
    if not isinstance(text,str) or not 3<=len(text.strip())<=160:return None
    t=re.sub(r'\s+',' ',text.casefold().replace('\u2019',"'").strip())
    t=re.sub(r'^(?:(?:hey |ok |okay )?(?:nexus|copilot|co-pilot)[, ]+)?(?:please |can you |could you |tell me |give me )*','',t,count=1).rstrip('?.! ')
    if not any(p.search(t) for p in ASK):return None
    trip=next((m for p in BETWEEN if (m:=p.search(t))),None)
    if trip is not None:
        start,end=(re.sub(r'^(?:the|my)\s+|\s+(?:system|right now|now|please)$','',v.strip(" '-")) if v else None for v in (trip['start'],trip['end']))
        return {'place':end,'start':None if start in HERE else start}
    return {'place':place_in(t,FUEL)}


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


def near(rows,stops,names):
    """(closest tier or None, stop rows of that tier, stations in orbit before Lagrange points)."""
    ranked=sorted(((t,bool(LAGRANGE_NAME.match(r['name'])),r['name'],r) for r in stops if (t:=tier(r,names)) is not None),key=lambda e:e[:3])
    return (ranked[0][0],[r for t,_,_,r in ranked if t==ranked[0][0]]) if ranked else (None,[])


def listed(shown):
    return shown[0] if len(shown)==1 else ', '.join(shown[:-1])+' or '+shown[-1]


def along(rows,ends,limit=2):
    """Lines naming refuel stops near both ends of a trip, and the gateway between two systems. ends: two name lists
    running from the system to the place. No order, distance or fuel need is claimed."""
    stops=stations(rows);lines=[]
    for names in ends:
        found,same=near(rows,stops,names)
        if found is None:lines.append(f'None of the stations in my records near {names[-1]} mention refueling.');continue
        body=names[-1] if found==0 else next((n for n in names[1:] if key(n)==planet(same[0])),names[-1]) if found==1 else system_name(same[0])+' system'
        text=f'{names[-1]} itself lists refueling.' if found==0 else f'Refuel stops around {body}: '+listed([spot(r) for r in same[:limit]])+'.' if found==1 else f'Refuel stops in the {body}: '+listed([spot(r) for r in same[:limit]])+'.'
        if text not in lines:lines.append(text)
    here,there=(re.sub(r'\s+system$','',names[0],flags=re.I) for names in ends)
    if key(here)!=key(there):
        gate=next((r for r in stops if key(system_name(r))==key(here) and key(r['name'])==key(there)+'gateway'),None)
        if gate is not None:lines.append(f"{gate['name']} in {system_name(gate)} lists refueling before the jump to {there}.")
    return lines


def low_fuel_stops(kb,values,limit=2):
    """'Everus Harbor (at Hurston) or ...' near the live location, or '' when it or the records are unknown."""
    live=values.get('location_names')
    if kb is None or not (isinstance(live,tuple) and live and all(isinstance(n,str) and n.strip() for n in live)):return ''
    rows=locations(kb);found,same=near(rows,stations(rows),[n.strip() for n in live][:8])
    return '' if found is None else 'here' if found==0 else listed([spot(r) for r in same[:limit]])


def reply(kb,ask,values=None,*,spoken=False):
    """Plain-language answer. values: latest fresh telemetry ({} when not connected)."""
    rows=locations(kb);stops=stations(rows)
    if not stops:return 'I have no refuel stations in my records yet. Acquire location knowledge in the Knowledge tab, then ask again.'
    if 'start' in ask:
        ends=[]
        for place in (ask['start'],ask['place']):
            live=(values or {}).get('location_names')
            if place is None and not (isinstance(live,tuple) and live and all(isinstance(n,str) and n.strip() for n in live)):
                return 'I do not know where you are yet. Connect game telemetry, or name both ends: where can I refuel between Hurston and microTech.'
            names=[n.strip() for n in live][:8] if place is None else area(rows,place)
            if names is None:return f"I don't know a place called {place.title()}. Try a planet, station or system."
            if names=='ambiguous':return f"There is more than one {place.title()}. Name a planet or system instead."
            ends.append(names if len(names)>1 else [names[0].title() if names[0].islower() else names[0]])
        return ' '.join(along(rows,ends,SPOKEN))+' I have no distances, so check your fuel and the route in the starmap.'
    if ask.get('place'):
        names=area(rows,ask['place'])
        if names is None:return f"I don't know a place called {ask['place'].title()}. Try a planet, station or system, for example: where can I refuel near Hurston."
        if names=='ambiguous':return f"There is more than one {ask['place'].title()}. Add the system by asking, for example: refuel stations in Pyro."
    else:
        live=(values or {}).get('location_names')
        if not (isinstance(live,tuple) and live and all(isinstance(n,str) and n.strip() for n in live)):
            return 'I do not know where you are yet. Connect game telemetry, or name a place: where can I refuel near Hurston.'
        names=[n.strip() for n in live][:8]
    best,same=near(rows,stops,names)
    where=names[-1] if ask.get('place') is None or len(names)>1 else names[0].title()
    if best is None:return f'None of the stations in my records near {where} mention refueling. Check the starmap in game.'
    if best==0:
        return f"You can refuel right here: the {same[0]['name']} record lists refueling." if not ask.get('place') else f"{same[0]['name']} itself lists refueling."
    shown=[spot(r) for r in same[:SPOKEN if spoken else TYPED]]
    body=next((n for n in names[1:] if key(n)==planet(same[0])),where)
    text=f'Refuel stops around {body}: {listed(shown)}.' if best==1 else f'Refuel stops in the {system_name(same[0])} system: {listed(shown)}.'
    if len(same)>len(shown):text+=f' {len(same)-len(shown)} more in my records.'
    return text+' I have no distances, so check the starmap for the closest.'
