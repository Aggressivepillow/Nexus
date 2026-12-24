"""Which refinery pays off best for an ore: "where should I refine Quantainium?" (2026-12-24).

UEX publishes, per refinery station, how many percent more or less refined material each ore gives there, and a rating for
each refining method. Both are two small public lists, fetched with the automatic knowledge sync's market step at most once a
week, or at once with /refinery-yields. Answers come from the saved copy and say how old it is. No model; nothing is sent.
"""
import json
import math
import re
import time
import urllib.request

BASE='https://api.uexcorp.uk/2.0/'
AGE=7*86400
SPELLING={'quantanium':'quantainium','quantainum':'quantainium','quantinium':'quantainium','aluminium':'aluminum'}
SYSTEMS=('stanton','pyro','nyx')


def fold(name):
    return re.sub(r'[^a-z0-9]','',re.sub(r'\((?:ore|raw)\)','',str(name).casefold()))


def fetch(part,*,opener=None):
    from .core import NoRedirect,strict_small_json
    from .provider_retry import RetryBudget
    opener=opener or urllib.request.build_opener(NoRedirect(),urllib.request.ProxyHandler({}))
    request=urllib.request.Request(BASE+part,headers={'Accept':'application/json','User-Agent':'SC-CoPilot/0.2'})
    raw=RetryBudget().read(opener,request,timeout=15,limit=2*1024*1024)
    if len(raw)>2*1024*1024:raise ValueError('Refinery response too large.')
    data=strict_small_json(raw.decode('utf-8'),max_depth=32)
    if not isinstance(data,dict) or data.get('status')!='ok' or not isinstance(data.get('data'),list):raise ValueError('Unexpected refinery response.')
    return [r for r in data['data'][:2000] if isinstance(r,dict)]


def _name(value,limit=80):
    value=' '.join(str(value or '').split())
    return value if value.isprintable() and len(value)<=limit else ''


def trimmed(yields,methods):
    """Only the fields the answers use, checked. ValueError when nothing usable is left."""
    out={'yields':[],'methods':[]}
    for r in yields:
        ore,place,value=_name(r.get('commodity_name')),re.sub(r'^Refinement (?:Center|Processing) - ','',_name(r.get('space_station_name') or r.get('terminal_name'))),r.get('value')
        if ore and place and type(value) in (int,float) and math.isfinite(value) and -100<value<100:
            out['yields'].append({'ore':ore,'place':place,'system':_name(r.get('star_system_name')),'value':value})
    for r in methods:
        name=_name(r.get('name'))
        ratings=[r.get(k) for k in ('rating_yield','rating_cost','rating_speed')]
        if name and all(type(v) is int and 1<=v<=3 for v in ratings):out['methods'].append(dict(zip(('name','yield','cost','speed'),(name,*ratings))))
    if not out['yields']:raise ValueError('The refinery list was empty.')
    return out


def _table(db):db.execute('CREATE TABLE IF NOT EXISTS refinery_yields (id INTEGER PRIMARY KEY CHECK(id=1), fetched REAL, body TEXT)')


def saved(kb):
    """(fetched, data) or (0, None)."""
    with kb.connect() as db:
        _table(db);row=db.execute('SELECT fetched,body FROM refinery_yields WHERE id=1').fetchone()
    if not row:return 0,None
    try:return float(row[0]),json.loads(row[1])
    except (ValueError,TypeError):return 0,None


def refresh(kb,*,now=None,fetcher=fetch):
    data=trimmed(fetcher('refineries_yields'),fetcher('refineries_methods'))
    with kb.connect() as db:
        _table(db);db.execute('INSERT OR REPLACE INTO refinery_yields VALUES (1,?,?)',(time.time() if now is None else now,json.dumps(data)))
    return data


def keep_fresh(kb,*,now=None,fetcher=fetch):
    """For the sync: fetch when the saved copy is a week old. A failure keeps the old copy and is tried again next time."""
    now=time.time() if now is None else now
    fetched=saved(kb)[0]
    if fetched and now-fetched<AGE:return ''
    try:return f"Refinery yields refreshed: {len(refresh(kb,now=now,fetcher=fetcher)['yields'])} rows."
    except (OSError,ValueError):return 'Refinery yields were not available; the saved ones are kept.'


BEST=re.compile(r"(?:(?:where(?:'s| is| should i| do i| can i| would i)?|which|what(?:'s| is)?)(?: (?:the )?(?:best )?(?:place|station|refinery))?(?: (?:is )?(?:the )?best)?(?: (?:should|can|do) i use)?(?: (?:to|for))?(?: refin(?:e|ing))?(?: my)?|best (?:refinery|place to refine|station to refine)(?: (?:for|to refine))?) (?P<ore>[a-z]+)(?: ore)?(?: in (?P<system>stanton|pyro|nyx))?")
ORE_FIRST=re.compile(r"best (?:(?P<ore>[a-z]+) refinery|refinery (?:for|yield for) (?P<ore2>[a-z]+))(?: in (?P<system>stanton|pyro|nyx))?")
METHOD=re.compile(r"(?:what(?:'s| is)|which(?: is)?) (?:the )?(?:(?P<a>best|cheapest|fastest|quickest) )?(?:refin(?:ing|ery) (?:method|process))(?: (?:is )?(?:the )?(?P<b>best|cheapest|fastest|quickest))?(?: should i use)?")
ORES=frozenset(('agricium','aluminum','beryl','bexalite','borase','copper','corundum','gold','hephaestanite','ice','iron','laranite','lindinium',
                'quantainium','quartz','savrilium','silicon','taranite','tin','titanium','torite','tungsten','ouratite','riccite','stileron','aslarite'))


def parse(text):
    """('ore', name, system or None), ('method', 'best'|'cheapest'|'fastest') or None. Pure."""
    if not isinstance(text,str) or len(text)>160:return None
    t=' '.join(text.casefold().replace('\u2019',"'").split()).rstrip(' ?.!')
    t=re.sub(r'^(?:(?:nexus|hey|ok|okay|so)[, ]+)+','',t)
    if m:=METHOD.fullmatch(t):
        want=m['a'] or m['b'] or 'best'
        return 'method','fastest' if want=='quickest' else want
    # A refinery has to be what is asked about: "where can I sell gold" is another question.
    if not re.search(r'\brefin(?:e|ing|ery)\b',t):return None
    for pattern in (ORE_FIRST,BEST):
        if m:=pattern.fullmatch(t):
            word=m['ore'] or m.groupdict().get('ore2')
            word=SPELLING.get(word,word)
            if word in ORES:return 'ore',word,m['system']
    return None


def age(seconds):
    return 'today' if seconds<86400 else f'{int(seconds//86400)} day'+('s' if seconds>=2*86400 else '')+' ago'


def reply(kb,text,*,now=None):
    ask=parse(text)
    if ask is None:return None
    now=time.time() if now is None else now
    fetched,data=saved(kb)
    if not data:return "I don't have refinery yields saved yet. Automatic knowledge sync fetches them, or type /refinery-yields to get them now."
    tail=f'UEX community figures saved {age(max(0,now-fetched))}; check the refinery terminal.'
    if ask[0]=='method':
        key,pick={'best':('yield',max),'cheapest':('cost',min),'fastest':('speed',max)}[ask[1]]   # cost 1 is the cheap end, speed 3 the quick one
        methods=data.get('methods') or []
        if not methods:return None
        top=[m for m in methods if m[key]==pick(x[key] for x in methods)]
        words={'best':'give the most material','cheapest':'cost the least','fastest':'finish soonest'}[ask[1]]
        return f"By UEX's ratings, these {words}: {', '.join(m['name'] for m in top)}. {tail}"
    _,ore,system=ask
    rows=[r for r in data.get('yields',[]) if fold(r['ore'])==ore and (not system or r['system'].casefold()==system)]
    if not rows:return f"UEX lists no refinery yield for {ore.title()}"+(f' in {system.title()}' if system else '')+f'. {tail}'
    rows.sort(key=lambda r:(-r['value'],r['place']))
    name=ore.title();best=rows[0]['value']
    top=[r for r in rows if r['value']==best]
    def shown(r):return r['place']+(f" ({r['system']})" if r['system'] and r['system'] not in r['place'] else '')
    head=(f"Best for {name}: {', '.join(shown(r) for r in top[:3])}"+(f' and {len(top)-3} more' if len(top)>3 else '')+f', {best:+g}% yield.')
    rest=[r for r in rows if r['value']<best][:2]
    if rest:head+=' Next: '+'; '.join(f"{shown(r)} {r['value']:+g}%" for r in rest)+'.'
    return f'{head} {tail}'


def update_reply(kb,*,fetcher=fetch):
    try:data=refresh(kb,fetcher=fetcher)
    except (OSError,ValueError) as exc:return f'UEX unavailable ({type(exc).__name__}); refinery yields were not updated.'
    return f"Refinery yields saved: {len(data['yields'])} rows from UEX. Ask, for example, where should I refine Quantainium?"
