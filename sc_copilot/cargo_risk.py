"""Exact bounded common basket under manually declared market uncertainty."""
from itertools import product
from math import prod
from .mission_economy import integer,label
from .engineering import decode

def validate(obj):
    if not isinstance(obj,dict) or set(obj)!={'capacity','budget','scenarios'}:raise ValueError('Expected capacity, budget and scenarios.')
    cap=integer(obj['capacity'],0,10000);budget=integer(obj['budget'],0,10**12)
    cases=obj['scenarios']
    if not isinstance(cases,list) or not 2<=len(cases)<=5:raise ValueError('Enter 2–5 market scenarios with common commodity names.')
    scenarios=[];names=None;seen=set()
    for case in cases:
        if not isinstance(case,dict) or set(case)!={'name','fees','items'}:raise ValueError('Each scenario needs name, fees and items.')
        title=label(case['name'])
        if title.casefold() in seen:raise ValueError('Duplicate scenario name.')
        seen.add(title.casefold());fees=integer(case['fees'],0,budget)
        items=case['items'];rows={}
        if not isinstance(items,list) or not 1<=len(items)<=8:raise ValueError('Use 1–8 commodities.')
        for item in items:
            if not isinstance(item,dict) or set(item)!={'name','buy','sell','stock','demand'}:raise ValueError('Commodity needs name, buy, sell, stock and demand.')
            n=label(item['name'])
            if n in rows or n.casefold() in {s.casefold() for s in rows}:raise ValueError('Duplicate commodity.')
            rows[n]=(integer(item['buy'],1,10**9),integer(item['sell'],0,10**9),
                     integer(item['stock'],0,10000),integer(item['demand'],0,10000))
        if names is None:names=sorted(rows)
        if set(names)!=set(rows):raise ValueError('All cases must use the same exact commodity names.')
        scenarios.append((title,fees,[rows[n] for n in names]))
    limits=[min([cap]+[min(r[i][2],r[i][3],(budget-f)//r[i][0]) for _,f,r in scenarios]) for i in range(len(names))]
    if prod(q+1 for q in limits)>100000:raise ValueError('Search limit exceeded; reduce quantities.')
    return cap,budget,scenarios,names,limits


def review(obj):
    cap,budget,scenarios,names,limits=validate(obj)
    best=None
    for picks in product(*(range(q+1) for q in limits)):
        units=sum(picks)
        if units>cap:continue
        totals=[]
        for title,fees,rows in scenarios:
            cost=sum(q*r[0] for q,r in zip(picks,rows))+(fees if units else 0)
            if cost>budget:break
            net=sum(q*(r[1]-r[0]) for q,r in zip(picks,rows))-(fees if units else 0)
            totals.append((title,cost,net))
        if len(totals)!=len(scenarios):continue
        rank=(-min(t[2] for t in totals),max(t[1] for t in totals),units,picks)
        if best is None or rank<best[0]:best=(rank,totals)
    rank,totals=best
    lines=['Common cargo basket maximizing lowest modeled net across all entered cases: '+(', '.join(f'{q} SCU {n}' for q,n in zip(rank[3],names) if q) or 'no purchase')+'.']
    markdowns=[]
    for n,cost,net in totals:
        gross=cost+net
        roi=f'{net/cost*100:.2f}%' if cost else 'not applicable'
        # Uniform reduction in gross sale proceeds that would eliminate net profit.
        # Quantities, purchase costs and fees are held fixed.
        markdown=net/gross*100 if gross else None
        if markdown is not None:markdowns.append(markdown)
        headroom=f'{markdown:.2f}%' if markdown is not None else 'not applicable'
        lines.append(f'{n}: purchase plus fees {cost:,}; net {net:,} aUEC; gross proceeds {gross:,}; return on committed capital {roi}; break-even sales markdown {headroom}.')
    worst=min(t[2] for t in totals);highest=max(t[2] for t in totals)
    lines.append(f'Lowest modeled net {-rank[0]:,} aUEC; {rank[2]}/{cap} SCU. Shared budget, capacity, stock and demand must hold in every case.')
    lines.append(f'Highest modeled net {highest:,} aUEC; net spread {highest-worst:,}; peak capital committed {rank[1]:,}; minimum remaining budget {budget-rank[1]:,}.')
    lines.append('Worst-net cases: '+', '.join(t[0] for t in totals if t[2]==worst)+'.')
    if markdowns:
        lines.append(f'Minimum modeled break-even sales markdown {min(markdowns):.2f}% across entered cases (uniform reduction in sale proceeds, quantities and costs unchanged).')
    else:
        lines.append('Break-even sales markdown not applicable without a purchase.')
    lines.append('Whole-SCU manual common-endpoint scenarios only, no probabilities or live prices. Enter all trip costs in fees and verify route, packing and availability.')
    return '\n'.join(lines)

def command(kb,verb,args):
    if verb!='/cargo-risk':return None
    if len(args)!=1:raise ValueError('Use /cargo-risk JSON scenario.')
    return review(decode(args[0]))
