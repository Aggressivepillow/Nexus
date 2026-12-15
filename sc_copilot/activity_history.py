"""Player-entered completed activity measurements, not game telemetry or live rewards."""
import re
import time
from collections import defaultdict

ACTIVITIES=('mining','salvage','hauling','trade','bounty','combat','medical','exploration','racing','towing','hacking','data running','engineering','boarding','base building','insurance','org operations','seasonal events','other')
LIMIT=10000
OUTCOMES=('completed','failed','abandoned')


def label(value,limit=120):
    if not isinstance(value,str) or not value.strip() or len(value)>limit or any(ord(c)<32 for c in value):
        raise ValueError('Invalid text or length.')
    return value.strip()


def patch(value):
    value=label(value)
    if value.casefold() in ('unknown','any'):raise ValueError('Enter the exact recorded game patch.')
    return value


def whole(value,lo,hi):
    if not isinstance(value,str) or not re.fullmatch(r'\d{1,12}',value):
        raise ValueError('Enter a whole number.')
    result=int(value)
    if not lo<=result<=hi:raise ValueError(f'Value must be {lo}–{hi}.')
    return result


def tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS activity_history (
        id INTEGER PRIMARY KEY, version TEXT NOT NULL, activity TEXT NOT NULL,
        ship TEXT NOT NULL, location TEXT NOT NULL, minutes INTEGER NOT NULL,
        revenue INTEGER NOT NULL, costs INTEGER NOT NULL, outcome TEXT NOT NULL,
        recorded REAL NOT NULL)""")


def record(kb,version,activity,ship,location,minutes,revenue,costs,outcome):
    version=patch(version);activity=label(activity).casefold()
    ship,location=label(ship),label(location)
    if activity not in ACTIVITIES or outcome not in OUTCOMES:
        raise ValueError('Choose a listed activity and completed/failed/abandoned.')
    minutes=whole(minutes,1,10080);revenue=whole(revenue,0,10**12-1);costs=whole(costs,0,10**12-1)
    with kb.connect() as db:
        db.execute('BEGIN IMMEDIATE');tables(db)
        if db.execute('SELECT count(*) FROM activity_history').fetchone()[0]>=LIMIT:raise ValueError('Activity ledger limit reached; remove unneeded entries.')
        ident=db.execute('INSERT INTO activity_history(version,activity,ship,location,minutes,revenue,costs,outcome,recorded) VALUES (?,?,?,?,?,?,?,?,?)',
                         (version,activity,ship,location,minutes,revenue,costs,outcome,time.time())).lastrowid
    return f'Activity #{ident} recorded from player input; net {revenue-costs:,} aUEC. No account or game sync.'


def rows(kb,version):
    version=patch(version)
    with kb.connect() as db:
        tables(db)
        return db.execute('SELECT id,activity,ship,location,minutes,revenue,costs,outcome FROM activity_history WHERE version=? ORDER BY id DESC',(version,)).fetchall()


def board(kb,version):
    entries=rows(kb,version)
    lines=[f'Player-declared activity ledger [{version}] — latest 50 of {len(entries)}.']
    for ident,activity,ship,location,minutes,revenue,costs,outcome in entries[:50]:
        lines.append(f'#{ident} | {activity} | {ship} | {location} | {outcome} | {minutes} min | net {revenue-costs:,} aUEC')
    return '\n'.join(lines if entries else lines+['No recorded activities in this patch.'])


def statistics(kb,version):
    from statistics import median
    groups=defaultdict(list)
    for _,activity,_,_,minutes,revenue,costs,outcome in rows(kb,version):
        groups[activity].append((minutes,revenue,costs,outcome))
    result=[]
    for name,entries in groups.items():
        n=len(entries);m=sum(e[0] for e in entries)
        gross=sum(e[1] for e in entries);costs=sum(e[2] for e in entries);net=gross-costs
        nets=[e[1]-e[2] for e in entries]
        completed=sum(e[3]=='completed' for e in entries)
        failed=sum(e[3]=='failed' for e in entries)
        abandoned=sum(e[3]=='abandoned' for e in entries)
        result.append({'activity':name,'attempts':n,'minutes':m,'net':net,'completed':completed,
                       'net_per_hour':net*60/m,'revenue':gross,'costs':costs,
                       'failed':failed,'abandoned':abandoned,'completion_pct':completed/n*100,
                       'loss_attempts':sum(v<0 for v in nets),'median_net':median(nets),
                       'worst_net':min(nets),'best_net':max(nets),
                       'net_margin_pct':net/gross*100 if gross else None})
    return sorted(result,key=lambda r:(-r['net_per_hour'],r['activity']))


def report(kb,version):
    stats=statistics(kb,version)
    lines=[f'Historical activity comparison [{version}]. Includes failed and abandoned attempts, elapsed time and entered costs. Not predicted profit or verified game data.']
    for r in stats:
        lines.append(f"{r['activity']}: {r['attempts']} attempts, {r['completed']} completed, {r['minutes']} min, net {r['net']:,} aUEC, {r['net_per_hour']:,.0f} aUEC/hour"
                     +(' (limited sample)' if r['attempts']<3 else ''))
        margin=f"{r['net_margin_pct']:.2f}%" if r['net_margin_pct'] is not None else 'not applicable'
        lines.append(f"  Gross revenue {r['revenue']:,}; entered expenses {r['costs']:,}; net sales margin {margin}.")
        lines.append(f"  Completion {r['completion_pct']:.1f}%; failed {r['failed']}; abandoned {r['abandoned']}; loss-making attempts {r['loss_attempts']}/{r['attempts']}.")
        lines.append(f"  Observed net per attempt: median {r['median_net']:,.2f}; lowest {r['worst_net']:,}; highest {r['best_net']:,} aUEC.")
    if stats:lines.append('Rates use total recorded elapsed time; observed attempt distributions are descriptive, not probabilities of future outcomes.')
    eligible=[r for r in stats if r['attempts']>=3 and r['net_per_hour']>0]
    if eligible:lines.append(f"Highest measured positive net rate among activities with at least three attempts: {eligible[0]['activity']}. Verify current eligibility, risk and availability.")
    else:lines.append('Insufficient positive repeated observations for a measured recommendation.')
    return '\n'.join(lines)


def command(kb,verb,args):
    if verb not in ('/activity-record','/activity-history','/activity-compare','/activity-remove'):return None
    if verb=='/activity-record' and len(args)==8:return record(kb,*args)
    if verb=='/activity-history' and len(args)==1:return board(kb,args[0])
    if verb=='/activity-compare' and len(args)==1:return report(kb,args[0])
    if verb=='/activity-remove' and len(args)==1:
        ident=whole(args[0],1,10**12-1)
        with kb.connect() as db:
            db.execute('BEGIN IMMEDIATE');tables(db)
            if db.execute('DELETE FROM activity_history WHERE id=?',(ident,)).rowcount!=1:raise ValueError('Activity not found.')
        return 'Local activity record removed.'
    raise ValueError('Use /activity-record patch | activity | ship | location | minutes | revenue | costs | outcome; /activity-history patch; /activity-compare patch; /activity-remove ID.')
