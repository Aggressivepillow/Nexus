import tempfile
import unittest
from pathlib import Path
from test_live_telemetry import fixture
from sc_copilot import live_telemetry as live
from sc_copilot.flight_fields import FIELDS,coverage
from sc_copilot.game_state import compose

def flight_fixture(path):
    files=fixture(path)
    f=files.file[0]
    prefix='.'+f.package+'.'
    state=next(m for m in f.message_type if m.name=='State')
    flight=f.message_type.add(name='Flight')
    flight_state=f.message_type.add(name='FlightState')
    instruments=f.message_type.add(name='Instruments')
    master=f.message_type.add(name='Master')
    gear=f.enum_type.add(name='VehicleComponentDeploymentState')
    mode=f.enum_type.add(name='VehicleMasterMode')
    for enum,stem,names in ((gear,'VEHICLE_COMPONENT_DEPLOYMENT_STATE_',('UNSPECIFIED','RETRACTED','DEPLOYING','DEPLOYED','RETRACTING')),(mode,'VEHICLE_MASTER_MODE_',('UNSPECIFIED','NAVIGATION','SCM','STEALTH'))):
        for i,name in enumerate(names):enum.value.add(name=stem+name,number=i)
    def add(msg,name,number,kind,target=None):
        field=msg.field.add(name=name,number=number,type=kind,label=1)
        if target:field.type_name=prefix+target
    add(state,'flight',8,11,'Flight')
    add(state,'master_mode',12,11,'Master')
    add(flight,'state',1,11,'FlightState')
    add(flight,'instruments',3,11,'Instruments')
    add(flight_state,'is_landed',1,8)
    add(flight_state,'gear',2,14,'VehicleComponentDeploymentState')
    add(instruments,'hydrogen_fuel',2,2)
    add(instruments,'quantum_fuel',3,2)
    add(master,'mode',1,14,'VehicleMasterMode')
    path.write_bytes(files.SerializeToString())
    return files

class FlightFieldTests(unittest.TestCase):
    def test_compatible_fields_and_state_projection(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'flight.desc';flight_fixture(path)
            cls,_=live.schema(path)
            self.assertTrue(all(ok for _,ok in coverage(cls.DESCRIPTOR)))
            frame=cls()
            frame.vehicle.state.flight.instruments.hydrogen_fuel=.75
            frame.vehicle.state.flight.instruments.quantum_fuel=.5
            frame.vehicle.state.flight.state.gear=3
            frame.vehicle.state.flight.state.is_landed=True
            frame.vehicle.state.master_mode.mode=2
            result=live.project(frame)
            self.assertEqual(result,{'hydrogen_fuel_pct':75.,'quantum_fuel_pct':50.,'landing_gear':'VEHICLE_COMPONENT_DEPLOYMENT_STATE_DEPLOYED','landed':True,'master_mode':'VEHICLE_MASTER_MODE_SCM'})
            state=compose(telemetry=('Receiving frames',result,100),now=101)
            self.assertEqual(state.get('hydrogen_fuel_pct').value,75)
            self.assertTrue(state.get('landed').value)
            self.assertIn('structurally compatible',live.inspect_schema(path))

    def test_absent_invalid_and_stale_observations(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'flight.desc';flight_fixture(path)
            cls,_=live.schema(path)
            frame=cls()
            frame.vehicle.state.flight.instruments.hydrogen_fuel=0
            frame.vehicle.state.flight.instruments.quantum_fuel=1.5
            frame.vehicle.state.flight.state.is_landed=False
            frame.vehicle.state.flight.state.gear=99
            self.assertEqual(live.project(frame),{})
            state=compose(telemetry=('Receiving frames',{'landed':True,'hydrogen_fuel_pct':70},100),now=104)
            self.assertIsNone(state.get('landed'))
            self.assertIsNone(state.get('hydrogen_fuel_pct'))

    def test_missing_or_incompatible_schema(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'flight.desc';fixture(path)
            cls,_=live.schema(path)
            self.assertFalse(any(ok for _,ok in coverage(cls.DESCRIPTOR)))
            self.assertIn('missing/incompatible',live.inspect_schema(path))
            files=flight_fixture(path)
            instruments=next(m for m in files.file[0].message_type if m.name=='Instruments')
            instruments.field[0].type=5
            path.write_bytes(files.SerializeToString())
            cls,_=live.schema(path)
            self.assertFalse(dict(coverage(cls.DESCRIPTOR))['hydrogen_fuel_pct'])
            frame=cls();frame.vehicle.state.flight.instruments.hydrogen_fuel=1
            self.assertNotIn('hydrogen_fuel_pct',live.project(frame))
