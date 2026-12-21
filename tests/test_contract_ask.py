import json,tempfile,unittest
from pathlib import Path
from sc_copilot.contract_ask import parse,reply,title
from sc_copilot.copilot_voice import route
from sc_copilot.core import Knowledge


def job(name,debug='',scope='Other',**extra):
    return {'title':name,'debug_name':debug,'reward_scope':scope,'released':True,'not_for_release':False,'work_in_progress':False,'illegal':False,
            'star_systems':['Stanton'],'version':'4.10.3-LIVE.1','uuid':name+debug,**extra}


ROWS=[job('[RaceType] Time Trial: Snake Pit','WildstarRacing_Race4_TimeTrial',reward_min=6000,time_to_complete_minutes=5.4,mission_giver='Wildstar Racing',min_standing_name='Practiced Racer'),
      job('[RaceType] Open Track: Snake Pit','WildstarRacing_Race4_OpenTrack',star_systems=[]),
      job('Eradicate All Traces','HH_Data_EliminateAll',star_systems=['Pyro']),job('Old Race Racing','Race',version='4.9.0-LIVE.1'),
      job('Secret Racing','Race',released=False),job('Pit Racing Sabotage','Race',illegal=True,reward_min=9000),
      job('Escort','PU_ServiceBeacon_Refuel'),job('[Contractor|Title_E]','X_Refuel'),
      job('Retake Boarded Vessel','InterSec_BoardShip',star_systems=['Nyx'],mission_giver='MissionGiver_X',min_standing_name='<= PLACEHOLDER =>')]


class ContractTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.dir=Path(tmp.name)
        path=self.dir/'kb.json';path.write_text(json.dumps({'missions':ROWS}));self.kb=Knowledge(self.dir/'kb.sqlite3');self.kb.ingest(path)
    def ask(self,text,**kw):return reply(self.kb,parse(text),**kw)

    def test_parse(self):
        for text,activity,system,illegal in (('what racing contracts are there?','racing',None,False),('any medical missions in Stanton','medical','Stanton',False),
                ('data running missions','data',None,False),('what missions are there for boarding','boarding',None,False),('illegal hauling contracts','hauling',None,True),
                ('Nexus, find me repair work','repair',None,False),('what FPS missions are there in Pyro','ground combat','Pyro',False)):
            self.assertEqual(parse(text),{'activity':activity,'system':system,'illegal':illegal},text)
        for text in ('which contract pays the most','find me a mission','how many bounty contracts did I finish','best ship for bounty missions','what is my mining contract',
                     'how do I start racing missions','I finished the bounty contract for 25k','/missions salvage','',None):self.assertIsNone(parse(text),text)
        self.assertEqual(route('what racing contracts are there?')[0],'contracts');self.assertEqual(route('which contract pays the most')[0],'work')

    def test_replies(self):
        text=self.ask('what racing contracts are there?')
        self.assertIn('2 released racing contracts in my records (2 different)',text)
        self.assertIn('- Time Trial: Snake Pit: pays 6,000 UEC, about 5 min, Stanton, from Wildstar Racing, needs standing (Practiced Racer)',text)
        self.assertIn('not what is offered now',text)
        for word in ('Old Race','Secret','Sabotage','Traces','RaceType'):self.assertNotIn(word,text)
        self.assertIn('Pit Racing Sabotage: pays 9,000',self.ask('illegal racing contracts'))
        self.assertIn('Open Track',self.ask('racing contracts in Pyro'));self.assertNotIn('Time Trial',self.ask('racing contracts in Pyro'))   # no system recorded: kept
        boarding=self.ask('any boarding missions');self.assertIn('Retake Boarded Vessel: Nyx',boarding);self.assertNotIn('MissionGiver',boarding);self.assertNotIn('PLACEHOLDER',boarding)
        spoken=self.ask('any racing contracts',spoken=True);self.assertIn('Time Trial: Snake Pit, paying from 6,000',spoken);self.assertNotIn('\n',spoken)

    def test_unnamed_and_empty(self):
        self.assertIn("can't list them",self.ask('refueling jobs'))
        self.assertIn('Refresh missions',reply(Knowledge(self.dir/'e.sqlite3'),parse('racing contracts')))
        self.assertEqual(title({'title':'Claim #[ClaimNumber]: [Ship] Salvage Rights'}),'Claim: Salvage Rights')
        self.assertEqual(title({'title':'Repairs Needed near [NearbyLocation]'}),'Repairs Needed');self.assertEqual(title({'title':None}),'')


if __name__=='__main__':unittest.main()
