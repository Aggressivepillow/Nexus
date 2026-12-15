"""Synthetic editable examples, never automatically executed."""
import json
from copy import deepcopy

CREW={'crew':[{'name':'Example pilot','available':True,'skills':{'pilot':80},'equipment':[]}],
      'roles':[{'slot':'Flight','skill':'pilot','minimum':60,'required':True,'priority':10,'equipment':[]}],'absent':[]}
EXPEDITION={'start':'Example A','destinations':['Example B'],'minutes':30,'capacity':10,'fuel':8,'reserve':2,
            'legs':[['Example A','Example B',5,4]],'refuel':{},'tasks':[]}
REPAIR={'minutes':5,'materials':2,'systems':[{'name':'Example power','condition':50,'minimum':60,'wear_per_hour':5,'hours':1,'repair_to':100,'repair_minutes':5,'materials':2,'weight':10,'requires':[]}]}
WEAPON={'version':'replace-with-exact-patch','seconds':30,'weapons':[{'weapon':'replace with exact gun name','label':'Example burst','capacity':30,'refill':5,'delay':2,'hit':80,'damage_factor':.7}]}
TEMPLATES={'/crew-assignment':CREW,'/crew-contingencies':CREW,'/crew-pair-contingencies':{'crew':[{'name':'Example '+str(i),'available':True,'skills':{'pilot':80},'equipment':[]} for i in range(1,4)],'roles':CREW['roles'],'absent':[]},'/expedition-plan':EXPEDITION,
           '/operation-review':{'crew':CREW,'expedition':EXPEDITION},'/repair-plan':REPAIR,'/weapon-compare':WEAPON}


# Synthetic placeholders only. These are not observed prices, fits or performance.
CCU={'currency':'USD','start':'Example A','target':'Example B','credit':0,
     'ships':[{'name':'Example A','value':50},{'name':'Example B','value':100}],
     'upgrades':[{'from':'Example A','to':'Example B','price':50,'kind':'credit-eligible','confirmed':False}]}
PRACTICE={'version':'replace-with-exact-patch','ship':'Example ship','test':'Example trial','baseline':'Stock','variant':'Candidate',
          'metrics':['fuel_used'],'pairs':[{'baseline':{'fuel_used':10},'variant':{'fuel_used':10}} for _ in range(3)]}
MARKET={'capacity':2,'budget':20,'scenarios':[{'name':n,'fees':0,'items':[{'name':'Example commodity','buy':10,'sell':s,'stock':2,'demand':2}]} for n,s in [('Example normal',15),('Example adverse',10)]]}
TEMPLATES.update({'/cargo-basket':{'capacity':2,'budget':20,'fees':0,'items':[{'name':'Example commodity','buy':10,'sell':15,'stock':2,'demand':2}]},'/ccu-chain':CCU,'/practice-compare':PRACTICE,'/cargo-risk':MARKET,
                  '/repair-material-plan':{'scenario':REPAIR,'stock':{'Example material':2},'demands':{'Example power':{'Example material':2}}},
                  '/expedition-contingencies':{'scenario':EXPEDITION,'alternatives':[{'name':'Example closure','closed_legs':[['Example A','Example B']],'closed_refuel':[],'fuel_percent':100,'task_net':{}}]}})


TEMPLATES['/engineering-timeline']={'baseline':{'power':10,'cooling':8,'seconds':1,'heat':2,'shield':20,'shield_max':100,'shield_regen':5,'systems':[{'name':'Example shield','power':3,'cooling':2,'condition':100,'requires':[],'shield':True}]},'stages':[{'name':'Example recovery','seconds':10,'power':None,'cooling':None,'conditions':{}}]}

# Recent deterministic advisors use editable synthetic examples; no live claims.
HISTORY={'patch':'replace-with-exact-patch','ship':'Example ship','location':'Example location','minutes':60,'max_loss':100,'min_attempts':3,'min_completion':60,'candidates':[{'activity':'salvage','confirmed':False}]}
TEMPLATES.update({
    '/industry-options':{'activity':'mining','patch':'replace-with-exact-patch','crew':1,'budget':100,'raw_capacity':10,'output_capacity':10,'materials':[{'name':'Example material','raw_scu':10}],'options':[{'name':'Example method','confirmed':False,'costs':10,'work':10,'travel':5,'handling':5,'processing':0,'outputs':{'Example material':{'yield_pct':50,'price':10,'demand_scu':10}}}]},
    '/shield-stress':{'patch':'replace-with-exact-patch','seconds':10,'initial_pct':100,'events':[{'at':0,'damage':80},{'at':5,'damage':50}],'shields':[{'shield':'replace with exact shield name','capacity_pct':100,'regen_pct':100}]},
    '/engineering-faults':{'patch':'replace-with-exact-patch','systems':[{'name':'Example power','condition':None,'minimum':50,'observed':'unknown','requires':[],'weight':2},{'name':'Example shield','condition':100,'minimum':50,'observed':'offline','requires':['Example power'],'weight':3}]},
    '/crew-workload':{'minutes':60,'crew':[{'name':'Example pilot','skills':{'pilot':80},'equipment':[],'available':[[0,60]],'max_minutes':30,'rest':5}],'tasks':[{'name':'Example watch','role':'pilot','start':0,'end':30,'minimum':50,'equipment':[],'required':True,'priority':10}]},
    '/history-recommend':HISTORY,
    '/operation-decision':{'history':HISTORY,'profession':'salvage','checks':{},'fuel':{'remaining':None,'required':None,'reserve':None},'crew_roles':[]},
    '/profession-check':{'profession':'salvage','patch':'replace-with-exact-patch','checks':{}},
})

def example(verb):
    obj=TEMPLATES.get(verb)
    return json.dumps(deepcopy(obj),indent=2,ensure_ascii=False) if obj is not None else ''
