"""Station services in plain words: "nearest clinic", "where can I refine ore", "refineries in Stanton".

Uses the same saved Wiki location records and ordering as refuel_ask: stations whose description names the service, by
planet and then system, because the records carry no distances. Cities such as Area18 have no service list in the
records, and the reply says so. Nothing is fetched, nothing is sent to the game, and no model is called.
"""
import re
from .refuel_ask import SERVICE as REFUELS,area,key,listed,locations,near,place_in,planet,spot,system_name

SPOKEN=2;TYPED=5
STOP=r"(?:stations?|stops?|places?|spots?|shops?|stores?)"
# service -> (what the player calls it, what the record calls it, plural label)
SERVICES={'repair':(r"(?:(?:ship )?repair(?:s|ed|ing)?(?: (?:my|the|our) ship)?(?: (?:bays?|docks?|pads?|services?))?|(?:my |the |our )?ship (?:repaired|fixed)|fix(?:ed)? (?:my|the|our) ship)",REFUELS.pattern,'Repair stops'),
          'clinic':(r"(?:clinics?|hospitals?|med(?:ical)? ?(?:bays?|centers?|centres?|care|help|treatment|stations?)|heal(?:ed|ing)?|patched up|treat(?:ed|ment))",r'\bclinics?\b|\bhospitals?\b','Clinics'),
          'refinery':(r"(?:refiner(?:y|ies)(?: decks?)?|refin(?:e|ing)(?: (?:my |some |the )?(?:ores?|minerals?|materials?|rocks?|quantanium))?)",r'\brefiner(?:y|ies)\b','Refineries'),
          'restock':(r"(?:restock(?:ing)?|re-?arm(?:ing)?|(?:more )?(?:missiles|countermeasures|ammo|ammunition))",r'\brestocking\b','Restocking stops'),
          'ship components':(r"(?:ship )?components?",r'\bship components\b','Ship component shops'),
          'ship weapons':(r"ship weapons?",r'\bship weapons\b','Ship weapon shops'),
          'cargo transfer':(r"(?:cargo (?:transfers?|cent(?:er|re)s?|decks?|services?))",r'\bcargo (?:transfers?|services?)\b','Cargo transfer stations')}
# More words after the service ("where is the refinery terminal", "clinic missions") make it another question.
END=r"(?=$|[?.!,]| (?:near|close|closest|around|in|from|at|by|to|here|nearby|right now|now|please|"+STOP+r")\b)"


def ask_patterns(words):
    return (re.compile(r"\bwhere(?:'s| is| are| can| could| should| do| would)?\b(?: (?:i|we|you|to|the|a|an|my|some|get|find|buy|go|nearest|closest|next|place|station|stop|for|of|more))* "+words+END),
            re.compile(r"\b(?:nearest|closest|next|nearby|any|find|show|list) (?:me )?(?:(?:the|a|an|some|nearest|closest|nearby|"+STOP+r"|to|for|with|that has|get|buy) )*"+words+END),
            re.compile(r"\b(?:how (?:far|close)|distances?|range)\b(?: (?:is|are|to|from|the|a|an|any|my|some|nearest|closest|nearby|next|me|here|"+STOP+r"))* "+words+r"(?: "+STOP+r")?"+END),
            re.compile(r"^"+words+r"(?: "+STOP+r")? (?:near|close to|around|in|at|by)\b"),
            re.compile(r"^(?:is|are) there (?:a|an|any) "+words+END))


EXAMPLE={'repair':'where can I repair near Hurston','refinery':'nearest refinery to Hurston'}


ASK={name:ask_patterns(words) for name,(words,_,_) in SERVICES.items()}


def parse(text):
    """{'service': name, 'place': str|None} for a station service question, else None. Pure."""
    if not isinstance(text,str) or not 3<=len(text.strip())<=160:return None
    from .refinery_yields import parse as best_refinery   # "where should I refine gold" asks which refinery pays best
    if best_refinery(text) is not None:return None
    t=re.sub(r'\s+',' ',text.casefold().replace('\u2019',"'").strip())
    t=re.sub(r'^(?:(?:hey |ok |okay )?(?:nexus|copilot|co-pilot)[, ]+)?(?:please |can you |could you |tell me |give me )*','',t,count=1).rstrip('?.! ')
    service=next((name for name,patterns in ASK.items() if any(p.search(t) for p in patterns)),None)
    if service is None:return None
    return {'service':service,'place':place_in(t,SERVICES[service][0])}


def offering(rows,service):
    record=re.compile(SERVICES[service][1],re.I)
    return [r for r in rows if isinstance(r.get('description'),str) and record.search(r['description']) and r.get('hide_in_starmap') is not True
            and isinstance(r.get('type'),dict) and str(r['type'].get('name')).startswith('Manmade') and not r['name'].casefold().startswith('wip')]


def reply(kb,ask,values=None,*,spoken=False):
    """Plain-language answer. values: latest fresh telemetry ({} when not connected)."""
    label=SERVICES[ask['service']][2];rows=locations(kb);places=offering(rows,ask['service'])
    if not places:return f'I have no {label.lower()} in my records yet. Acquire location knowledge in the Knowledge tab, then ask again.'
    if ask.get('place'):
        names=area(rows,ask['place'])
        if names is None:return f"I don't know a place called {ask['place'].title()}. Try a planet, station or system."
        if names=='ambiguous':return f"There is more than one {ask['place'].title()}. Name a planet or system instead."
    else:
        live=(values or {}).get('location_names')
        if not (isinstance(live,tuple) and live and all(isinstance(n,str) and n.strip() for n in live)):
            return 'I do not know where you are yet. Connect game telemetry, or name a place, for example: '+EXAMPLE.get(ask['service'],'nearest clinic to Hurston')+'.'
        names=[n.strip() for n in live][:8]
    where=names[-1] if ask.get('place') is None or len(names)>1 else names[0].title()
    tier,same=near(rows,places,names)
    fixes=ask['service']=='repair'
    note=' Cities have no service list in my records, so they are not included.'
    if tier is None and fixes:return f'None of the stations in my records near {where} list ship services.'+note
    if tier==0 and fixes and ask.get('place'):return f"{same[0]['name']} itself services ships, so land there and ask for repairs from the pad."
    if tier==0 and fixes:return f"You are at {same[0]['name']}, which services ships, so ask for repairs from the landing pad."
    if tier is None:return f'None of the stations in my records near {where} list that service.'+note
    if tier==0:return f"{same[0]['name']} itself lists {'a clinic' if ask['service']=='clinic' else 'a refinery' if ask['service']=='refinery' else ask['service']}."
    shown=[spot(r) for r in same[:SPOKEN if spoken else TYPED]]
    body='around '+next((n for n in names[1:] if key(n)==planet(same[0])),where) if tier==1 else f'in the {system_name(same[0])} system'
    text=f'{label} {body}: {listed(shown)}.'+(f' {len(same)-len(shown)} more in my records.' if len(same)>len(shown) else '')
    if fixes:text+=' My records list refueling there rather than repairs; stations that refuel ships normally repair them on the same pad.'
    if fixes and spoken:return text+" I can't measure exact distances from here."
    return text+(' I have no distances.' if spoken else ' I have no distances, so check the starmap for the closest.'+note)
