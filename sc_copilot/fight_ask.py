"""How to fight one ship, in plain words: "how do I fight a Gladius?", "can my Sabre beat a Cutlass?" (F027, owner request 2026-12-21).

Built for a pilot who is new to combat. The advice comes from comparing two saved Wiki ship records: the enemy's and the ship
the player flies (telemetry, else the ship they set, else an ordinary single-seat fighter): combat speed, turn rate, shields
and hull, guns, turrets, missiles, EMP and jump-blocking gear, on both sides. For the ship being flown, telemetry adds its
current damage, switched-off weapons or shields, and travel mode. The rules of thumb follow combat_coach.py.

Records hold factory loadouts, so another player's ship can differ, and telemetry never says who the enemy is or where. The
"even or not" line multiplies guns by staying power on both sides: a rough guide to who wins a straight trade of fire, not a
prediction. None of it has been tested in a real fight. Read-only: nothing is sent to the game.
"""
import re
from statistics import median
from .combat_watch import pct
from .ship_catalog import by_class,ships
from .planning import ports
from .ship_facts import named,ship_list,tokens
from .ship_pick import EDITION,hull_of,nested,newest_of

ASK=r"(?:how (?:do|can|should|would|could|to)(?: (?:i|you|we))?|what(?:'?s| is) the best way to|best way to|teach me(?: how)? to|tell me how to|show me how to|help me(?: to)?|(?:any |some |give me |got any )*(?:tips|advice) (?:for|on|about)|can i|could i|should i|when should i)"
FIGHT=r"(?:(?:win|do|fare|survive|fight|go up|dog ?fight|win a (?:dog ?)?fight) against|(?:dog ?)?fight(?:ing)?|beat(?:ing)?|kill(?:ing)?|destroy(?:ing)?|defeat(?:ing)?|tak(?:e|ing) (?:on|down|out)|counter(?:ing)?|deal(?:ing)? with|surviv(?:e|ing)|attack(?:ing)?|engag(?:e|ing)|shoot(?:ing)? down|bring(?:ing)? down|fac(?:e|ing))"
AWAY=r"(?:escape(?: from)?|get away from|run (?:away )?from|out-?run|lose|shake(?: off)?|break off from|disengage from|evade)"
NOW=r"(?:i'?m|i am|we'?re|we are) (?:in a (?:dog ?)?fight with|fighting(?: against)?|up against|facing|being (?:attacked|chased|shot at) by|under attack (?:from|by)|dog ?fighting)"
HELP=r"[,.!]? (?:(?:so )?what (?:do|should) (?:i|we) do|how do (?:i|we) (?:win|beat (?:it|them|him|her)|fight (?:it|them|him|her))|any (?:tips|advice)|help(?: me)?|what now)"
OWN=r"(?: (?:in|with|using|flying|from) (?:my|a|an|the|our) (?P<own>[^,]{2,40}))?"
FORMS=tuple((mode,re.compile(pattern)) for mode,pattern in (
    ('fight',ASK+' '+FIGHT+r' (?P<foe>.+?)'+OWN),
    ('escape',ASK+' '+AWAY+r' (?P<foe>.+?)'+OWN),
    ('fight',r"can (?:my|an?|the) (?P<own>.{2,40}?) (?:beat|take on|take down|kill|win against|fight|survive) (?P<foe>.+)"),
    ('fight',r"what (?:do|should|can) (?:i|we) do (?:against|about) (?P<foe>.+?)"+OWN),
    ('fight',r"what (?:works|is good) against (?P<foe>.+)"),
    ('fight',r"(?:what(?:'?s| is| are) )?(?:the )?weak(?:ness(?:es)?| ?(?:spots?|points?)) (?:of|on|for) (?P<foe>.+)"),
    ('fight',r"(?:what(?:'?s| is| are) )?(?P<foe>.{2,40}?)(?:'s|s')? weak(?:ness(?:es)?| ?(?:spots?|points?))"),
    ('fight',r"is (?P<foe>.{2,40}?) (?:dangerous|a threat|(?:hard|tough|easy) to (?:fight|beat|kill))"),
    # A bare "I'm fighting a ..." is talk in the room; it counts once the player asks for something.
    ('now',NOW+r' (?P<foe>.+?)'+OWN+HELP),
    ('now',r"(?P<foe>.{2,40}?) is (?:attacking|chasing|shooting(?: at)?|fighting|following|on) (?:me|us|my tail)"+HELP),
))
CALL=re.compile(r"^(?:(?:hey |ok |okay )?(?:nexus|copilot|co-pilot)\b[, ]*)?(?:(?:so|well|ok|okay|please|hey|now|and|but|quick|can you|could you)\b[, ]+)*")
ARTICLE=re.compile(r"^(?:(?:an?|the|this|that|another|one|enemy|hostile|other) )+")
# Words that may stand next to a ship's name without meaning something else ("Gladius pilot"). "Mission", "paint" or "two" may not.
AROUND=frozenset(('ship','fighter','pilot','player','npc','enemy','hostile','pirate','bounty','alone','solo','by','myself','in','arena','commander','combat','a','dogfight','fight','safely','right','now','please','then','today'))
NICKNAMES={'connie':'constellation','cutty':'cutlass','tali':'retaliator','herc':'hercules','bucc':'buccaneer','cat':'caterpillar','msr':'mercury star runner','santokyai':"san'tok.y\u0101i",'khartu':'khartu-al'}
MILITARY=re.compile(r'^F\dA\b')   # "Hornet" means the F7C a player can buy before the navy's F7A
FIGHTER=re.compile(r'fighter|interceptor',re.I)
SMALL=4            # own ships up to this size class can dance around a bigger one
SAME=(.92,1.08)    # closer than this counts as equal
EDGE,EVEN,AVOID=2,.5,.04
MANY=12            # missiles worth a warning in the spoken answer


def parse(text):
    """{'mode': fight|now|escape, 'foe': words, 'own': words or None} for a question about fighting one kind of ship, else None.
    Pure, so it can't tell a ship from "a cold": reply() returns None when no ship is named."""
    if not isinstance(text,str) or not 5<=len(text.strip())<=160 or text.strip().startswith('/') or any(ord(c)<32 for c in text.strip()):return None
    t=' '.join(text.casefold().replace('\u2019',"'").split()).rstrip('?.! ');t=CALL.sub('',t,count=1)
    for mode,form in FORMS:
        match=form.fullmatch(t)
        if match is None:continue
        foe=ARTICLE.sub('',match['foe']);own=match.groupdict().get('own')
        if foe.startswith(('my ','our ','with ')) or foe in ('it','them','him','her','me'):return None
        return {'mode':mode,'foe':foe,'own':own}
    return None


def find(names,words):
    """The ships some words name, nothing when they say more than a ship's name. Several for a family ("Cutlass"). Pure."""
    words=' '.join(NICKNAMES.get(w,w) for w in (words or '').split())
    if not words:return []
    for form in dict.fromkeys((words,re.sub(r'es$','',words),re.sub(r's$','',words))):
        found=named(names,'ship '+form.title())   # speech has no reliable capitals, and this is known to be about a ship
        if found and all(t in AROUND or any(t in (n,n+'s',n+'es') for name in found for n in tokens(name)) for t in tokens(re.sub(r"'s\b",'',form))):
            return sorted(found,key=lambda n:(bool(EDITION.search(n)),bool(MILITARY.match(n)),not re.search(r'mk ii$',n,re.I)))
    return []


def turning(row):
    pitch,yaw=nested(row,'agility','pitch'),nested(row,'agility','yaw')
    return pitch+yaw if pitch and yaw else None


def crewed(row):return (nested(row,'crew','max') or 1)>1


def turret_guns(row):
    """Listed turret mounts whose gunner can cover the tail. A single-seater's turret is the pilot's own gun."""
    listed=row.get('turrets') if isinstance(row.get('turrets'),dict) else {}
    count=sum(len(listed[k]) for k in ('manned','remote') if isinstance(listed.get(k),list))
    return count if crewed(row) and nested(row,'weaponry','turret_sustained_dps') else 0


def guns(row,alone=False):
    """Sustained damage per second. alone: without the turrets that need a second person."""
    pilot,turrets=nested(row,'weaponry','pilot_sustained_dps') or 0,nested(row,'weaponry','turret_sustained_dps') or 0
    return pilot+(0 if alone and crewed(row) else turrets) or None


def staying(row):
    hull=hull_of(row)[0]
    return hull+(nested(row,'shield_hp') or 0) if hull else None


def speed(row):
    value=nested(row,'speed','scm')
    return value if value and value<400 else None   # the Fury LX is recorded at 900 m/s in combat mode


def figures(row,alone=False):
    return {'speed':speed(row),'turn':turning(row),'guns':guns(row,alone),'staying':staying(row)}


def ordinary(rows):
    """Median single-seat fighter, for when the player's own ship is unknown."""
    all_=[figures(r) for r in rows if FIGHTER.search(str(r.get('role'))) and not crewed(r)]
    return {key:median(v) if (v:=[f[key] for f in all_ if f[key]]) else None for key in ('speed','turn','guns','staying')}


def compare(mine,theirs):
    """-1 mine is lower, 0 about the same, 1 mine is higher, None unknown."""
    if not mine or not theirs:return None
    return -1 if mine/theirs<SAME[0] else 1 if mine/theirs>SAME[1] else 0


def odds(mine,theirs):
    """gunless (nothing to shoot back with), edge, even, behind or avoid, from guns times staying power on both sides, or None."""
    if not theirs['guns']:return 'gunless'
    if not all((mine['staying'],theirs['staying'])):return None
    ratio=(mine['guns'] or 0)*mine['staying']/(theirs['guns']*theirs['staying'])
    return 'edge' if ratio>=EDGE else 'even' if ratio>=EVEN else 'behind' if ratio>=AVOID else 'avoid'


def carries(row,kind):
    """Fitted from the factory. An empty mount that could take one (the Cutlass Black's) does not count."""
    return any(p.get('type')==kind and isinstance(p.get('equipped_item'),dict) for p in ports(row))


NAV='VEHICLE_MASTER_MODE_NAVIGATION'
WEAK_SHIELD,WEAK_HULL=25,50   # percent; below either, repair or recover first


def damaged(own,values):
    """Shields and hull left, from the live percentages. A shield that is only switched off is not damage."""
    hull,shield=pct(values.get('hull_pct')),pct(values.get('shield_pct'));full=hull_of(own)[0]
    if not full:return None
    off=values.get('power_shield_generators') is False or values.get('master_mode')==NAV or values.get('landed') is True
    return full*(100 if hull is None else hull)/100+(nested(own,'shield_hp') or 0)*(100 if shield is None or off else shield)/100


def condition(values):
    """What to put right on the player's ship before a fight. Only states telemetry reported; a landed ship is not judged on what is switched off."""
    out=[];hull,shield=pct(values.get('hull_pct')),pct(values.get('shield_pct'))
    if hull is not None and hull<=WEAK_HULL:out.append(f'Your hull is at {hull:.0f} percent, so repair before you pick this fight.')
    if values.get('landed') is True:return out
    if values.get('master_mode')==NAV:return out+["You're in NAV, where your weapons and shields are off. Switch to SCM first."]
    off=[label for key,label in (('power_weapons','weapons'),('power_shield_generators','shields')) if values.get(key) is False]
    if off:out.append(f"Your {' and '.join(off)} are switched off. Turn them on first.")
    if shield is not None and shield<=WEAK_SHIELD and 'shields' not in off:out.append(f'Your shields are at {shield:.0f} percent, so let them recover first.')
    return out


def strengths(foe,own):
    """What the player's own ship can use against this one, most useful first."""
    if not own:return []
    out=[];missiles=int(nested(own,'weaponry','missiles','count') or 0);turrets=nested(own,'weaponry','turret_sustained_dps')
    if carries(own,'EMP') and (nested(foe,'size_class') or 0)<=SMALL:out.append('Use your EMP: charge it as you close in, set it off within a few hundred meters, then shoot while they are shut down.')
    if missiles:out.append(f"You can carry {missiles} missile{'s' if missiles>1 else ''}. Fire one as you close in, so they have to dodge instead of shooting.")
    if turrets and crewed(own):out.append(f'With someone in your turrets you gain about {turrets:,.0f} damage a second.')
    if carries(own,'QuantumInterdictionGenerator'):out.append("You can block their jump, so they can't easily run from you.")
    return out


def study(foe,own,rows,values=None):
    """Everything the wording needs, from the two records. values: telemetry, only when own is the ship being flown."""
    theirs=figures(foe);mine=figures(own,alone=True) if own else ordinary(rows)
    if own and values:mine['staying']=damaged(own,values)
    size=nested(foe,'size_class') or 0
    flying=bool(own and values)
    return {'condition':condition(values) if flying else [],'nav':flying and values.get('landed') is not True and values.get('master_mode')==NAV,
            'weak':flying and ((h:=pct(values.get('hull_pct'))) is not None and h<=WEAK_HULL or (d:=pct(values.get('shield_pct'))) is not None and d<=WEAK_SHIELD),'strengths':strengths(foe,own),'theirs':theirs,'mine':mine,'known':own is not None,'odds':odds(mine,theirs) if mine['guns'] else 'unarmed' if own else None,
            'turn':compare(mine['turn'],theirs['turn']),'speed':compare(mine['speed'],theirs['speed']),
            'turrets':turret_guns(foe),'crewed':crewed(foe),'missiles':int(nested(foe,'weaponry','missiles','count') or 0),
            'ordnance':'missiles, torpedoes or bombs' if size>=5 or 'bomber' in str(foe.get('role')).casefold() else 'missiles',
            'sides':str(foe.get('shield_face_type')).casefold()=='quadrant','emp':carries(foe,'EMP'),'jam':carries(foe,'QuantumInterdictionGenerator'),
            'small':own is None or (nested(own,'size_class') or 0)<=SMALL}


def verdict(foe,own,s):
    name=foe['name'];me=f"your {own['name']}" if own else 'an ordinary fighter'
    rockets=f", but it can carry {s['missiles']} {s['ordnance']}" if s['missiles'] else ''
    return {'gunless':f'I have no guns on record for the {name}{rockets}.','edge':f'Good odds: {me} should win a straight trade of fire with the {name}.',
            'even':f'An even match on paper: {me} and the {name} are close, so flying decides it.',
            'behind':f"The {name} should win a straight trade of fire with {me}, so don't sit in front of it.",
            'avoid':f"Don't take the {name} alone. It has far more guns, shields and hull than {me}.",
            'unarmed':f"I have no guns on record for {me} that you can fire from the pilot's seat, so leave rather than fight the {name}."}.get(s['odds'],f"Here's how to fight the {name}.")


def position(s):
    """Where to be, and why."""
    you='you' if s['known'] else 'most fighters'
    if s['turrets']:
        return 'Its turrets can hit you from almost any side, even from behind, so never fly straight. '+('Keep sliding sideways, and stay close so the turrets have to swing after you.' if s['small'] else 'Keep your strongest shield side toward it.')
    if s['odds']=='gunless':return 'Get behind it, match its speed and stay there.'
    if s['turn']==1:return f'Its guns mostly point forward, and it turns slower than {you}. Get behind it and match its speed.'
    if s['turn']==-1:return f"Its guns mostly point forward, but it turns faster than {you}. Don't chase it in circles: keep some distance, slide sideways, and shoot as it crosses your nose."
    return 'Its guns mostly point forward'+(f', and it turns about as well as {you}' if s['turn']==0 else '')+'. Slow down before you pass it, slide to one side, and come around behind it.'


def leaving(s):
    away='turn away at an angle and boost'
    if s['speed']==1:return ("You're" if s['known'] else 'Most fighters are')+f' faster, so you can leave when you want: {away}.'
    why='' if s['speed'] is None else ("It's faster than " if s['speed']==-1 else 'It keeps up with ')+('you' if s['known'] else 'most fighters')+', so '
    return (why+'leave early' if why else 'Leave early')+f': {away} while your shields are still up.'


def special(s):
    out=[]
    if s['emp']:out.append('Watch for its EMP, a pulse that shuts your ship down. If it starts charging, get well away.')
    if s['jam']:out.append('It can block your jump, so get some distance before you try quantum travel.')
    return out


def tidy(name):return re.sub(r'^MISC ','',name)


def reply(kb,ask,values=None,*,spoken=False):
    """The advice, or None when no ship is named (the question then goes on to the usual routes)."""
    if not ask:return None
    if not find(ship_list(kb),ask['foe']):return None   # quick look at the names before reading every record
    rows=[r for r in ships(kb) if r.get('is_spaceship') is True];names={r['name'] for r in rows if len(r['name'])<=200}
    found=find(names,ask['foe'])
    if not found:return None
    flown=next((r for r in rows if r.get('class_name')==(values or {}).get('ship_class') and r.get('class_name')),None)
    rows={r['name']:r for r in newest_of(rows)};foe={**rows[found[0]],'name':tidy(found[0])}
    own=mine(kb,ask['own'],values,names,rows,flown)
    if own:own={**own,'name':tidy(own['name'])}
    if not any(figures(foe).values()):return f"My record for the {foe['name']} has no combat numbers."
    # Damage and switches belong to the ship being flown, not to another one the player asked about.
    live=values if own and values and own.get('class_name') and own['class_name']==(flown or by_class(kb,values.get('ship_class')) or {}).get('class_name') else None
    s=study(foe,own,list(rows.values()),live)
    # A family name picks one version; say which.
    asked=set(tokens(ask['foe']));exact=len(found)==1 or all(t in asked for t in tokens(foe['name']))
    note='' if exact else f"That's for the {foe['name']}. Other versions can differ."
    return (say if spoken else write)(foe,own,s,note,ask['mode'])


def mine(kb,words,values,names,rows,flown=None):
    """The player's ship: named in the question, flown now, or set by hand. Ground vehicles and unknown ships give None."""
    if words and (found:=find(names,words)):return rows[found[0]]
    flown=flown or by_class(kb,(values or {}).get('ship_class'))
    if flown:return flown if flown.get('is_spaceship') is True else None
    from .intelligence import preferences
    found=find(names,str(preferences(kb).get('ship') or '').casefold())
    return rows[found[0]] if found else None


def quick(foe,own,s):
    """For someone who is being shot at right now: what to do, in a few short sentences, without the comparison."""
    away='Turn away at an angle and boost.'
    if s['nav']:return "You're in NAV, so your shields, weapons and flares are off. Keep running and change direction, or switch to SCM to fight."
    if s['weak']:return f"You're too damaged to stay. {away} "+('Drop a flare if you hear the missile warning.' if s['missiles'] else 'Come back when you have recovered.')
    if s['odds'] in ('avoid','unarmed'):return f"Don't fight the {foe['name']} alone. {away}"+(' Its turrets can hit you from behind, so keep changing direction.' if s['turrets'] else '')
    return ' '.join([*s['condition'],position(s),*special(s)[:1],'If your shields pass 25 percent, turn away at an angle and boost.'])


def say(foe,own,s,note,mode):
    if mode=='now':return quick(foe,own,s)
    if mode=='escape':
        return ' '.join([leaving(s),*special(s),'Drop a flare if it has a lock on you, and get out of its line of fire before you switch to NAV.' if s['missiles'] else 'Get out of its line of fire before you switch to NAV.',note]).strip()
    parts=[*s['condition'],verdict(foe,own,s)]
    if s['odds'] not in ('avoid','unarmed'):
        parts.append(position(s))
        if s['strengths']:parts.append(s['strengths'][0])
        elif s['sides']:parts.append('Its shield has separate sides, so keep hitting the same one.')
    parts+=special(s)
    if s['missiles']>=MANY and not s['strengths']:parts.append(f"It can carry {s['missiles']} {s['ordnance']}, so keep your flares ready.")
    parts.append(leaving(s))
    return ' '.join(parts+[note]).strip()


def write(foe,own,s,note,mode):
    lines=[((leaving(s) if mode=='escape' else verdict(foe,own,s))+' '+note).strip()]
    if mode!='escape':
        lines+=['- Your ship right now: '+text[:1].lower()+text[1:] for text in s['condition']]
        if s['odds'] in ('avoid','unarmed'):lines.append('- If you have to: '+position(s)[:1].lower()+position(s)[1:])
        else:lines.append('- Where to be: '+position(s)[:1].lower()+position(s)[1:])
        lines.append('- Its shield: '+('it has separate sides. Pick one side and keep hitting it, because the others stay full.' if s['sides'] else 'one bubble all around, so every hit counts the same wherever it lands.'))
    if mode!='escape':lines+=['- Your '+own['name']+': '+text[:1].lower()+text[1:] for text in s['strengths']]
    if s['missiles']:lines.append(f"- It can carry {s['missiles']} {s['ordnance']}. When you hear the missile warning, drop a flare and change direction.")
    lines+=['- '+text for text in special(s)]
    if mode!='escape':lines.append('- Getting out: '+leaving(s)[:1].lower()+leaving(s)[1:])
    lines.append('- Before you switch to NAV, the travel mode, get out of its line of fire. Your shields, weapons and flares are off in it.')
    numbers=[('combat speed','speed',' m/s'),('turn rate (pitch plus yaw)','turn',' degrees a second'),('guns','guns',' damage a second'),('shields and hull','staying',' HP')]
    them=lambda key,unit:f"{s['theirs'][key]:,.0f}{unit}" if s['theirs'][key] else 'not recorded'
    me='your '+own['name'] if own else 'an ordinary fighter'
    lines.append(f"The {foe['name']} next to {me}: "+'; '.join(f"{label} {them(key,unit)} to {s['mine'][key]:,.0f}" if s['mine'][key] else f'{label} {them(key,unit)}' for label,key,unit in numbers)+'.')
    if own and carries(own,'EMP'):lines.append('Your EMP hits every ship around you, friends included.')
    if s['condition'] or s['mine']['staying']!=(staying(own) if own else s['mine']['staying']):lines.append('Your shields and hull are counted as they are now.')
    if own and crewed(own):lines.append('Your guns are counted without turrets that need a second person.')
    if not own:lines.append('Sit in your ship with telemetry connected, or say which ship you fly, and I can compare it with yours.')
    dated=hull_of(foe)[1] or (hull_of(own)[1] if own else '')
    if dated:lines.append(f'The hull figures are from {dated}; newer ones are not in my records yet.')
    lines.append(f"From the {'stats file and ' if foe.get('stats_file') else ''}Wiki ship records (game version {foe.get('version') or 'unknown'}), with factory equipment. Another pilot may have changed theirs, and I can't see enemy ships. This is a rough guide, not tested in a real fight.")
    return '\n'.join(lines)


def command(kb,name):
    """/dogfight with a ship's name."""
    return reply(kb,{'mode':'fight','foe':ARTICLE.sub('',' '.join(name.casefold().split())),'own':None})
