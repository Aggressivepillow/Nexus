import tempfile
import unittest
from pathlib import Path
from test_live_telemetry import fixture
from sc_copilot import live_telemetry as live
from sc_copilot.equipment_fields import coverage,report,LIMIT
from sc_copilot.game_state import compose

def equipment_fixture(path):
    files=fixture(path)
    f=files.file[0]
    prefix='.'+f.package+'.'
    response=next(m for m in f.message_type if m.name=='TelemetryStreamResponse')
    weapons=f.message_type.add(name='Weapons')
    weapon=f.message_type.add(name='Weapon')
    cm=f.message_type.add(name='Countermeasure')
    enum=f.enum_type.add(name='CountermeasureType')
    for i,name in enumerate(('UNSPECIFIED','DECOY','NOISE')):
        enum.value.add(name='COUNTERMEASURE_TYPE_'+name,number=i)
    def add(msg,name,number,kind,target=None,repeated=False):
        field=msg.field.add(name=name,number=number,type=kind,label=3 if repeated else 1)
        if target:field.type_name=prefix+target
    add(response,'weapons',4,11,'Weapons')
    add(weapons,'preset_index',2,13)
    add(weapons,'weapons',4,11,'Weapon',True)
    add(weapons,'countermeasures',5,11,'Countermeasure',True)
    add(weapon,'is_powered',2,8)
    add(weapon,'ready_to_fire',3,8)
    add(weapon,'contained_in_preset',4,8)
    add(cm,'type',1,14,'CountermeasureType')
    add(cm,'amount',2,13)
    path.write_bytes(files.SerializeToString())
    return files

class EquipmentTests(unittest.TestCase):
    def test_explicit_flags_and_counts(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'equipment.desc';equipment_fixture(path)
            cls,_=live.schema(path)
            self.assertEqual(coverage(cls.DESCRIPTOR),(True,True,True))
            frame=cls()
            self.assertEqual(live.project(frame),{})
            frame.weapons.preset_index=2
            frame.weapons.weapons.add(is_powered=True,ready_to_fire=True)
            frame.weapons.weapons.add(contained_in_preset=True)
            frame.weapons.countermeasures.add(type=1,amount=12)
            frame.weapons.countermeasures.add(type=2,amount=0)
            result=live.project(frame)
            self.assertEqual(result,{'weapon_entries_reported':2,'weapon_powered_reported':1,'weapon_ready_reported':1,'weapon_preset_members_reported':1,'weapon_preset_index':2,'decoy_amount':12,'noise_amount':0})
            state=compose(telemetry=('Receiving frames',result,100),now=101)
            self.assertIn('decoy_amount: 12',report(state))
            self.assertIn('noise_amount: 0',report(state))   # a listed type whose amount is left out is empty
            self.assertIn('ammunition quantities are not established',report(state))
            stale=compose(telemetry=('Receiving frames',result,100),now=104)
            self.assertIn('decoy_amount: unknown',report(stale))

    def test_duplicates_and_bounds(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'equipment.desc';equipment_fixture(path)
            cls,_=live.schema(path);frame=cls()
            frame.weapons.countermeasures.add(type=1,amount=8)
            frame.weapons.countermeasures.add(type=1,amount=9)
            frame.weapons.countermeasures.add(type=2,amount=4)
            frame.weapons.countermeasures.add(type=99,amount=999)
            for _ in range(LIMIT+1):frame.weapons.weapons.add(is_powered=True)
            self.assertEqual(live.project(frame),{'weapon_preset_index':0,'noise_amount':4})

    def test_incompatible_descriptor_and_empty_flags(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'equipment.desc';fixture(path)
            cls,_=live.schema(path)
            self.assertEqual(coverage(cls.DESCRIPTOR),(False,False,False))
            self.assertIn('weapon entries: missing/incompatible',live.inspect_schema(path))
            equipment_fixture(path)
            cls,_=live.schema(path);frame=cls()
            frame.weapons.weapons.add()
            self.assertEqual(live.project(frame),{'weapon_preset_index':0,'weapon_entries_reported':1,'weapon_powered_reported':0,'weapon_ready_reported':0,'weapon_preset_members_reported':0})
