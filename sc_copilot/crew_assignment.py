"""Player-declared crew allocation, never automatic game or peer assignments."""
from functools import lru_cache
from .engineering import decode
from .condition_planner import name
from .mission_economy import integer


def labels(values,maximum):
    if not isinstance(values,list) or len(values)>maximum:raise ValueError('Invalid list length.')
    result=[name(v).casefold() for v in values]
    if len(result)!=len(set(result)):raise ValueError('Duplicate list entry.')
    return set(result)


def validate(obj):
    if not isinstance(obj,dict) or set(obj)!={'crew','roles','absent'}:
        raise ValueError('Expected crew, roles and absent.')
    crew=obj['crew'];roles=obj['roles']
    if not isinstance(crew,list) or not 1<=len(crew)<=12 or not isinstance(roles,list) or not 1<=len(roles)<=10:
        raise ValueError('Use 1–12 crew and 1–10 simultaneous role slots.')
    people=[];slots=[];seen=set()
    for row in crew:
        if not isinstance(row,dict) or set(row)!={'name','available','skills','equipment'} or type(row['available']) is not bool:
            raise ValueError('Crew requires name, available, skills and equipment.')
        n=name(row['name'])
        if n.casefold() in seen:raise ValueError('Duplicate crew name.')
        seen.add(n.casefold())
        if not isinstance(row['skills'],dict) or len(row['skills'])>32:raise ValueError('Skills must map role names to scores.')
        skills={}
        for role,score in row['skills'].items():
            k=name(role).casefold()
            if k in skills:raise ValueError('Duplicate skill.')
            skills[k]=integer(score,0,100)
        people.append((n,row['available'],skills,labels(row['equipment'],50)))
    absent=labels(obj['absent'],12)
    if not absent<=seen:raise ValueError('Unknown absent crew member.')
    seen=set()
    for row in roles:
        if not isinstance(row,dict) or set(row)!={'slot','skill','minimum','required','priority','equipment'} or type(row['required']) is not bool:
            raise ValueError('Role requires slot, skill, minimum, required, priority and equipment.')
        slot=name(row['slot']);skill=name(row['skill']).casefold()
        if slot.casefold() in seen:raise ValueError('Duplicate role slot.')
        seen.add(slot.casefold())
        slots.append((slot,skill,integer(row['minimum'],1,100),row['required'],
                      integer(row['priority'],1,100),labels(row['equipment'],50)))
    people.sort(key=lambda p:p[0].casefold())
    return people,slots,absent


def optimize(people,slots,absent):
    # A person may occupy one simultaneous slot. Unknown skills/gear are not assumed.
    eligible=[]
    for _,skill,minimum,required,priority,gear in slots:
        eligible.append([i for i,(n,available,skills,equipment) in enumerate(people)
                         if available and n.casefold() not in absent and skills.get(skill,0)>=minimum and gear<=equipment])
    empty=len(people)
    @lru_cache(maxsize=None)
    def solve(j,mask):
        if j==len(slots):return (0,0,0,())
        _,skill,_,required,priority,_=slots[j]
        best=None
        for i in eligible[j]+[empty]:
            if i!=empty and mask&(1<<i):continue
            filled=i!=empty
            tail=solve(j+1,mask|(1<<i) if filled else mask)
            candidate=(tail[0]+int(required and filled),tail[1]+(priority if filled else 0),
                       tail[2]+(people[i][2][skill] if filled else 0),(i,)+tail[3])
            if best is None or (-candidate[0],-candidate[1],-candidate[2],candidate[3])<(-best[0],-best[1],-best[2],best[3]):best=candidate
        return best
    try:required,priority,skill,indices=solve(0,0)
    finally:solve.cache_clear()
    assignments=[{'slot':s[0],'required':s[3],'player':people[i][0] if i!=empty else None,
                  'skill':people[i][2][s[1]] if i!=empty else None,
                  'eligible':[people[k][0] for k in eligible[j]]}
                 for j,(s,i) in enumerate(zip(slots,indices))]
    return {'assignments':assignments,'required_filled':required,'required_total':sum(s[3] for s in slots),
            'priority_covered':priority,'skill_total':skill,'all_required_filled':all(not a['required'] or a['player'] is not None for a in assignments)}


def plan(obj,*,contingencies=False):
    people,slots,absent=validate(obj)
    result=optimize(people,slots,absent)
    if contingencies:
        result['contingencies']=[]
        assigned={a['player'] for a in result['assignments'] if a['player'] is not None}
        for player in sorted(assigned,key=str.casefold):
            alternate=optimize(people,slots,absent|{player.casefold()})
            result['contingencies'].append({'absent':player,'result':alternate})
    return result


def render(obj,contingencies=False):
    result=plan(obj,contingencies=contingencies)
    lines=['Manual crew readiness and assignment plan. Maximize filled required slots, then covered priorities, then skill totals.',
           f"Required slots: {result['required_filled']}/{result['required_total']} filled."]
    for a in result['assignments']:
        lines.append(f"{a['slot']} ({'required' if a['required'] else 'optional'}): "+(f"{a['player']} | declared skill {a['skill']}" if a['player'] is not None else 'UNFILLED')+
                     ' | eligible: '+(', '.join(a['eligible']) or 'none'))
    for c in result.get('contingencies',[]):
        r=c['result']
        lines.append(f"If {c['absent']} unavailable: {r['required_filled']}/{r['required_total']} required slots; "+
                     ', '.join(f"{a['slot']}={a['player'] or 'UNFILLED'}" for a in r['assignments']))
    lines.append('Simultaneous slots require distinct available people. Enter verified skills and individually available equipment; this does not validate installed gear, game role requirements or actual readiness. No local roster changes or remote actions.')
    return '\n'.join(lines)


def command(kb,verb,args):
    if verb not in ('/crew-assignment','/crew-contingencies'):return None
    if len(args)!=1:raise ValueError('Use /crew-assignment or /crew-contingencies followed by JSON scenario.')
    return render(decode(args[0]),verb=='/crew-contingencies')
