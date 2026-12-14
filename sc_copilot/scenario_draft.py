"""One-shot draft only. No tools, player records, network providers or state changes."""
import json
from .core import strict_small_json
from .expedition import validate

SCHEMA={'start':'location','destinations':['location'],'minutes':30,'capacity':10,'fuel':8,'reserve':2,
        'legs':[['origin','destination',5,4]],'refuel':{'location':3},
        'tasks':[{'name':'mission','location':'location','minutes':5,'fuel':1,'deadline':20,
                  'net':100,'requires':[],'confirmed':False}]}


def draft(provider,description):
    if not isinstance(description,str) or not description.strip() or len(description)>2000:
        raise ValueError('Enter 1–2000 characters of explicit scenario details.')
    prompt=('Convert only explicitly supplied Star Citizen expedition inputs into JSON. '
            'Do not invent fuel, time, prices, locations, legs, missions, availability, deadlines or confirmations. '
            'Return exactly {"scenario":null,"missing":["required detail"]} when any necessary detail is absent. '
            'Otherwise return {"scenario":{...},"missing":[]} using this schema shape (values are examples, never defaults): '
            +json.dumps(SCHEMA)+'. Use empty arrays/maps only where the player specifies none. '
            'All durations/deadlines are whole minutes from departure; fuel uses consistent integer ticks. '
            'Every task must be unconfirmed. No commands, markdown or additional fields.')
    raw=provider.chat([{'role':'system','content':prompt},{'role':'user','content':description}])
    if not isinstance(raw,str) or len(raw)>32768:raise ValueError('Invalid draft response size.')
    result=strict_small_json(raw)
    if not isinstance(result,dict) or set(result)!={'scenario','missing'}:
        raise ValueError('Invalid draft envelope.')
    missing=result['missing']
    if not isinstance(missing,list) or len(missing)>20 or any(not isinstance(x,str) or not x.strip() or len(x)>200 or any(ord(c)<32 for c in x) for x in missing):
        raise ValueError('Invalid missing-input list.')
    if missing:
        if result['scenario'] is not None:raise ValueError('Incomplete drafts must not contain executable scenarios.')
        return {'scenario':None,'missing':missing}
    obj=result['scenario']
    validate(obj)
    # A model cannot establish contract availability or player confirmation.
    for task in obj['tasks']:task['confirmed']=False
    return {'scenario':obj,'missing':[]}
