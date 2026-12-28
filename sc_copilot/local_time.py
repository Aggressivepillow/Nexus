"""Day and night on the ground: "is it night at Lorville?", "when is sunrise at New Babbage?", "how long is a day on Daymar?".

Two things are needed. How long each planet's day lasts, how the sun sits over it and where the places are is fixed; those
figures come from an MIT-licensed community database (Valalol, Star-Citizen-Navigation; notice in third_party/licences) and were
compared on 2026-12-22 with the Wiki's planet pages and a second community list. Where the sun stands right now is not: updates shift
it by an amount nobody publishes, and no openly licensed source has it for Alpha 5.0. So Nexus does not guess it. The player says
once "the sun is setting at Lorville" and it is worked out from that sighting for every place on the same planet or moon.
A second sighting shows how far off the first one had become. Local file only; nothing is read from or sent to the game.
"""
import json
import math
import re
import time

# Body: (hours per day, sun's height above the equator, half the sun's width, {place: (latitude, longitude)}); angles in degrees.
BODIES={
    'Aberdeen':(2.6,12.83,3.03,{'HDMS Anderson':(48.63,98.5),'HDMS Norgaard':(28.71,125.94),'Barton Flats Aid Shelter':(-35.54,75.95),
        'Klescher Rehabilitation Facility':(-34.71,78.53)}),
    'ArcCorp':(3.11,5.60,1.33,{'Area 04':(31.98,-117.59),'Area 06':(19.52,-171.51),'Area 11':(36.24,38.04),'Area 17':(-32.18,-117.28),
        'Area 18':(-19.11,-171.12),'Area 20':(-36.1,38.35)}),
    'Arial':(5.51,12.84,3.03,{'HDMS Bezdek':(46.8,-83.5),'HDMS Lathan':(9.3,5.67)}),
    'Calliope':(4.59,3.96,0.94,{'Rayari Anvik Research Outpost':(20.67,-145.31),'Rayari Kaltag Research Outpost':(-31.22,1.75),
        'Shubin Mining Facility SMCa-6':(5.96,77.89),'Shubin Mining Facility SMCa-8':(-14.08,46.54),
        'Shubin Processing Facility SPMC-1':(-13.45,-8.46),'Shubin Processing Facility SPMC-10':(-11.96,-161.53),
        'Shubin Processing Facility SPMC-11':(33.03,-68.93),'Shubin Processing Facility SPMC-14':(17.23,-5.3),
        'Shubin Processing Facility SPMC-3':(2.07,-2.74),'Shubin Processing Facility SPMC-5':(4.6,163.8)}),
    'Cellin':(4.45,8.51,2.02,{'Gallete Family Farms':(57.67,129.98),'Hickes Research Outpost':(-87.03,75.98),'Terra Mills HydroFarm':(66.51,15.46),
        'Tram & Myers Mining':(-22.26,179.43),'Ashburn Channel Aid Shelter':(-8.19,-89.33),"Flanagan's Ravine Aid Shelter":(19.02,142.01),
        'Julep Ravine Aid Shelter':(-61.38,-153.22),'Mogote Aid Shelter':(38.12,165.66),'Security Post Dipur':(-37.84,16.23),
        'Security Post Lespin':(0.87,-145.17),'Security Post Criska':(3.05,13.99)}),
    'Clio':(3.25,3.96,0.94,{'Rayari Cantwell Research Outpost':(25.04,135.25),'Rayari McGrath Research Outpost':(-3.19,-165.26),
        'Snake Pit':(-2.32,-166.47)}),
    'Crusader':(5.1,8.52,2.02,{'Orison':(44.55,-9.26)}),
    'Daymar':(2.48,8.54,2.03,{'ArcCorp Mining Area 141':(-52.09,95.75),'Bountiful Harvest Hydroponics':(-68.37,-58.05),'Kudre Ore':(-38.8,-50.38),
        'Shubin Mining Facility SCD-1':(48.52,-49.89),'Dunlow Ridge Aid Shelter':(14.77,100.46),'Eager Flats Aid Shelter':(40.03,-27.62),
        'Tamdon Plains Aid Shelter':(-61.64,-169.96),'Wolf Point Aid Shelter':(18.93,90.91),'TPF':(-45.39,79.29),'The Garden':(39.14,140.04),
        'Security Post Thaquray':(72.13,-94.1),'Security Post Moluto':(-49.39,10.1),'Security Post Prashad':(37.85,163.57),
        "Brio's Breaker Yard":(36.01,-137.61)}),
    'Euterpe':(4.28,3.96,0.94,{"Bud's Growery":(32.72,-73.76),'Devlin Scrap & Salvage':(6.97,86.07)}),
    'Hurston':(2.48,12.88,3.04,{'Lorville':(34.86,-113.62),'HDMS Edmond':(38.38,-111.28),'HDMS Hadley':(-31.2,-43.0),'HDMS Oparei':(-55.89,-172.56),
        'HDMS Pinewood':(8.61,5.22),'HDMS Stanhope':(47.3,163.0),'HDMS Thedus':(5.82,63.56),'HDSF Adlai':(32.48,-106.28),
        'HDSF Barnabas':(-14.63,157.8),'HDSF Breckinridge':(-28.51,129.33),'HDSF Colfax':(-11.74,23.04),'HDSF Damaris':(-8.13,154.95),
        'HDSF Elbridge':(18.08,61.81),'HDSF Hendricks':(-14.02,-86.25),'HDSF Hiram':(7.04,-161.41),'HDSF Hobart':(24.24,122.64),
        'HDSF Ishmael':(71.95,-149.07),'HDSF Millerand':(7.28,148.59),'HDSF Rufus':(-86.23,169.91),'HDSF Sherman':(9.69,-24.3),
        'HDSF Tamar':(-34.97,-81.51),'HDSF Tompkins':(35.4,62.65),'HDSF Zacharias':(-62.01,57.95),'Reclamation & Disposal Orinth':(37.42,-89.92)}),
    'Ita':(4.85,12.91,3.05,{'HDMS Ryder':(13.1,-123.73),'HDMS Woodruff':(40.34,62.41)}),
    'Lyria':(6.43,5.59,1.33,{'Humboldt Mines':(-30.13,-88.43),'Loveridge Mineral Reserve':(6.4,35.18),'Shubin Mining Facility SAL-2':(44.42,-19.59),
        'Shubin Mining Facility SAL-5':(55.96,38.63),'The Orphanage':(54.4,134.85),'Shubin Processing Facility SPAL-12':(17.53,144.36),
        'Shubin Processing Facility SPAL-3':(-21.51,176.94),'Shubin Processing Facility SPAL-7':(54.07,-73.2),
        'Shubin Processing Facility SPAL-9':(2.09,-49.0),'Elsewhere':(-12.83,-18.06),"Teddy's Playhouse":(-33.66,58.94),'The Pit':(66.21,49.03),
        "Wheeler's":(-14.89,-104.16),'Buckets':(-23.55,-160.69),'Shubin Processing Facility SPAL-16':(69.75,-121.05),
        'Shubin Processing Facility SPAL-21':(84.11,142.76),'Launch Pad':(4.26,-163.03)}),
    'Magda':(1.94,12.93,3.05,{'HDMS Hahn':(16.23,-116.76),'HDMS Perlman':(-20.01,116.04),'Sketto Rock':(8.45,172.23)}),
    'microTech':(4.12,3.96,0.94,{'New Babbage':(48.04,38.85),'Rayari Deltana Research Outpost':(18.44,-136.95),
        'Shubin Mining Facility SM0-10':(17.38,-84.86),'Shubin Mining Facility SM0-13':(5.6,-99.99),'Shubin Mining Facility SM0-18':(2.51,-22.94),
        'Shubin Mining Facility SM0-22':(34.62,-88.31),'MT DataCenter 2UB-RB9-5':(-23.41,8.77),'MT DataCenter 4HJ-LVE-A':(-14.79,95.97),
        'MT DataCenter 5WQ-R2V-C':(-16.21,2.4),'MT DataCenter 8FK-Q2X-K':(-88.71,7.61),'MT DataCenter D79-ECG-R':(-68.37,56.93),
        'MT DataCenter E2Q-NSG-Y':(-20.73,11.55),'MT DataCenter QVX-J88-J':(-22.31,105.5),'MT DataCenter TMG-XEV-2':(80.07,158.84),
        'MT DataCenter KH3-AAE-L':(-22.02,120.32),'Calhoun Pass Emergency Shelter':(1.82,-20.34),'Clear View Emergency Shelter':(23.15,-131.53),
        'Nuiqsut Emergency Shelter':(-38.84,-15.48),'Point Wain Emergency Shelter':(37.64,-142.28),'Outpost 54':(-83.43,7.27),
        'Ghost Hollow':(8.57,97.38),'Test Facility Octagon':(49.22,-13.74)}),
    'Wala':(6.32,5.64,1.34,{'ArcCorp Mining Area 045':(2.15,177.14),'ArcCorp Mining Area 048':(-44.01,151.25),
        'ArcCorp Mining Area 056':(63.38,-23.28),'Lost and Found':(62.6,61.46),'ArcCorp Processing Center 123':(8.77,-62.22),
        'ArcCorp Processing Center 115':(5.68,169.77),'Good Times Temple':(41.4,122.21),'Shady Glen Farms':(17.98,94.38)}),
    'Yela':(1.82,8.50,2.02,{'ArcCorp Mining Area 157':(44.73,88.45),'Benson Mining Outpost':(-26.59,-79.92),'Deakins Research Outpost':(2.43,-42.24),
        'Aston Ridge Aid Shelter':(-48.04,6.6),'Kosso Basin Aid Shelter':(67.03,-104.84),'Nakamura Valley Aid Shelter':(15.12,155.77),
        'Talarine Divide Aid Shelter':(5.67,93.91),'Utopia':(-89.92,-76.0),'Security Post Wan':(-46.58,165.69),'Security Post Opal':(-33.95,21.84),
        "Connor's":(22.33,-118.67),'Afterlife':(18.56,-148.89)}),
}
FORMAT='nexus-sun-sightings-1'
MARGIN=5                 # minutes: how closely a person can call the moment the sun touches the horizon
OLD_DAYS=14              # after this a sighting is called old in the answer
SHIFTED=15               # minutes between a sighting and the forecast that count as a real shift
SHORTER=re.compile(r' (?:Aid Shelter|Emergency Shelter|Research Outpost|Mining Outpost|HydroFarm|Family Farms|Hydroponics)$')
ALIASES={'New Babbage':('Babbage',),'Klescher Rehabilitation Facility':('Klescher',),'ArcCorp':('Arc Corp',),'microTech':('micro tech',)}
# Places whose day length has no source Nexus may use, or that are not on the ground.
NO_DATA=re.compile(r"\b(?:pyro(?: ?(?:[iv]+|[1-6]))?|monox|bloom|terminus|ignis|vatra|adir|fairo|fuego|vuur|nyx(?: ?(?:i+|1))?|delamar|levski|checkmate|orbituary|ruin station|contested zone|ghost arena|green)\b",re.I)
STATION=re.compile(r"\b(?:everus harbou?r|baijini point|port tressler|seraphim(?: station)?|grim ?hex|(?:hur|cru|arc|mic) ?l ?[1-5]|(?:the )?space station)\b",re.I)


def _pattern(name):
    return r'[\W_]*'.join(re.findall(r'[a-z]+|\d+',name.casefold()))


def _names():
    """[(regex, body, place or None)], longest name first so "New Babbage" wins over "Babbage"."""
    found=[]
    for body,(_,_,_,places) in BODIES.items():
        for place in (None,*places):
            name=place or body;names={name,SHORTER.sub('',name),*ALIASES.get(name,())}
            if place and (code:=re.search(r'(?:Facility|DataCenter) (\S*\d\S*)$',name)):names.add(code[1])
            found+=[(n,body,place) for n in names]
    found.sort(key=lambda row:-len(row[0]))
    return [(re.compile(r'(?<![a-z0-9])'+_pattern(n)+r'(?![a-z0-9])',re.I),body,place) for n,body,place in found]


NAMES=_names()


def find(text):
    """(body, place or None, span) for the longest known name in text, else None."""
    for pattern,body,place in NAMES:
        if (match:=pattern.search(text)) is not None:return body,place,match.span()
    return None


# ---- Understanding what was said ---------------------------------------------------------------------------------

_END=r"(?: (?:right now|now|out|outside|there|here|yet|already|currently|at the moment|today|locally|(?:or|and) (?:day|night|dark|light)(?:time)?))*"
_STATE=r"(?:night(?: ?time)?|day(?: ?time)?|daylight|dark|light|morning|evening|sunny)"
_RISE=r"(?:sun ?rise|sun ?up|dawn|daylight|morning|daytime|day|light|the sun (?:to )?(?:rise|come up|rises|comes up|is up))"
_SET=r"(?:sun ?set|sun ?down|dusk|night(?:fall| ?time)?|dark|the sun (?:to )?(?:set|go down|sets|goes down|is down))"
_WHEN=r"(?:when(?:'s| is| will| does| do)?|what time(?:'s| is| will| does)?|how (?:long|much time|many (?:minutes|hours))(?: (?:is|do (?:i|we) have))?(?: left)?(?: until| till| til| before| to)|time (?:until|till|to))"
_FILL=r"(?: (?:it|it's|is|be|get|gets|the|next|there|a))*"
STATE=re.compile(rf"is it (?:still |already |currently |now )*{_STATE}{_END}|is the sun (?:still |already )?(?:up|down|out|shining|rising|setting){_END}")
CLOCK=re.compile(rf"(?:(?:what(?:'s| is)|tell me|give me) )?(?:the )?(?:local time|time of day)(?: is it)?{_END}")
PLACE_CLOCK=re.compile(rf"what(?:'s| is) the time{_END}|what time is it{_END}")
RISE=re.compile(rf"{_WHEN}{_FILL} {_RISE}{_END}")
SET=re.compile(rf"{_WHEN}{_FILL} {_SET}{_END}")
LENGTH=re.compile(rf"how long (?:is|are|does|do) (?:a |the |one )?(?:full )?(?:days?|nights?|day and night|day night cycle)(?: last)?{_END}")
SEEN=re.compile(r"(?:(?:i see|i can see|i'm watching|looks like|we have|there's|okay|ok) )*(?:(?:the )?sun(?:'s| is| has)?(?: just| now)* "
                r"(?P<sun>rising|setting|coming up|going down|rose|risen|set|came up|come up|went down|gone down)|(?:it's |it is |the |a )*(?P<noun>sun ?rise|sun ?set)(?: is| just)*)(?: (?:right now|now|just now|here|there))*")
SEEN_NEEDS=re.compile(r"\b(?:it's|it is|now|here|there|i see|i can see|i'm watching|looks like|we have|there's|at|on|in)\b")


def parse(text):
    """{'what': 'state'|'rise'|'set'|'length'|'saw rise'|'saw set', 'body', 'place', 'unknown'} or None. Pure."""
    if not isinstance(text,str) or not 5<=len(text.strip())<=160 or text.strip().startswith('/'):return None
    raw=text.strip().replace('\u2019',"'");asked=raw.endswith('?');body=place=unknown=None
    found=find(raw)
    if found is None:found=next(((None,None,m.span()) for m in (STATION.search(raw),NO_DATA.search(raw)) if m),None)
    phrase=raw
    if found is not None:
        body,place,(start,end)=found
        if body is None:unknown=raw[start:end]
        phrase=re.sub(r"(?: (?:at|in|on|over|near|for|around))?(?: the)? *\0(?:'s)?",' ',raw[:start]+'\0'+raw[end:])
    phrase=' '.join(re.sub(r"[^a-z0-9' ]",' ',phrase.casefold()).split())
    phrase=re.sub(r"^(?:(?:hey|ok|okay|nexus|computer|please|so|and|can you|could you|do you know|tell me) )*(?=\w)",'',phrase)
    if re.match(r"if (?:it's|it is|the sun) ",phrase):phrase=phrase[3:];asked=True   # "tell me if it's night at ..."
    phrase=re.sub(r' please$','',phrase)
    phrase=re.sub(r"^it's |^it is ",lambda m:'is it ' if asked else m[0],phrase)
    named=found is not None
    if not named and (away:=re.fullmatch(r"(.+?) (?:at|in|on) (?:the )?([a-z0-9' ]{3,40})",phrase)) and not re.fullmatch(r'(?:the )?moment|(?:this|my) .*',away[2]):
        # A place Nexus has never heard of: say so, rather than let a language model make up an answer.
        if any(p.fullmatch(away[1]) for p in (STATE,RISE,SET)):return {'what':'state','body':None,'place':None,'unknown':away[2]}
    phrase=re.sub(r' on (?:this|the) (?:planet|moon)$| at (?:this place|my location)$',' here',phrase)
    if (seen:=SEEN.fullmatch(phrase)) is not None and not asked and (named or SEEN_NEEDS.search(phrase)):
        rising=(seen['noun'] or '').replace(' ','')=='sunrise' or seen['sun'] in ('rising','coming up','rose','risen','came up','come up')
        what='saw rise' if rising else 'saw set'
    elif LENGTH.fullmatch(phrase):what='length'
    elif RISE.fullmatch(phrase):what='rise'
    elif SET.fullmatch(phrase):what='set'
    elif STATE.fullmatch(phrase) or CLOCK.fullmatch(phrase) or named and PLACE_CLOCK.fullmatch(phrase):what='state'
    else:return None
    return {'what':what,'body':body,'place':place,'unknown':unknown}


# ---- Working it out ----------------------------------------------------------------------------------------------

def horizon(body,place):
    """Degrees the planet turns between sunrise and local noon; 180 when the sun never sets there, 0 when it never rises."""
    _,tilt,width,places=BODIES[body];lat,tilt=math.radians(places[place][0]),math.radians(tilt)
    cosine=(math.sin(math.radians(-width))-math.sin(lat)*math.sin(tilt))/(math.cos(lat)*math.cos(tilt))
    return 180.0 if cosine<=-1 else 0.0 if cosine>=1 else math.degrees(math.acos(cosine))


def wrap(angle):
    return (angle+180)%360-180


def noon_angle(body,place,event):
    """The sun's angle past noon at longitude 0 at the moment it rises or sets at place."""
    edge=horizon(body,place)
    return wrap((edge if event=='set' else -edge)-BODIES[body][3][place][1])


def sun(body,place,sighting,now):
    """(degrees past local noon, -180 to 180; minutes to sunrise; minutes to sunset). The minutes are None in endless day or night."""
    hours=BODIES[body][0]
    angle=wrap(sighting['angle']+(now-sighting['at'])/(hours*3600)*360+BODIES[body][3][place][1])
    edge=horizon(body,place)
    if edge in (0.0,180.0):return angle,None,None
    minutes=lambda target:(target-angle)%360/360*hours*60
    return angle,minutes(-edge),minutes(edge)


def load(path):
    """{body: sighting} from the player's file; anything odd in it is left out. Raises OSError when it can't be read."""
    from .safe_store import read
    data=read(path);rows=data.get('bodies') if data.get('format')==FORMAT else None;out={}
    number=lambda v:type(v) in (int,float) and math.isfinite(v)
    for body,row in (rows if isinstance(rows,dict) else {}).items():
        if (body in BODIES and isinstance(row,dict) and number(row.get('at')) and row['at']>0 and number(row.get('angle')) and abs(row['angle'])<=180
                and row.get('event') in ('rise','set') and row.get('place') in BODIES[body][3]):
            out[body]={k:row[k] for k in ('at','angle','event','place')}
    return out


def save(path,sightings):
    from .safe_store import write
    write(path,json.dumps({'format':FORMAT,'bodies':sightings},indent=1),format=FORMAT)


# ---- Saying it ---------------------------------------------------------------------------------------------------

def _duration(minutes):
    from .session_log import duration
    return 'under a minute' if minutes<1 else 'about '+duration(round(minutes)*60,True)


def _age(seconds):
    days=int(max(0,seconds)//86400);hours=int(max(0,seconds)//3600)
    return f"{days} day{'s' if days!=1 else ''} ago" if days else f"{hours} hour{'s' if hours!=1 else ''} ago" if hours else 'within the last hour'


def _here(values):
    """(body, place) from the live location, most exact name first; either may be None."""
    names=(values or {}).get('location_names');body=None
    for name in reversed(names if isinstance(names,(tuple,list)) else ()):
        found=find(name) if isinstance(name,str) else None
        if found and found[1]:return found[0],found[1]
        if found and body is None:body=found[0]
    return body,None


def _example(body):
    return next(iter(BODIES[body][3]))


def reply(kb,ask,values=None,*,spoken=False,now=None,path=None):
    """Plain answer; saves only a sighting the player reported. Raises OSError when the file can't be read or written."""
    if ask.get('unknown'):
        name=ask['unknown']
        if STATION.fullmatch(name):return f"{name} is a station in space. I only work out sunrise and sunset for places on the ground."
        return f"I can't tell day from night at {name}. I only have reliable figures for places on the ground in Stanton."
    body,place=ask['body'],ask['place'];what=ask['what']
    if body is None:
        body,place=_here(values)
        if body is None:return "Which place? I can't see where you are. Ask, for example: is it night at Lorville?"
    hours=BODIES[body][0]
    if what=='length':return f"A full day on {body}, from one sunrise to the next, lasts {_duration(hours*60)}."
    if place is None:return f"That depends on where you are on {body}. Name a place there, for example {_example(body)}."
    if path is None:
        from .core import DATA
        path=DATA/'sun_sightings.json'
    now=time.time() if now is None else now
    sightings=load(path);known=sightings.get(body)
    if known is not None and known['at']>now+60:known=None   # the PC clock was moved back since
    if what.startswith('saw '):
        event=what[4:]
        if horizon(body,place) in (0.0,180.0):return f"By my figures the sun never crosses the horizon at {place}, so I can't use that one. Tell me about another place on {body}."
        off=None
        if known is not None:
            angle,_,_=sun(body,place,known,now);edge=horizon(body,place)
            off=abs(wrap(angle-(edge if event=='set' else -edge)))/360*hours*60
        sightings[body]={'at':now,'angle':noon_angle(body,place,event),'event':event,'place':place};save(path,sightings)
        text=f"Got it: sun{event} at {place}. From now on I can tell you day and night anywhere I know on {body}."
        if off is None:return text
        if off<=SHIFTED:return f"Got it: sun{event} at {place}. That's {_duration(off)} from what I expected, so my timing for {body} still holds."
        return f"Got it: sun{event} at {place}. That's {_duration(off)} off what I expected, so I've dropped the old timing for {body} and use this one."
    if known is None:
        return (f"I don't know yet where the sun stands over {body}. Next time you see it rise or set there, tell me, "
                f"for example: the sun is setting at {place}. After that I can work it out.")
    angle,rise,sets=sun(body,place,known,now)
    if rise is None:
        text=f"By my figures it's always {'day' if horizon(body,place)==180.0 else 'night'} at {place}."
    else:
        up=abs(angle)<horizon(body,place);clock=int((12+angle/15)%24*60);local=f'{clock//60%12 or 12}:{clock%60:02d} {"PM" if clock>=720 else "AM"}'
        if what=='rise':text=f"Sunrise at {place} is in {_duration(rise)}. It's {'day' if up else 'night'} there now."
        elif what=='set':text=f"Sunset at {place} is in {_duration(sets)}. It's {'day' if up else 'night'} there now."
        else:text=f"It's {'day' if up else 'night'} at {place}, around {local} local time. Sun{'set' if up else 'rise'} is in {_duration(sets if up else rise)}."
    age=now-known['at'];old=age>OLD_DAYS*86400
    if old:text+=f" I'm going by a sun{known['event']} you saw {_age(age)}, so this could be well off. Tell me when you next see the sun rise or set on {body}."
    elif spoken:text+=f' Give or take {MARGIN} minutes.'
    else:text+=f" Give or take {MARGIN} minutes, worked out from the sun{known['event']} you saw at {known['place']} {_age(age)}. A new patch since then could have shifted it."
    return text


HELP='/local-time place (day or night, local time and the next sunrise or sunset, from the last sunrise or sunset you reported there)'


def command(kb,text):
    verb,_,tail=text.strip().partition(' ')
    if verb!='/local-time':return None
    found=find(tail[:160])
    if found is None:
        if not tail.strip():raise ValueError('Use '+HELP)
        return reply(kb,{'what':'state','body':None,'place':None,'unknown':' '.join(tail.split())[:60]})
    return reply(kb,{'what':'state','body':found[0],'place':found[1],'unknown':None})
