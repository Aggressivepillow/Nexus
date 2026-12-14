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
        baseline={a['slot']:a['player'] for a in result['assignments']}
        for player in sorted(assigned,key=str.casefold):
            alternate=optimize(people,slots,absent|{player.casefold()})
            changes=[{'slot':a['slot'],'before':baseline[a['slot']],'after':a['player']}
                     for a in alternate['assignments'] if a['player']!=baseline[a['slot']]]
            result['contingencies'].append({'absent':player,'result':alternate,'changes':changes,
                                           'required_loss':result['required_filled']-alternate['required_filled']})
        result['critical_people']=[c['absent'] for c in result['contingencies'] if c['required_loss']>0]
        result['worst_required_filled']=min([result['required_filled']]+[c['result']['required_filled'] for c in result['contingencies']])
        result['single_absence_resilient']=result['all_required_filled'] and all(c['result']['all_required_filled'] for c in result['contingencies'])
        result['unassigned_available']=[n for n,available,_,_ in people if available and n.casefold() not in absent and n not in assigned]
        result['required_without_alternative']=[a['slot'] for a in result['assignments'] if a['required'] and a['player'] is not None and len(a['eligible'])==1]
    return result



def dual_absence_review(obj):
    """Exhaustive pairs of available crew; exact matching for required coverage.
    Unlike full assignment optimization, cardinality matching avoids repeating
    exponential weighted searches for every possible absence pair.
    """
    from itertools import combinations
    people,slots,absent=validate(obj)
    baseline=optimize(people,slots,absent)
    available=[i for i,(n,a,_,_) in enumerate(people) if a and n.casefold() not in absent]
    required=[s for s in slots if s[3]]
    eligible=[[i for i in available if people[i][2].get(s[1],0)>=s[2] and s[5]<=people[i][3]] for s in required]
    def coverage(excluded):
        matched={}
        def augment(slot,seen):
            for i in eligible[slot]:
                if i in excluded or i in seen:continue
                seen.add(i)
                if i not in matched or augment(matched[i],seen):
                    matched[i]=slot
                    return True
            return False
        return sum(augment(slot,set()) for slot in range(len(required)))
    pairs=[(coverage(set(pair)),tuple(people[i][0] for i in pair)) for pair in combinations(available,2)]
    pairs.sort()
    worst=pairs[0][0] if pairs else None
    lines=['Manual simultaneous two-person absence review. Required coverage uses exact distinct-person matching.',
           f"Baseline required coverage: {baseline['required_filled']}/{len(required)}; available crew: {len(available)}; pairs evaluated: {len(pairs)}."]
    if not pairs:
        lines.append('Two-person absence review not applicable: fewer than two available people.')
    else:
        lines.append(f'Worst pair required coverage: {worst}/{len(required)}.')
        lines.append(f'Pairs preserving full required coverage: {sum(n==len(required) for n,_ in pairs)}/{len(pairs)}.')
        lines.append('Two-person absence resilience: '+('all required slots remain fillable' if worst==len(required) else 'required coverage not guaranteed')+'.')
        worst_pairs=[pair for n,pair in pairs if n==worst]
        lines.append(f'Worst-coverage pairs ({len(worst_pairs)}): '+('; '.join(' + '.join(pair) for pair in worst_pairs[:10])))
        if len(worst_pairs)>10:lines.append('Additional equally adverse pairs omitted.')
        pair=worst_pairs[0]
        alternate=optimize(people,slots,absent|{n.casefold() for n in pair})
        lines.append('Example optimized reassignment if '+ ' + '.join(pair)+' unavailable: '+', '.join(f"{a['slot']}={a['player'] or 'UNFILLED'}" for a in alternate['assignments']))
    lines.append('Pair counts are scenario coverage, not probabilities. Skills, equipment and availability are declared; no roster changes, live telemetry or guarantee of actual readiness.')
    return '\n'.join(lines)


def render(obj,contingencies=False):
    result=plan(obj,contingencies=contingencies)
    lines=['Manual crew readiness and assignment plan. Maximize filled required slots, then covered priorities, then skill totals.',
           f"Required slots: {result['required_filled']}/{result['required_total']} filled."]
    for a in result['assignments']:
        lines.append(f"{a['slot']} ({'required' if a['required'] else 'optional'}): "+(f"{a['player']} | declared skill {a['skill']}" if a['player'] is not None else 'UNFILLED')+
                     ' | eligible: '+(', '.join(a['eligible']) or 'none'))
    if contingencies:
        lines.append('Single assigned-person absence resilience: '+('all required slots remain fillable' if result['single_absence_resilient'] else 'required coverage not guaranteed')+'.')
        lines.append(f"Worst required coverage: {result['worst_required_filled']}/{result['required_total']}.")
        lines.append('Critical personnel (loss reduces required coverage): '+(', '.join(result['critical_people']) or 'none identified'))
        lines.append('Required filled slots with only one eligible person: '+(', '.join(result['required_without_alternative']) or 'none'))
        lines.append('Available unassigned personnel (not necessarily qualified backups): '+(', '.join(result['unassigned_available']) or 'none'))
    for c in result.get('contingencies',[]):
        r=c['result']
        lines.append(f"If {c['absent']} unavailable: {r['required_filled']}/{r['required_total']} required slots; "+
                     ', '.join(f"{a['slot']}={a['player'] or 'UNFILLED'}" for a in r['assignments']))
        lines.append('  Assignment changes: '+('; '.join(f"{a['slot']}: {a['before'] or 'UNFILLED'} → {a['after'] or 'UNFILLED'}" for a in c['changes']) or 'none'))
    if contingencies:lines.append('Each absence is evaluated independently with a fresh optimized assignment; no simultaneous backup guarantee or multiple-absence guarantee.')
    lines.append('Simultaneous slots require distinct available people. Enter verified skills and individually available equipment; this does not validate installed gear, game role requirements or actual readiness. No local roster changes or remote actions.')
    return '\n'.join(lines)


def command(kb,verb,args):
    if verb=='/crew-pair-contingencies':
        if len(args)!=1:raise ValueError('Use /crew-pair-contingencies JSON scenario.')
        return dual_absence_review(decode(args[0]))
    if verb not in ('/crew-assignment','/crew-contingencies'):return None
    if len(args)!=1:raise ValueError('Use /crew-assignment or /crew-contingencies followed by JSON scenario.')
    return render(decode(args[0]),verb=='/crew-contingencies')
