"""Manual industrial cycle comparisons; all material, price and time inputs are player estimates."""
import math
from .mission_economy import label,integer
from .engineering import decode

def number(value,lo,hi):
    if type(value) not in (int,float) or not lo<=value<=hi or not math.isfinite(value):
        raise ValueError('Invalid numeric industry input.')
    return value

def compare(obj,*,validate_only=False):
    if not isinstance(obj,dict) or set(obj)!={'activity','patch','crew','budget','raw_capacity','output_capacity','materials','options'}:
        raise ValueError('Expected industry comparison scenario; see INDUSTRY-OPTIONS.md.')
    activity=obj['activity'];patch=label(obj['patch'])
    if activity not in ('mining','salvage') or patch.casefold() in ('unknown','any','unversioned'):
        raise ValueError('Choose mining or salvage and an exact recorded patch.')
    crew=integer(obj['crew'],1,64)
    budget=number(obj['budget'],0,1e12)
    raw_capacity=number(obj['raw_capacity'],0,1e7)
    output_capacity=number(obj['output_capacity'],0,1e7)
    materials=obj['materials'];options=obj['options']
    if not isinstance(materials,list) or not 1<=len(materials)<=16 or not isinstance(options,list) or not 1<=len(options)<=12:
        raise ValueError('Choose 1–16 materials and 1–12 alternative processing methods.')
    inputs={}
    for row in materials:
        if not isinstance(row,dict) or set(row)!={'name','raw_scu'}:raise ValueError('Material requires name and raw_scu.')
        name=label(row['name'])
        if name.casefold() in {n.casefold() for n in inputs}:raise ValueError('Duplicate material.')
        inputs[name]=number(row['raw_scu'],0,1e7)
    raw=sum(inputs.values())
    if raw<=0:raise ValueError('Positive total input required.')
    results=[];excluded=[];names=set()
    for option in options:
        if not isinstance(option,dict) or set(option)!={'name','confirmed','costs','work','travel','handling','processing','outputs'} or type(option['confirmed']) is not bool:
            raise ValueError('Invalid processing option.')
        name=label(option['name'])
        if name.casefold() in names:raise ValueError('Duplicate option name.')
        names.add(name.casefold())
        costs=number(option['costs'],0,1e12)
        active=sum(number(option[k],0,10080) for k in ('work','travel','handling'))
        processing=number(option['processing'],0,10080)
        elapsed=active+processing
        if active<=0:raise ValueError('Positive active cycle time required.')
        outputs=option['outputs']
        if not isinstance(outputs,dict) or set(outputs)!=set(inputs):
            raise ValueError('Provide exactly one output estimate per material.')
        recovered=sold=gross=0
        for material,output in outputs.items():
            if not isinstance(output,dict) or set(output)!={'yield_pct','price','demand_scu'}:raise ValueError('Output requires yield_pct, price and demand_scu.')
            qty=inputs[material]*number(output['yield_pct'],0,100)/100
            sale=min(qty,number(output['demand_scu'],0,1e7))
            recovered+=qty;sold+=sale
            gross+=sale*number(output['price'],0,1e9)
        issues=[]
        if not option['confirmed']:issues.append('method/access unconfirmed')
        if raw>raw_capacity:issues.append('raw storage exceeded')
        if recovered>output_capacity:issues.append('output storage exceeded')
        if costs>budget:issues.append('upfront budget exceeded')
        if issues:
            excluded.append(name+': '+', '.join(issues));continue
        net=gross-costs
        results.append(dict(name=name,recovered=recovered,sold=sold,gross=gross,costs=costs,net=net,active=active,elapsed=elapsed,hourly=net*60/elapsed))
    if validate_only:return obj
    lines=[f'{activity.title()} processing alternatives [{patch}]: {raw:,.2f} input SCU; {crew} crew.',
           'Independent alternatives for the same input. Equal net shares after entered costs; unsold output has zero recognized revenue.']
    for r in sorted(results,key=lambda r:(-r['hourly'],r['name'].casefold())):
        lines.extend([f"{r['name']}: recovered {r['recovered']:,.2f} SCU; sold {r['sold']:,.2f}; unsold {r['recovered']-r['sold']:,.2f}; recovery loss {raw-r['recovered']:,.2f}.",
                      f"  Gross {r['gross']:,.2f} aUEC; costs {r['costs']:,.2f}; net {r['net']:,.2f}; {r['net']/crew:,.2f} per crew member.",
                      f"  {r['elapsed']:g} elapsed min; {r['active']:g} active min; {r['hourly']:,.2f} aUEC/elapsed hour; {r['hourly']/crew:,.2f} per crew member/elapsed hour; {r['net']*60/r['active']:,.2f} aUEC/active hour."])
    if results:
        best=max(results,key=lambda r:r['hourly'])
        largest=max(results,key=lambda r:r['net'])
        lines.append('Highest modeled elapsed-hour earnings: '+best['name']+(' (all feasible options lose money)' if best['hourly']<0 else '')+'. Highest total net: '+largest['name']+'.')
    else:lines.append('No feasible confirmed option under entered constraints.')
    lines.extend('Excluded: '+x for x in excluded)
    lines.append('Sequential elapsed cycle; processing wait excluded only from active-hour metric, not assumed reusable time. No parallel refinery throughput, fuel route verification, live demand, or game mechanic guarantees. All estimates and method availability must be independently confirmed.')
    return '\n'.join(lines)

def command(args):
    if len(args)!=1:raise ValueError('Use /industry-options JSON scenario.')
    return compare(decode(args[0]))
