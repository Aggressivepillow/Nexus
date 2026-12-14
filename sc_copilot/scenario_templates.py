"""Synthetic editable examples, never automatically executed."""
import json
from copy import deepcopy

CREW={'crew':[{'name':'Example pilot','available':True,'skills':{'pilot':80},'equipment':[]}],
      'roles':[{'slot':'Flight','skill':'pilot','minimum':60,'required':True,'priority':10,'equipment':[]}],'absent':[]}
EXPEDITION={'start':'Example A','destinations':['Example B'],'minutes':30,'capacity':10,'fuel':8,'reserve':2,
            'legs':[['Example A','Example B',5,4]],'refuel':{},'tasks':[]}
REPAIR={'minutes':5,'materials':2,'systems':[{'name':'Example power','condition':50,'minimum':60,'wear_per_hour':5,'hours':1,'repair_to':100,'repair_minutes':5,'materials':2,'weight':10,'requires':[]}]}
WEAPON={'version':'replace-with-exact-patch','seconds':30,'weapons':[{'weapon':'replace with exact gun name','label':'Example burst','capacity':30,'refill':5,'delay':2,'hit':80,'damage_factor':.7}]}
TEMPLATES={'/crew-assignment':CREW,'/crew-contingencies':CREW,'/expedition-plan':EXPEDITION,
           '/operation-review':{'crew':CREW,'expedition':EXPEDITION},'/repair-plan':REPAIR,'/weapon-compare':WEAPON}


def example(verb):
    obj=TEMPLATES.get(verb)
    return json.dumps(deepcopy(obj),indent=2,ensure_ascii=False) if obj is not None else ''
