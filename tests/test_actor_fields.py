import tempfile
import unittest
from pathlib import Path
from test_live_telemetry import fixture
from sc_copilot import live_telemetry as live
from sc_copilot.actor_fields import GAUGES,coverage,report
from sc_copilot.game_state import compose

def actor_fixture(path):
    files=fixture(path);f=files.file[0];prefix='.'+f.package+'.'
    response=next(m for m in f.message_type if m.name=='TelemetryStreamResponse')
    actor=f.message_type.add(name='Actor')
    vitals=f.message_type.add(name='Vitals')
    environment=f.message_type.add(name='Environment')
    gauge=f.message_type.add(name='Gauge')
    def add(msg,name,number,kind,target=None):
        field=msg.field.add(name=name,number=number,type=kind,label=1)
        if target:field.type_name=prefix+target
    add(response,'actor',6,11,'Actor')
    add(actor,'vitals',1,11,'Vitals')
    add(actor,'environment',3,11,'Environment')
    for i,name in enumerate(GAUGES,1):add(vitals,name,i,11,'Gauge')
    add(gauge,'current',1,2);add(gauge,'max',2,2)
    add(vitals,'heart_rate',7,2);add(vitals,'gravity',8,2);add(vitals,'pressure',9,2);add(vitals,'intoxication_level',10,5)
    add(environment,'external_temperature',1,2);add(environment,'ambient_radiation_rate',2,2);add(environment,'breathable_atmosphere',3,8)
    path.write_bytes(files.SerializeToString())

class ActorFieldTests(unittest.TestCase):
    def test_vitals_and_environment(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'actor.desc';actor_fixture(path)
            cls,_=live.schema(path);frame=cls()
            self.assertTrue(all(ok for _,ok in coverage(cls.DESCRIPTOR)))
            frame.actor.vitals.health.current=80
            frame.actor.vitals.health.max=100
            frame.actor.vitals.oxygen.max=100
            frame.actor.vitals.heart_rate=75
            frame.actor.environment.external_temperature=-20
            frame.actor.environment.breathable_atmosphere=True
            result=live.project(frame)
            self.assertEqual(result,{'actor_health_current':80.,'actor_health_max':100.,'actor_oxygen_max':100.,'actor_heart_rate_raw':75.,'environment_temperature_raw':-20.,'environment_breathable':True})
            state=compose(telemetry=('Receiving frames',result,100),now=101)
            self.assertIn('Health: current 80.0, max 100.0',report(state))
            self.assertIn('Oxygen: current unknown, max 100.0',report(state))
            self.assertIn('environment_breathable: True',report(state))
            self.assertIn('actor_health_current: structurally compatible',live.inspect_schema(path))

    def test_invalid_and_stale(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'actor.desc';actor_fixture(path)
            cls,_=live.schema(path);frame=cls()
            frame.actor.vitals.health.current=float('nan')
            frame.actor.vitals.heart_rate=float('inf')
            frame.actor.environment.external_temperature=3.4e38
            frame.actor.environment.breathable_atmosphere=False
            self.assertEqual(live.project(frame),{})
            state=compose(telemetry=('Receiving frames',{'actor_health_current':80,'environment_breathable':True},100),now=104)
            self.assertIn('Health: current unknown',report(state))
            self.assertIn('environment_breathable: unknown',report(state))

    def test_missing_descriptor(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'actor.desc';fixture(path)
            cls,_=live.schema(path)
            self.assertFalse(any(ok for _,ok in coverage(cls.DESCRIPTOR)))
            self.assertEqual(live.project(cls()),{})
