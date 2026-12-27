"""Contracts by activity in plain words: "what racing contracts are there?", "any medical missions in Stanton?".

Groups the released missions in the saved Wiki records by activity from their title, internal name and reward type, for
work the older keyword search (/missions) cannot tell apart. Shows recorded pay, typical time, systems and standing. The
records do not say what a contract terminal offers now, and most have no pay. Local only; no model is called.
"""
import re
from .contract_intel import missions,money
from .ship_catalog import number

SPOKEN=3;TYPED=8
# activity -> (what the player says, what the record says)
ACTIVITIES={
    'racing':(r"rac(?:e|es|ing)|time trials?",r'\[racetype\]|racing|\btimetrial|time trial'),
    'medical':(r"medical|medic|rescue|healing",r'medical|medicine|rescue|[^a-z]med\. '),
    'data':(r"data(?: running| runner| theft| heist)?|hacking",r'dataheist|data (?:transfer|breach|theft)|hackprevention|blackbox'),
    'boarding':(r"boarding|hijack(?:ed|ing)?",r'boardship|boarding|hijackedship|shiphijacked|boarded vessel'),
    'refueling':(r"refuel(?:ing|ling)?",r'refuel'),
    'repair':(r"repairs?|handyman|maintenance",r'repair|handyman'),
    'courier':(r"courier|package|box delivery|delivery",r'courier|package|_delivery_|deliverypilot'),
    'ground combat':(r"fps|bunker|ground(?: combat)?|on[- ]foot|infantry",r'eliminateall|eliminatespecific|eliminateboss|facilitydelve|bunker|_fps_|killanimals'),
    'bounty':(r"bount(?:y|ies)",r'^bounty hunter$|bounty'),
    'salvage':(r"salvage|salvaging",r'^salvage$|salvage'),
    'mining':(r"mining",r'^mining$|purchase order'),
    'hauling':(r"hauling|cargo|freight",r'^hauling$'),
    'investigation':(r"investigation|missing person|detective",r'^investigation$|missingperson')}
NOUN=r"(?:missions?|contracts?|jobs?|gigs?|work)"
ASK={name:re.compile(r"\b(?:"+said+r") "+NOUN+r"\b|\b"+NOUN+r"(?: (?:are|is) there)? (?:for|about|with|that involve|involving|in) (?:"+said+r")\b") for name,(said,_) in ACTIVITIES.items()}
FRAME=re.compile(r"^(?:what|which|any|are there|is there|find|show|list|best|good|top|do you know|i want|i need|give me|(?:il)?legal|unlawful|criminal|"+'|'.join(v[0] for v in ACTIVITIES.values())+r")\b")
# The player's own log or tracked contract, and how-to questions, are answered elsewhere.
OTHER=re.compile(r"\b(?:my|have i|did i|i've|we've|finished|completed|tracked|this (?:mission|contract)|how (?:do|to|can)|ships?|loadout|weapons?|should i)\b")
SYSTEM=re.compile(r"\b(stanton|pyro|nyx|terra)\b")
UNLAWFUL=re.compile(r"\b(?:illegal|unlawful|criminal|outlaw)\b")


def parse(text):
    """{'activity','system' or None,'illegal': bool} for a contracts-by-activity question, else None. Pure."""
    if not isinstance(text,str) or not 3<=len(text.strip())<=160:return None
    t=re.sub(r'\s+',' ',text.casefold().replace('\u2019',"'").strip())
    t=re.sub(r'^(?:(?:hey |ok |okay )?(?:nexus|copilot|co-pilot)[, ]+)?(?:please |can you |could you |tell me |show me |give me |find me )*','',t,count=1).rstrip('?.! ')
    if t.startswith('/') or OTHER.search(t) or not FRAME.search(t):return None
    activity=next((name for name,pattern in ASK.items() if pattern.search(t)),None)
    if activity is None:return None
    system=SYSTEM.search(t)
    return {'activity':activity,'system':system[1].title() if system else None,'illegal':bool(UNLAWFUL.search(t))}


def title(row):
    """The recorded title without the game's fill-in tokens ("[RaceType] Open Track" -> "Open Track"), or ''."""
    text=re.sub(r'\[[^\]]*\]','',row['title']) if isinstance(row.get('title'),str) else ''
    text=re.sub(r'\(\s*\)|#(?!\d)','',' '.join(text.split()))
    text=re.sub(r'\s+([,:.])',r'\1',text).strip(' :-#,.')
    text=re.sub(r'\s+(?:near|at|for|of|to|in|from)$','',text)
    return text[:70] if len(re.findall('[A-Za-z]',text))>3 else ''


def patch(value):
    return [int(p) for p in re.findall(r'\d+',value if isinstance(value,str) else '')[:6]]


def matching(kb,ask):
    # No activity: every contract of the asked kind (crime_ask).
    record=re.compile(ACTIVITIES[ask['activity']][1],re.I) if ask['activity'] else None;rows=[]
    for row in missions(kb):
        if row.get('released') is not True or row.get('not_for_release') is True or row.get('work_in_progress') is True:continue
        if 'servicebeacon' in str(row.get('debug_name')).casefold():continue   # player-made beacons, not contracts with a giver
        if (row.get('illegal') is True)!=ask['illegal']:continue
        if record and not any(isinstance(row.get(k),str) and record.search(row[k]) for k in ('title','debug_name','reward_scope')):continue
        systems=[s for s in row.get('star_systems') or () if isinstance(s,str)] if isinstance(row.get('star_systems'),list) else []
        if ask['system'] and systems and ask['system'] not in systems:continue
        rows.append((row,systems))
    newest=max((patch(row.get('version')) for row,_ in rows),default=[])
    return [(row,systems) for row,systems in rows if patch(row.get('version'))==newest]


def reply(kb,ask,values=None,*,spoken=False):
    found=matching(kb,ask);kind=' '.join(filter(None,('illegal' if ask['illegal'] else '',ask['activity'])));place=f" in {ask['system']}" if ask['system'] else ''
    if not found:
        return f'I have no released {kind} contracts{place} in my records.'+(' Refresh missions in the Knowledge tab if they are empty.' if next(missions(kb),None) is None else '')
    groups={}
    for row,systems in found:
        name=title(row)
        if not name:continue
        g=groups.setdefault(name.casefold(),{'title':name,'pay':[],'minutes':[],'systems':set(),'givers':set(),'standing':set(),'count':0,'open':False})
        g['count']+=1;g['systems'].update(systems)
        g['pay']+=[v for v in (number(row.get('reward_min')),number(row.get('reward_max'))) if v]
        if number(row.get('time_to_complete_minutes')):g['minutes'].append(number(row['time_to_complete_minutes']))
        if isinstance(row.get('mission_giver'),str) and not re.search(r'[\[_]|sender not found',row['mission_giver'],re.I):g['givers'].add(row['mission_giver'][:40])
        rank=row.get('min_standing_name')
        if isinstance(rank,str) and 'PLACEHOLDER' not in rank and rank not in ('Neutral','Not Eligible'):g['standing'].add(rank[:40])
        else:g['open']=True
    ranked=sorted(groups.values(),key=lambda g:(-max(g['pay'],default=0),not g['open'],-g['count'],g['title']))
    def line(g):
        parts=[]
        if g['pay']:parts.append(f'pays {money(min(g["pay"]))}'+(f' to {money(max(g["pay"]))}' if max(g['pay'])!=min(g['pay']) else '')+' UEC')
        if g['minutes']:parts.append(f'about {min(g["minutes"]):.0f}'+(f' to {max(g["minutes"]):.0f}' if round(max(g['minutes']))!=round(min(g['minutes'])) else '')+' min')
        if g['systems']:parts.append('/'.join(sorted(g['systems'])))
        if g['givers']:parts.append('from '+' or '.join(sorted(g['givers'])[:2]))
        if g['standing'] and not g['open']:parts.append('needs standing ('+(sorted(g['standing'])[0] if len(g['standing'])==1 else 'varies')+')')
        return g['title']+(': '+', '.join(parts) if parts else '')
    if not ranked:return f'I have {len(found)} released {kind} contracts{place} in my records, but their names are only filled in on the contract board, so I can\'t list them.'
    count=f'{len(found)} released {kind} contract'+('s' if len(found)!=1 else '')+place
    if spoken:
        said=[g['title']+(f', paying from {money(min(g["pay"]))}' if g['pay'] else '') for g in ranked[:SPOKEN]]
        return f'My records have {count}, for example '+'; '.join(said)+'. Check a contract terminal for what is offered now.'
    lines=[f'{count[0].upper()+count[1:]} in my records ({len(ranked)} different):']+['- '+line(g) for g in ranked[:TYPED]]
    if len(ranked)>TYPED:lines.append(f'{len(ranked)-TYPED} more; add a system, or use /missions with a keyword.')
    version=next((row.get('version') for row,_ in found if row.get('version')),'unknown')
    lines.append(f'From Wiki mission records (game version {version}), not what is offered now. Contracts without a listed pay have none recorded'+('' if ask['illegal'] else '; illegal ones are left out')+'.')
    return '\n'.join(lines)
