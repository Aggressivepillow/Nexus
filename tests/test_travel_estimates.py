import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from sc_copilot.core import Knowledge
from sc_copilot.operations import command
from sc_copilot.travel_estimates import network
from sc_copilot.shopping_route import route


class TravelTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.kb = Knowledge(Path(tmp.name)/'catalog.sqlite')
        self.add('ships','Test',speed={'scm':100},quantum={'speed_m_s':1000000})
        self.add('locations','Base',routes=[dict(destination='Port',distance_km=12,mode='scm')])
        self.add('locations','Port')

    def add(self, category, name, version='v1', **values):
        body = json.dumps(dict(name=name, version=version, **values))
        with self.kb.connect() as db:
            db.execute('INSERT INTO records VALUES (?,?,?,?,?)',(category,name,body,'fixture',version))

    def test_one_way_and_saved_distance(self):
        self.assertEqual(network(self.kb,'Test',[])[0],[('Base','Port',2)])
        self.add('ships','Fast',speed={'scm':200})
        self.assertEqual(network(self.kb,'Fast',[])[0],[('Base','Port',1)])
        command(self.kb,'/leg-set',['Port','Base','60000','quantum'])
        self.assertIn('60000 km',command(self.kb,'/legs',[]))
        edges,sources = network(self.kb,'Test',[])
        result = route(edges,'Base',{'Shop':{'Shield':(10,'Shield')}},{'Shop':'Port'},{'Shield'},2,False,sources)
        self.assertIn('16.00 aUEC',result)
        self.assertIn('estimated · stock QUANTUM',result)
        command(self.kb,'/leg-remove',['Port','Base','distance'])
        self.assertEqual(network(self.kb,'Test',[])[0],[('Base','Port',2)])

    def test_precedence(self):
        with self.kb.connect() as db:
            db.execute('CREATE TABLE fuel_edges (origin TEXT, destination TEXT, minutes REAL, fuel INTEGER)')
            db.execute("INSERT INTO fuel_edges VALUES ('Base','Port',5,8)")
        self.assertEqual(network(self.kb,'Test',[])[0],[('Base','Port',5)])
        manual = [('Base','Port',9)]
        self.assertEqual(network(self.kb,'Test',manual),(manual,{}))

    def test_missing_units_and_ambiguous_locations(self):
        self.add('ships','Stock',ports=[dict(type='QuantumDrive',equipped_item_uuid='abc')])
        self.add('items_QuantumDrive','Drive',uuid='abc',quantum_drive={'standard_jump':{'drive_speed':100}})
        command(self.kb,'/leg-set',['Base','Port','30','quantum'])
        self.assertEqual(network(self.kb,'Stock',[])[0],[])
        self.add('locations','Port')
        self.assertEqual(network(self.kb,'Test',[])[0],[])
