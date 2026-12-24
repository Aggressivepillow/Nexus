import tempfile,unittest
from pathlib import Path

from sc_copilot import fleet_summary as fleet
from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command
from sc_copilot.intelligence import route_question


def ship(name,role,cargo=None,msrp=None,claim=None,version='5.0.0'):
    row={'name':name,'class_name':name.replace(' ','_'),'version':version,'role':role,'uuid':name}
    if cargo is not None:row['cargo_capacity']=cargo
    if msrp:row['msrp']=msrp
    if claim:row['insurance']={'claim_time':claim}
    return row


class FleetSummaryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.kb=Knowledge(Path(self.temp.name)/'kb.sqlite')
        self.save([ship('Testwing','Light Fighter',0,90,5),ship('Big Hauler','Heavy Freight',600,400,30),ship('Digger','Light Mining',None,None)])

    def save(self,rows):
        import json
        with self.kb.connect() as db:
            for row in rows:db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('ships',row['name'],json.dumps(row),'test',row['version']))

    def own(self,*names):
        for name in names:command(self.kb,f'/hangar-add {name} | Area18')

    def test_only_fleet_questions_are_taken(self):
        for text,kind in (('Tell me about my fleet','all'),("What's my hangar worth?",'worth'),('how much cargo can my ships carry','cargo'),
                          ('what is my fleet missing','missing'),('Nexus, fleet summary','all')):
            self.assertEqual(fleet.parse(text),kind,text)
        for text in ('what is my Cutlass worth','how much cargo can a C2 carry','show my hangar','what is missing from my cargo hold','fleet week dates'):
            self.assertIsNone(fleet.parse(text),text)

    def test_empty_hangar_says_how_to_fill_it(self):
        self.assertIn('/hangar-add',fleet.reply(self.kb,'tell me about my fleet'))

    def test_totals_and_gaps_come_from_the_records(self):
        self.own('Testwing','Testwing','Big Hauler','Digger')
        text=route_question(self.kb,'Tell me about my fleet',{})
        for part in ('4 ships','2 x Testwing','600 SCU','combat (Testwing)','cargo (Big Hauler)','mining (Digger)',
                     'salvage, exploration, medical or refueling','$580 for the 3 of 4','Big Hauler, about 30 minutes'):
            self.assertIn(part,text)
        self.assertIn('not what you paid',route_question(self.kb,'what is my fleet worth',{}))

    def test_a_ship_without_a_record_is_named(self):
        self.own('Testwing')
        with self.kb.connect() as db:db.execute('INSERT INTO hangar(name,location) VALUES (?,?)',('Mystery Barge','Area18'))
        self.assertIn('no record for Mystery Barge',fleet.reply(self.kb,'what is my fleet missing'))


if __name__=='__main__':
    unittest.main()
