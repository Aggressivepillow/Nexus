"""Manual fixed-window crew scheduling; no game or peer actions."""
from .engineering import decode
from .condition_planner import name
from .mission_economy import integer
from .crew_assignment import labels

MAX_STATES=100000

def plan(obj,*,validate_only=False):
    if not isinstance(obj,dict) or set(obj)!={'minutes','crew','tasks'}:raise ValueError('Expected minutes, crew and tasks.')
    horizon=integer(obj['minutes'],1,10080)
    crew=obj['crew'];tasks=obj['tasks']
    if not isinstance(crew,list) or not 1<=len(crew)<=8 or not isinstance(tasks,list) or not 1<=len(tasks)<=12:raise ValueError('Use 1–8 crew and 1–12 fixed-window tasks.')
    people=[];seen=set()
    for p in crew:
        if not isinstance(p,dict) or set(p)!={'name','skills','equipment','available','max_minutes','rest'}:raise ValueError('Invalid crew entry.')
        n=name(p['name'])
        if n.casefold() in seen:raise ValueError('Duplicate crew name.')
        seen.add(n.casefold())
        skills=p['skills']
        if not isinstance(skills,dict) or len(skills)>32:raise ValueError('Invalid skills.')
        clean={}
        for k,v in skills.items():
            key=name(k).casefold()
            if key in clean:raise ValueError('Duplicate skill.')
            clean[key]=integer(v,0,100)
        windows=p['available']
        if not isinstance(windows,list) or len(windows)>12:raise ValueError('Invalid availability windows.')
        intervals=[]
        for w in windows:
            if not isinstance(w,list) or len(w)!=2:raise ValueError('Availability requires start and end.')
            a,b=map(lambda v:integer(v,0,horizon),w)
            if a>=b:raise ValueError('Invalid availability interval.')
            intervals.append((a,b))
        intervals.sort()
        if any(a<prev for (_,prev),(a,_) in zip(intervals,intervals[1:])):raise ValueError('Overlapping availability intervals.')
        people.append((n,clean,labels(p['equipment'],50),intervals,integer(p['max_minutes'],0,horizon),integer(p['rest'],0,horizon)))
    people.sort(key=lambda p:p[0].casefold())
    jobs=[];seen=set()
    for t in tasks:
        if not isinstance(t,dict) or set(t)!={'name','role','start','end','minimum','equipment','required','priority'} or type(t['required']) is not bool:raise ValueError('Invalid task entry.')
        n=name(t['name'])
        if n.casefold() in seen:raise ValueError('Duplicate task name.')
        seen.add(n.casefold())
        a,b=integer(t['start'],0,horizon),integer(t['end'],0,horizon)
        if a>=b:raise ValueError('Invalid task window.')
        jobs.append((n,name(t['role']).casefold(),a,b,integer(t['minimum'],1,100),labels(t['equipment'],50),t['required'],integer(t['priority'],1,100)))
    jobs.sort(key=lambda t:(t[2],t[3],t[0].casefold()))
    if validate_only:return obj
    eligible=[[i for i,p in enumerate(people) if p[1].get(t[1],0)>=t[4] and t[5]<=p[2] and any(a<=t[2] and t[3]<=b for a,b in p[3]) and t[3]-t[2]<=p[4]] for t in jobs]
    empty=len(people);best=None;states=0
    def visit(j,ends,loads,chosen,required,priority,skill):
        nonlocal best,states
        states+=1
        if states>MAX_STATES:raise ValueError('Crew schedule search limit exceeded; narrow task or crew selection.')
        if best is not None and required+sum(t[6] for t in jobs[j:]) < -best[0][0]:return
        if j==len(jobs):
            rank=(-required,-priority,max(loads),sum(v*v for v in loads),-skill,tuple(chosen))
            if best is None or rank<best[0]:best=(rank,tuple(loads))
            return
        t=jobs[j];duration=t[3]-t[2]
        for i in eligible[j]:
            p=people[i]
            if loads[i]+duration>p[4] or (ends[i]>=0 and t[2]<ends[i]+p[5]):continue
            e=list(ends);l=list(loads);e[i]=t[3];l[i]+=duration
            visit(j+1,e,l,chosen+[i],required+int(t[6]),priority+t[7],skill+p[1][t[1]])
        visit(j+1,ends,loads,chosen+[empty],required,priority,skill)
    visit(0,[-1]*len(people),[0]*len(people),[],0,0,0)
    rank,loads=best;assignments=rank[-1]
    lines=[f'Manual crew workload schedule: {-rank[0]}/{sum(t[6] for t in jobs)} required tasks covered; {horizon} minute horizon.',
           'Fixed task windows; maximize required coverage, then priority, minimize peak and squared workload, then maximize declared skill.']
    for t,i in zip(jobs,assignments):
        lines.append(f'{t[2]}–{t[3]} min | {t[0]} ({t[1]}): '+(people[i][0] if i!=empty else 'UNFILLED')+(' [required]' if t[6] else ''))
    lines.append('Crew workload:')
    for p,l in zip(people,loads):lines.append(f'{p[0]}: {l}/{p[4]} minutes; minimum between tasks {p[5]} minutes.')
    lines.append('Adjacent same-role task handoffs (review gaps/overlaps separately):')
    handoffs=[]
    for role in sorted({t[1] for t in jobs}):
        entries=[(t,i) for t,i in zip(jobs,assignments) if t[1]==role]
        for (a,i),(b,j) in zip(entries,entries[1:]):
            if a[3]==b[2] and i!=empty and j!=empty and i!=j:handoffs.append(f'{role} at {b[2]} min: {people[i][0]} → {people[j][0]}')
    lines.extend(handoffs or ['None identified.'])
    if -rank[0]<sum(t[6] for t in jobs):lines.append('HOLD: required task coverage incomplete.')
    lines.append('Declared skills, personal equipment and availability only. No shared equipment contention, travel between stations, continuous role coverage beyond entered windows or actual crew readiness inferred. No assignments saved or sent.')
    return '\n'.join(lines)

def command(args):
    if len(args)!=1:raise ValueError('Use /crew-workload JSON scenario.')
    return plan(decode(args[0]))
