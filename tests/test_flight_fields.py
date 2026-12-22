import tempfile
import unittest
from pathlib import Path
from test_live_telemetry import fixture
from sc_copilot import live_telemetry as live
from sc_copilot.flight_fields import FIELDS,coverage,POWER_SYSTEMS,ANNUNCIATORS,ANNUNCIATOR_STATES,POWER_SYSTEMS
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
    boost=f.message_type.add(name='Boost')
    power=f.message_type.add(name='Power')
    doors=f.message_type.add(name='Doors')
    for name,stem,states in [('DoorOpenState','DOOR_OPEN_STATE_',('UNSPECIFIED','OPENED','CLOSED')),('DoorLockState','DOOR_LOCK_STATE_',('UNSPECIFIED','UNLOCKED','LOCKED'))]:
        enum=f.enum_type.add(name=name)
        for i,item in enumerate(states):enum.value.add(name=stem+item,number=i)
    warnings=f.message_type.add(name='Warnings')
    warning_enum=f.enum_type.add(name='AnnunciatorState')
    warning_enum.value.add(name='ANNUNCIATOR_STATE_UNSPECIFIED',number=0)
    for i,name in enumerate(ANNUNCIATOR_STATES,1):warning_enum.value.add(name=name,number=i)
    gear=f.enum_type.add(name='VehicleComponentDeploymentState')
    mode=f.enum_type.add(name='VehicleMasterMode')
    for enum,stem,names in ((gear,'VEHICLE_COMPONENT_DEPLOYMENT_STATE_',('UNSPECIFIED','RETRACTED','DEPLOYING','DEPLOYED','RETRACTING')),(mode,'VEHICLE_MASTER_MODE_',('UNSPECIFIED','NAVIGATION','SCM','STEALTH'))):
        for i,name in enumerate(names):enum.value.add(name=stem+name,number=i)
    def add(msg,name,number,kind,target=None):
        field=msg.field.add(name=name,number=number,type=kind,label=1)
        if target:field.type_name=prefix+target
    add(state,'flight',8,11,'Flight')
    add(state,'lights_enabled',5,8)
    add(state,'doors',6,11,'Doors')
    add(doors,'open_state',1,14,'DoorOpenState')
    add(doors,'lock_state',2,14,'DoorLockState')
    add(state,'power',9,11,'Power')
    add(state,'annunciators',7,11,'Warnings')
    for i,key in enumerate(POWER_SYSTEMS,1):add(power,key,i,8)
    for i,key in enumerate(ANNUNCIATORS,1):add(warnings,key,i,14,'AnnunciatorState')
    add(state,'master_mode',12,11,'Master')
    add(flight,'state',1,11,'FlightState')
    add(flight,'instruments',3,11,'Instruments')
    add(flight_state,'is_landed',1,8)
    add(flight_state,'gear',2,14,'VehicleComponentDeploymentState')
    add(flight_state,'vtol',3,14,'VehicleComponentDeploymentState')
    add(flight_state,'transformation',4,14,'VehicleComponentDeploymentState')
    add(instruments,'hydrogen_fuel',2,2)
    add(instruments,'quantum_fuel',3,2)
    add(master,'mode',1,14,'VehicleMasterMode')
    add(master,'spooled',2,8)
    for name,tag in [('speed',1),('altitude',6),('radar_altitude',7),('vertical_speed_indicator',8),('atmospheric_density',9),('heading',10)]:add(instruments,name,tag,2)
    add(instruments,'boost',5,11,'Boost')
    add(boost,'engaged',1,8);add(boost,'output',2,2);add(boost,'reserves',3,2);add(boost,'critical',4,8)
    path.write_bytes(files.SerializeToString())
    return files

DIALS={'speed_raw':0.0,'vertical_speed_indicator_raw':0.0,'atmospheric_density_raw':0.0,'heading_raw':0.0}   # an instruments block that says no more
LIGHTS_OFF={'vehicle_lights_enabled':False}

def shared(values):
    """The readings alerts and displays use, without the filled-in ones kept apart for direct questions (test_ship_state.py)."""
    return {key:value for key,value in values.items() if key!='ship_state'}


class FlightFieldTests(unittest.TestCase):
    def test_vehicle_access_presence(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'flight.desc';flight_fixture(path)
            cls,_=live.schema(path);frame=cls()
            frame.vehicle.state.doors.open_state=1
            frame.vehicle.state.doors.lock_state=2
            frame.vehicle.state.lights_enabled=True
            projected=live.project(frame)
            self.assertEqual(shared(projected),{'door_open_state':'DOOR_OPEN_STATE_OPENED','door_lock_state':'DOOR_LOCK_STATE_LOCKED','vehicle_lights_enabled':True})
            frame.vehicle.state.doors.lock_state=99
            frame.vehicle.state.doors.open_state=0
            frame.vehicle.state.lights_enabled=False
            self.assertEqual(shared(live.project(frame)),LIGHTS_OFF)   # the ship arrived without the flag: off
            state=compose(telemetry=('Receiving frames',projected,100),now=104)
            self.assertIsNone(state.get('door_lock_state'))

    def test_engineering_presence_and_enum_validation(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'flight.desc';flight_fixture(path)
            cls,_=live.schema(path);frame=cls()
            frame.vehicle.state.power.engines=True
            frame.vehicle.state.power.coolers=False
            frame.vehicle.state.annunciators.pwr=5
            frame.vehicle.state.annunciators.cool=2
            frame.vehicle.state.annunciators.thr=99
            projected=live.project(frame)
            off={'power_'+k:False for k in POWER_SYSTEMS if k!='engines'}
            self.assertEqual(shared(projected),{**off,**LIGHTS_OFF,'power_engines':True,'warning_power':'ANNUNCIATOR_STATE_MAJOR_FLASHING','warning_cooling':'ANNUNCIATOR_STATE_OFF'})
            state=compose(telemetry=('Receiving frames',projected,100),now=101)
            self.assertTrue(state.get('power_engines').value)
            self.assertIs(state.get('power_coolers').value,False)
            self.assertEqual(live.project(cls()),{})                 # no power block: unknown, not off
            self.assertEqual(state.get('warning_cooling').value,'ANNUNCIATOR_STATE_OFF')
            stale=compose(telemetry=('Receiving frames',projected,100),now=104)
            self.assertIsNone(stale.get('warning_power'))

    def test_raw_instruments_and_deployment(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'flight.desc';flight_fixture(path)
            cls,_=live.schema(path);frame=cls()
            instruments=frame.vehicle.state.flight.instruments
            instruments.speed=250.5;instruments.altitude=-12.5
            instruments.heading=180;instruments.vertical_speed_indicator=-10
            instruments.radar_altitude=float('inf');instruments.atmospheric_density=float('nan')
            instruments.boost.engaged=True;instruments.boost.reserves=.5
            frame.vehicle.state.flight.state.vtol=3
            frame.vehicle.state.master_mode.spooled=True
            projected=live.project(frame)
            self.assertEqual(projected['speed_raw'],250.5)
            self.assertEqual(projected['altitude_raw'],-12.5)
            self.assertEqual(projected['heading_raw'],180)
            self.assertEqual(projected['vertical_speed_indicator_raw'],-10)
            self.assertEqual(projected['boost_reserves_raw'],.5)
            self.assertTrue(projected['boost_engaged']);self.assertTrue(projected['quantum_spooled'])
            self.assertIn('DEPLOYED',projected['vtol'])
            self.assertNotIn('radar_altitude_raw',projected);self.assertNotIn('atmospheric_density_raw',projected)
            state=compose(telemetry=('Receiving frames',projected,100),now=101)
            self.assertEqual(state.get('speed_raw').value,250.5)
            self.assertIn('units unverified',state.get('speed_raw').scope)
            self.assertIs(state.get('boost_critical').value,False)   # the boost block arrived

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
            self.assertEqual(shared(result),{**LIGHTS_OFF,**DIALS,'quantum_spooled':False,'hydrogen_fuel_pct':75.,'quantum_fuel_pct':50.,'landing_gear':'VEHICLE_COMPONENT_DEPLOYMENT_STATE_DEPLOYED','landed':True,'master_mode':'VEHICLE_MASTER_MODE_SCM'})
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
            self.assertEqual(shared(live.project(frame)),{**LIGHTS_OFF,**DIALS,'hydrogen_fuel_pct':0,'landed':False})   # these blocks arrived, so what they leave out is the game's no or zero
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
